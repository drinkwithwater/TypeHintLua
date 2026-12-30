"""A finite model. Queuing a thunk, delivering a result, and committing it are separate steps."""
from collections import deque
from dataclasses import dataclass, field


@dataclass(eq=False)
class Request:
    source: "Cell"
    outcome: tuple | None = None

    def finish(self, result):
        if self.outcome is None:
            self.outcome = result
            self.source.requests.discard(self)


@dataclass(eq=False)
class Cell:
    owner: "Engine"
    work: object = None
    state: str = "dormant"
    value: object = None
    calls: int = 0
    requests: set = field(default_factory=set)
    inputs: set = field(default_factory=set)
    consumers: set = field(default_factory=set)
    continuation: object = None

    def peek(self):
        return self.state, self.value

    def start(self):
        if self.state == "dormant":
            self.state = "running"
            if self.work is not None:
                self.owner.queue.append(self)
        return self

    def request(self):
        self.start()
        r = Request(self)
        if self.state == "running":
            self.requests.add(r)
        else:
            r.finish(self.peek())
        return r

    def publish(self, state, value):
        if self.state != "running" or state not in ("ready", "failed", "cancelled"):
            raise ValueError("duplicate or invalid publication")
        self.state, self.value = state, value
        for child in self.inputs:
            child.consumers.remove(self)
        self.inputs.clear()
        self.work = self.continuation = None
        for r in tuple(self.requests):
            r.finish(self.peek())
        # Signal only. Never re-enter a consumer from its producer's call stack.
        for c in sorted(self.consumers, key=self.owner.index.get):
            c.inputs.remove(self)
            if state != "ready" or not c.inputs:
                self.owner.queue.append((c, self.peek()))
        self.consumers.clear()

    def depends(self, sources, continuation):
        """Check the entire proposed set before installing either end of a wait."""
        self.owner.check(sources)
        if self.state != "running" or self.inputs:
            raise ValueError("invalid wait state")
        todo, seen = list(sources), set()
        while todo:
            edge = todo.pop()
            if edge is self:
                raise ValueError("cycle")
            if edge not in seen:
                seen.add(edge)
                todo.extend(edge.inputs)
        self.continuation = continuation
        for x in sources:
            x.start()
        for x in sources:
            if x.state in ("failed", "cancelled"):
                self.owner.queue.append((self, x.peek()))
                return
        for x in sources:
            if x.state == "running":
                self.inputs.add(x)
                x.consumers.add(self)
        if not self.inputs:
            self.owner.queue.append((self, ("ready", None)))


class Engine:
    """A version-local reference machine with a step budget and no threads."""
    def __init__(self):
        self.queue = deque()
        self.index = {}
        self.closed = False

    def check(self, sources):
        if any(not isinstance(x, Cell) or x.owner is not self for x in sources):
            raise ValueError("foreign dependency")

    def cell(self, work=None):
        if self.closed:
            raise ValueError("closed")
        cell = Cell(self, work)
        self.index[cell] = len(self.index)
        return cell

    def ready(self, value):
        c = self.cell().start()
        c.publish("ready", value)
        return c

    def lazy(self, fn):
        return self.cell(lambda c: c.publish("ready", fn()))

    def combine(self, sources, fn, bind=False):
        sources = tuple(sources)
        self.check(sources)

        def launch(c):
            def apply():
                value = fn(*(s.value for s in sources))
                if bind:
                    c.depends((value,), lambda: c.publish("ready", value.value))
                else:
                    c.publish("ready", value)
            c.depends(sources, apply)
        return self.cell(launch)

    def map(self, source, fn):
        return self.combine([source], fn)

    def flat_map(self, source, fn):
        return self.combine([source], fn, bind=True)

    def flatten(self, source):
        return self.flat_map(source, lambda x: x)

    def all(self, sources):
        return self.combine(sources, lambda *values: values)

    def traverse(self, values, fn):
        # Freeze the spine, delay the user callback until demand.
        items = tuple(values)
        return self.flat_map(self.ready(items), lambda xs: self.all(fn(x) for x in xs))

    def step(self):
        job = self.queue.popleft()
        if isinstance(job, tuple):
            c, (outcome, reason) = job
            if c.state != "running":
                return
            if outcome != "ready":
                c.publish(outcome, reason)
                return
            run, c.continuation = c.continuation, None
        else:
            c = job
            if c.state != "running":
                return
            c.calls += 1
            run = lambda: c.work(c)
        try:
            run()
        except ValueError as exc:
            c.publish("failed", str(exc))

    def drain(self, budget=500):
        for _ in range(budget):
            if not self.queue:
                return
            self.step()
        if self.queue:
            raise TimeoutError("reference step budget")

    def read(self, c):
        self.check([c])
        r = c.request()
        self.drain()
        if r.outcome is None:
            raise ValueError("blocked request")
        return r.outcome

    def close(self):
        self.closed = True
        for c in self.index:
            if c.state in ("running", "dormant"):
                c.start().publish("cancelled", "closed")
        self.queue.clear()


class Publication:
    """Members may escape early. A candidate is not a proof of validity."""
    def __init__(self, engine):
        self.members = engine.cell().start()
        self.validation = engine.cell().start()
        self.candidate = engine.cell().start()
        self.result = engine.combine([self.candidate, self.validation], lambda value, _: value)

    @staticmethod
    def union(engine, sources):
        members = engine.combine([c.members for c in sources],
                                 lambda *sets: frozenset().union(*sets))
        # Retain obligations even when an input contributes no new member.
        proofs = engine.all(c.validation for c in sources)
        result = engine.combine([members, proofs], lambda atoms, _: sorted(atoms))
        return members, result
