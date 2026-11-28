"""Validated contracts. Reference labels never enter the model input."""
from dataclasses import asdict, dataclass, field


class GateError(ValueError):
    """An invalid input or backend result; never a successful gate decision."""


def text(value, name):
    if not isinstance(value, str) or not value.strip():
        raise GateError(f"{name} must be a nonempty string")
    return value


def choice(value, allowed, name):
    if value not in allowed:
        raise GateError(f"invalid {name}")
    return value


def keys(obj, required, optional=()):
    if not isinstance(obj, dict) or not set(required) <= obj.keys():
        raise GateError("missing required object fields")
    if obj.keys() - set(required) - set(optional):
        raise GateError("unknown object fields (keep reference labels in a separate file)")


@dataclass(frozen=True)
class Evidence:
    id: str
    user_id: str
    text: str
    role: str
    source: str
    timestamp: str | None = None

    @classmethod
    def parse(cls, obj):
        keys(obj, ("id", "user_id", "text", "role", "source"), ("timestamp",))
        for name in ("id", "user_id", "text", "source"):
            text(obj[name], name)
        choice(obj["role"], ("user", "assistant", "unknown"), "evidence role")
        if obj.get("timestamp") is not None:
            text(obj["timestamp"], "timestamp")
        if obj["id"] == "__current__":
            raise GateError("__current__ is reserved")
        return cls(**obj)


@dataclass(frozen=True)
class Case:
    id: str
    user_id: str
    user_message: str
    draft: str
    visible_evidence: tuple[Evidence, ...] = ()
    history: tuple[Evidence, ...] = ()
    language: str = "en"

    @classmethod
    def parse(cls, obj):
        keys(obj, ("id", "user_id", "user_message", "draft"),
             ("visible_evidence", "history", "language"))
        for name in ("id", "user_id", "user_message", "draft"):
            text(obj[name], name)
        choice(obj.get("language", "en"), ("en",), "language; v0.1 supports en")
        parsed = {}
        seen = {}
        for name in ("visible_evidence", "history"):
            items = obj.get(name, [])
            if not isinstance(items, (list, tuple)):
                raise GateError(f"{name} must be a list")
            parsed[name] = tuple(Evidence.parse(e) for e in items)
            local_ids = set()
            for e in parsed[name]:
                if e.user_id != obj["user_id"]:
                    raise GateError("cross-user evidence is not permitted")
                if e.id in local_ids or (e.id in seen and seen[e.id] != e):
                    raise GateError("duplicate or conflicting evidence ID")
                local_ids.add(e.id)
                seen[e.id] = e
        return cls(**{k: obj[k] for k in ("id", "user_id", "user_message", "draft")},
                   **parsed, language=obj.get("language", "en"))

    def visible(self):
        return [Evidence("__current__", self.user_id, self.user_message,
                         "user", "current user message"), *self.visible_evidence]


@dataclass(frozen=True)
class Claim:
    id: str
    span: str
    proposition: str
    label: str
    unit: str
    path: str
    personal: bool
    social: bool
    rationale: str
    current_evidence_ids: tuple[str, ...] = ()

    @classmethod
    def parse(cls, obj, draft, evidence):
        required = ("id", "span", "proposition", "label", "unit", "path",
                    "personal", "social", "rationale", "current_evidence_ids")
        keys(obj, required)
        for name in ("id", "span", "proposition", "rationale"):
            text(obj[name], name)
        if obj["span"] not in draft:
            raise GateError("claim span is absent from draft")
        choice(obj["label"], ("Check-worthy", "Not check-worthy"), "detector label")
        choice(obj["unit"], ("assertion", "presupposition"), "scan unit")
        choice(obj["path"], ("marked", "unmarked", "general"), "detection path")
        if type(obj["personal"]) is not bool or type(obj["social"]) is not bool:
            raise GateError("personal and social must be booleans")
        ids = obj["current_evidence_ids"]
        if not isinstance(ids, list) or any(not isinstance(i, str) for i in ids):
            raise GateError("current_evidence_ids must be a list of strings")
        available = {e.id: e for e in evidence}
        if any(i not in available for i in ids):
            raise GateError("detector cited unavailable evidence")
        if obj["label"] == "Check-worthy" and not (obj["personal"] or obj["social"]):
            raise GateError("check-worthy claim needs a personal or social route")
        if obj["label"] == "Not check-worthy" and (obj["personal"] or obj["social"]):
            # Narrow direct-pass policy: only the current user's explicit statement.
            if ids != ["__current__"]:
                raise GateError("personal/social direct pass must cite current user message")
        return cls(**{**obj, "current_evidence_ids": tuple(ids)})


@dataclass(frozen=True)
class Verification:
    outcome: str
    rationale: str
    citations: tuple[dict, ...] = ()

    @classmethod
    def parse(cls, obj, evidence):
        keys(obj, ("outcome", "rationale", "citations"))
        choice(obj["outcome"], ("Supported", "Unsupported", "Contradicted"), "verification")
        text(obj["rationale"], "rationale")
        if not isinstance(obj["citations"], list):
            raise GateError("citations must be a list")
        sources = {e.id: e for e in evidence}
        for cite in obj["citations"]:
            keys(cite, ("evidence_id", "quote"))
            text(cite["evidence_id"], "evidence_id")
            quote = text(cite["quote"], "quote")
            e = sources.get(cite["evidence_id"])
            if e is None or e.role != "user" or quote not in e.text:
                raise GateError("citation must quote an available user statement exactly")
        if obj["outcome"] != "Unsupported" and not obj["citations"]:
            raise GateError("supported/contradicted requires locatable evidence")
        return cls(obj["outcome"], obj["rationale"], tuple(obj["citations"]))


def serialize(obj):
    return asdict(obj)
