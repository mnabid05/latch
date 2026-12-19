"""Reference host adapter. No live tools, credentials or model execution.

The model supplies only proposed tool arguments. The trusted host must isolate
this process, authorize source access and intercept every context read.
"""

from dataclasses import dataclass
from threading import Lock

from .gateway import Gateway
from .policy import _lineage


@dataclass(frozen=True, slots=True)
class Source:
    version_id: str
    label: str
    trust: str
    sensitivity: str
    text: str

    def metadata(self) -> dict:
        return {"id": self.version_id, "kind": "source", "parents": [], "label": self.label,
                "trust": self.trust, "sensitivity": self.sensitivity}


@dataclass(frozen=True, slots=True)
class Delivery:
    tool: str
    destination: str
    payload: str
    audit_seq: int


@dataclass(frozen=True, slots=True)
class Limits:
    """Optional in-process caps set once by the trusted root."""

    max_depth: int | None = None
    max_sessions: int | None = None
    max_deliveries: int | None = None
    max_bytes: int | None = None

    def __post_init__(self):
        for value in (self.max_depth, self.max_sessions, self.max_deliveries, self.max_bytes):
            if value is not None and (type(value) is not int or value < 0):
                raise ValueError("Limits must be nonnegative integers or None.")
        if self.max_sessions == 0:
            raise ValueError("The root requires one session.")


class _Family:
    """Shared by a root run and all its descendants.

    Acquire the individual run lock before the family lock. Never acquire a
    second run's lock. This also permits concurrent reads on independent runs.
    """

    def __init__(self, session, limits):
        self.limits = limits
        self.lock = Lock()
        self.sessions = {session}
        self.deliveries = 0
        self.bytes_used = 0
        self.stopped = False

    def ensure_active(self):
        if self.stopped:
            raise PermissionError("This run family has stopped.")

    def reserve(self, size):
        cap = self.limits.max_deliveries
        if cap is not None and self.deliveries >= cap:
            raise PermissionError("Delivery budget exhausted.")
        limit = self.limits.max_bytes
        if limit is not None and self.bytes_used + size > limit:
            raise PermissionError("Payload byte budget exhausted.")
        self.deliveries += 1
        self.bytes_used += size

    def refund(self, size):
        self.bytes_used -= size
        self.deliveries -= 1


class Run:
    """One isolated, serialized run. Never expose Python objects to the model."""

    def __init__(self, gateway: Gateway, *, agent: str, session: str, purpose: str,
                 limits: Limits | None = None,
                 routes: frozenset[tuple[str, str]] | None = None):
        if routes is not None and (type(routes) is not frozenset or any(
                type(route) is not tuple or len(route) != 2 or
                any(type(field) is not str or not field for field in route)
                for route in routes)):
            raise ValueError("Use a frozen set of (tool, destination) pairs.")
        self._routes = routes
        if any(type(x) is not str or not x.isprintable() or not x.strip() or len(x) > limit
               for x, limit in ((agent, 128), (session, 128), (purpose, 512))):
            raise ValueError("Invalid host identity, session or purpose.")
        if limits is not None and type(limits) is not Limits:
            raise ValueError("Expected immutable run limits.")
        self._family = _Family(session, limits or Limits())
        self._depth = 0
        self._gateway = gateway
        self._identity = {"agent": agent, "session": session, "purpose": purpose}
        self._sources: dict[str, Source] = {}
        self._outbox: list[Delivery] = []
        self._lock = Lock()

    def observe(self, source: Source) -> str:
        """Host only. Label each authorized input before exposing its text."""
        if type(source) is not Source or type(source.text) is not str:
            raise ValueError("Expected a catalog source with text.")
        with self._lock, self._family.lock:
            self._family.ensure_active()
            key = source.version_id
            _lineage([source.metadata()], key)
            if key == "context" or (key in self._sources and self._sources[key] != source):
                raise ValueError("Reserved or reused source version.")
            if key not in self._sources and len(self._sources) >= 63:
                raise ValueError("Context exceeds the graph size limit.")
            self._sources[key] = source
            return source.text

    def handoff(self, *, agent: str, session: str, purpose: str,
                routes: frozenset[tuple[str, str]] | None = None) -> "Run":
        """Fork a fresh context with all input labels and an empty outbox.

        The host must isolate the two runs after this point. Future reads in
        either process must be recorded separately before exposing their text.
        """
        with self._lock, self._family.lock:
            self._family.ensure_active()
            if type(session) is not str or session in self._family.sessions:
                raise ValueError("A handoff requires a unique session in this run family.")
            if not self._sources:
                raise ValueError("Cannot transfer an unrecorded context.")
            limits = self._family.limits
            if limits.max_depth is not None and self._depth >= limits.max_depth:
                raise PermissionError("Handoff depth exhausted.")
            if limits.max_sessions is not None and len(self._family.sessions) >= limits.max_sessions:
                raise PermissionError("Session budget exhausted.")
            child = Run(self._gateway, agent=agent, session=session, purpose=purpose,
                        routes=self._routes if routes is None else routes)
            if self._routes is not None and not child._routes.issubset(self._routes):
                raise PermissionError("Delegation cannot expand route permissions.")
            child._sources = self._sources.copy()  # Source values are frozen.
            child._depth = self._depth + 1
            child._family = self._family
            self._family.sessions.add(session)
            return child

    def _build(self, request: dict) -> dict:
        self._family.ensure_active()
        if type(request) is not dict:
            raise ValueError("Expected a tool request.")
        args = request.copy()
        if args.keys() != {"tool", "destination", "payload"} or any(
                type(v) is not str for v in args.values()):
            raise ValueError("Provide only tool, destination and payload as strings.")
        if self._routes is not None and (args["tool"], args["destination"]) not in self._routes:
            raise PermissionError("Route outside this run's permissions.")
        if not self._sources:
            raise ValueError("No recorded context. Stop this run.")
        nodes = [s.metadata() for s in self._sources.values()]
        nodes.append({"id": "context", "kind": "transform", "label": "All observed inputs",
                      "parents": list(self._sources)})
        return {**self._identity, **args, "nodes": nodes, "root": "context"}

    def review_copy(self, request: dict) -> dict:
        """Independent snapshot for the host's authenticated review channel."""
        with self._lock, self._family.lock:
            proposal = self._build(request)
            self._gateway.check(proposal)
            return proposal

    def submit(self, request: dict, token: str | None = None) -> dict:
        """Rebuild from current context and capture only authorized mock deliveries."""
        with self._lock, self._family.lock:
            proposal = self._build(request)
            self._gateway.check(proposal)
            # Reserve before the journal write. Unknown commit status must
            # leave the slot charged. Only explicit denials release it.
            size = len(proposal["payload"].encode("utf-8"))
            self._family.reserve(size)
            result = self._gateway.authorize(proposal, token)
            if result["authorized"] is True:
                self._outbox.append(Delivery(proposal["tool"], proposal["destination"],
                                             proposal["payload"], result["seq"]))
            else:
                self._family.refund(size)
            return result

    def stop_family(self) -> None:
        """Wait for in-flight submissions and reject all future work in this family."""
        with self._family.lock:
            self._family.stopped = True

    def usage(self) -> dict:
        """Return a consistent host-only snapshot without session identifiers."""
        with self._family.lock:
            return {"depth": self._depth, "sessions": len(self._family.sessions),
                    "deliveries_reserved": self._family.deliveries,
                    "bytes_reserved": self._family.bytes_used}

    @property
    def outbox(self) -> tuple[Delivery, ...]:
        with self._lock:
            return tuple(self._outbox)
