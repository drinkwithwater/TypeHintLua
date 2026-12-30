"""Discovery, filtering and reproducible, machine-readable reports."""
import collections
import json
import os
import shlex
import sys
import unittest

from .catalog import ROOT, TEST, load
from .language import LanguageCase, examples, must_fail
from properties import suite as properties


def walk(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from walk(item)
        else:
            yield item


def suite_items(args):
    yield from properties.examples(args)
    if args.properties:
        return
    cases, gaps = load()
    yield from examples(cases, gaps, args.spec_strict)
    loader = unittest.TestLoader()
    for folder in ("harness", "internal", "integration", "properties"):
        for path in sorted((TEST / folder).glob("test_*.py")):
            module = f"{folder}.{path.stem}"
            suite = loader.loadTestsFromName(module)
            if loader.errors:
                raise ValueError("\n".join(loader.errors))
            yield from walk(suite)


def aliases(item):
    name = item.id()
    yield name
    if isinstance(item, properties.PropertyCase):
        yield from item.entry["operations"]
        yield from item.entry["rules"]
    elif hasattr(item, "case"):
        case = item.case
        yield case["name"]
        if "rule" in case:
            yield case["rule"]
        if "origin" in case:
            origin = case["origin"]
            yield origin
            yield "test_language.LanguageTests.test_" + origin.replace("/", "_") + "_" + item.phase
    elif name.startswith("internal."):
        yield name.removeprefix("internal.")
        yield name.rsplit("_", 1)[-1].upper()
    elif name.startswith("integration."):
        yield "rust_cli.Standalone." + name.rsplit(".", 1)[-1]
        if name == "integration.test_lsp.LspTests.test_hint_space_versions":
            yield "HS-10"
    elif name.startswith("harness."):
        yield "test_harness.HarnessTests." + name.rsplit(".", 1)[-1]


def select(items, pattern, strict):
    selected, seen = [], set()
    for item in items:
        if item.id() in seen:
            raise ValueError(f"duplicate test: {item.id()}")
        seen.add(item.id())
        if any(pattern in text for text in aliases(item)):
            selected.append(item)
    if not selected:
        raise ValueError("no tests matched; refusing a vacuous success")
    if strict and not any(isinstance(t, properties.PropertyCase) or
                          (isinstance(t, LanguageCase) and t.phase == "check" and t.case.get("rule"))
                          for t in selected):
        raise ValueError("strict selection has no specification checks")
    return selected


class Results(unittest.TextTestResult):
    def startTestRun(self):
        super().startTestRun()
        self.rows = []

    def stopTest(self, test):
        row = dict(getattr(test, "observation", {"status": "PASS"}))
        row["id"] = test.id()

        def details(entries):
            return [text for item, text in entries if item is test or getattr(item, "test_case", None) is test]

        errors, failures, skipped = details(self.errors), details(self.failures), details(self.skipped)
        # A completed comparison accounts for at most one assertion failure.
        # A separate failure in a fixture or cleanup must not appear as a known gap.
        intentional = (isinstance(test, (LanguageCase, properties.PropertyCase)) and row["status"] != "ERROR"
                       and must_fail(row["status"], test.strict, test.phase))
        if errors or len(failures) > int(intentional):
            row["status"] = "ERROR"
        elif skipped and not failures:
            row.update(status="SKIPPED", reason="\n".join(skipped))
        if failures or errors:
            row["detail"] = "\n".join(failures + errors)
        self.rows.append(row)
        super().stopTest(test)


def reproduce(row, strict, binary):
    quoted = "'" + binary.replace("'", "''") + "'" if os.name == "nt" else shlex.quote(binary)
    spec = row.get("rule") or row.get("property")
    flags = "--spec-strict " if strict and row.get("phase") == "check" and spec else ""
    target = f"--replay {row['replay']}" if "replay" in row else f"--filter {row['id']}"
    return f"python test.py --binary {quoted} {flags}{target}"


def report(result, strict, pattern):
    folder = ROOT / "target/test-results"
    folder.mkdir(exist_ok=True, parents=True)
    mode = "spec-strict" if strict else "regression"
    totals = collections.Counter(r["status"] for r in result.rows)
    summary = ", ".join(f"{key}={value}" for key, value in sorted(totals.items()))
    data = {"mode": mode, "filter": pattern, "binary": os.environ["THLUA_TEST_BINARY"],
            "successful": result.wasSuccessful(), "counts": totals, "results": result.rows}
    lines = [f"# {mode}", "", summary, ""]
    checked = [r for r in result.rows if "property" in r]
    if checked:
        data["deferred"] = properties.DEFERRED
        lines.extend(["| 性质 | 状态 | 实测 / 计划断言 | 回放文件 |", "| --- | --- | ---: | --- |"])
        for row in checked:
            replay = row.get("replay", "")
            print(f"{row['property']}  {row.get('checks', 0)} checks  {replay}", file=sys.stderr)
            lines.append(f"| {row['property']} | {row['status']} | {row.get('checks', 0)} / "
                         f"{row.get('planned', '?')} | {replay} |")
        lines.append("")
        for row in checked:
            if "implementationChecks" in row:
                lines.append(f"{row['property']} 含 {len(row['implementationChecks'])} 项实现回归，"
                             f"其中 {len(row['implementationDrift'])} 项变化。"
                             f"另有 {len(row['semanticFailures'])} 项语义不符。")
            if row.get("traceMatches") is False:
                lines.append(f"{row['property']} 的观察轨迹与原记录不同，断言复现情况单独报告。")
            if "evidence" in row:
                evidence = row["evidence"]
                size = evidence.get("samples", evidence.get("vectors"))
                lines.append(f"{row['property']} 的实测来自{evidence['origin']}，共 {size} 个输入。")
                if "candidatePairs" in evidence:
                    lines.append(f"参考模型在两个方向共考察 {evidence['candidatePairs']} 个候选节点对，"
                                 f"最多剔除 {evidence['maxRounds']} 轮。模型计算与检查器实测分别计数。")
                if "renamings" in evidence:
                    lines.append(f"其中 {evidence['renamings']} 对图沿路径的载荷相同。"
                                 f"模型有 {evidence['failedDirections']} 个不成立的包含方向。")
                if "distinguishable" in evidence:
                    lines.append(f"只反转实参后，{evidence['distinguishable']} 个样本的结果应改变。"
                                 f"有 {evidence['repeated']} 个样本重复引用同一位置。")
                if "intersections" in evidence:
                    lines.append(f"其中 {evidence['intersections']} 个有序对另有交叠和交集依据。")
                if "retryQueries" in evidence:
                    lines.append(f"固定队列共安排 {evidence['retryQueries']} 次同一对象对的重试，"
                                 "原请求、其他等待者和共享依赖的查询另行核对。")
                if "finiteGraphs" in evidence:
                    graphs = evidence["finiteGraphs"]
                    lines.append(f"{graphs['graphs']} 张可达图中有 {graphs['inclusions']} 个有向包含对、"
                                 f"{graphs['equivalentPairs']} 个等价对，"
                                 f"{graphs['chains']} 组三元组满足传递前提。")
                if "laws" in evidence:
                    laws = evidence["laws"]
                    lines.append(f"参考模型另查 {laws['triples']} 组三元组，其中 {laws['chains']} 组满足包含"
                                 f"传递前提，{laws['replacementTriples']} 组满足等价替换前提。"
                                 "这些模型检查不计入上表的实测断言。")
                lines.append("")
            if "enumeration" in row:
                scope = row["enumeration"]
                lines.extend([
                    f"FIN-01 参考域有 {scope['subsets']} 个子集、{scope['pairs']} 个有序对、"
                    f"{scope['triples']} 个有序三元组。双向包含的有序对有 {scope['mutualSubtypePairs']} 个。"
                    f"满足身份、等价、子类型传递律前提的三元组分别有 {scope['identityChains']}、"
                    f"{scope['equivalentChains']}、{scope['subtypeChains']} 个。前提不成立的组合不计入相应断言。",
                    "",
                ])
                if "inhabitedWitnessPairs" in scope:
                    lines.extend([
                        f"包含成立 {scope['subtypePairs']} 对，其中严格包含 {scope['properSubtypePairs']} 对。"
                        f"共同上界与共同下界各有 {scope['commonUpperTriples']}、{scope['commonLowerTriples']} 个三元组。"
                        f"有单值见证的交叠对共 {scope['inhabitedWitnessPairs']} 对，"
                        f"两边非空但互斥的 Never 对照共 {scope['neverCounterexamplePairs']} 对。"
                        "这些是参考域的适用数，组合检查须等基础表通过后才执行。",
                        "",
                    ])
            if row.get("blocked"):
                lines.extend([f"{row['property']} 因前提失败未执行 {row['planned'] - row['checks']} 项断言。", ""])
        lines.extend(["## 尚待验证的语义范围（不计入统计）", ""])
        lines.extend(f"- {scope}" for scope in properties.DEFERRED)
        lines.append("")
    (folder / (mode + ".json")).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for row in result.rows:
        if row["status"] == "PASS":
            continue
        label = f"{row['status']}  {row['id']}"
        print(label, file=sys.stderr)
        lines.extend([f"## {label}", "", row.get("reason", ""), "",
                      f"`{reproduce(row, strict, data['binary'])}`", "", "```json",
                      json.dumps(row, ensure_ascii=False, indent=2), "```", ""])
    (folder / (mode + ".md")).write_text("\n".join(lines), encoding="utf-8")
    print(f"{summary}  target/test-results/{mode}.json", file=sys.stderr)


def run(args, parser):
    try:
        selected = select(suite_items(args), args.filter, args.spec_strict)
    except (ValueError, KeyError, TypeError, OSError) as error:
        parser.error(str(error))
    if args.list:
        for item in selected:
            print(item.id())
        print(f"{len(selected)} tests")
        return 0
    runner = unittest.TextTestRunner(verbosity=2, resultclass=Results)
    result = runner.run(unittest.TestSuite(selected))
    report(result, args.spec_strict, args.filter)
    return int(not result.wasSuccessful())
