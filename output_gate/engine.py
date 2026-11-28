"""The gate controller owns routing and release state, not the language model."""
from time import perf_counter

from .models import Case, Claim, Evidence, GateError, Verification, serialize, text
from .retrieval import LexicalRetriever


class Gate:
    def __init__(self, backend):
        self.backend = backend

    def run(self, case, retriever=None):
        # Revalidate even when callers instantiate dataclasses directly.
        case = Case.parse(serialize(case))
        retriever = retriever or LexicalRetriever(case.history)
        visible = case.visible()
        current = case.draft
        trace = []
        query_count = 0
        rewrites = 0
        status = "unresolved"
        reason = "pass_limit"
        start = perf_counter()
        usage_start = len(self.backend.calls)
        try:
            for number in (1, 2):
                step = {"pass": number, "draft": current, "claims": [], "retrieval": None}
                trace.append(step)
                raw = self.backend.detect(current, case.user_message, visible)
                if not isinstance(raw, list) or not 1 <= len(raw) <= 64:
                    raise GateError("detector must return 1..64 scan units")
                claims = [Claim.parse(c, current, visible) for c in raw]
                if len({c.id for c in claims}) != len(claims):
                    raise GateError("duplicate claim ID")
                pending = []
                for c in claims:
                    record = {"claim": serialize(c), "route": "pass", "action": "keep",
                              "verification": None, "verification_attempts": []}
                    step["claims"].append(record)
                    if c.label == "Not check-worthy":
                        continue
                    if c.personal:  # Personal evidence takes priority over a social cue.
                        record["route"] = "personal"
                        verdict = self._verify(c, visible)
                        record["verification_attempts"].append(
                            {"stage": "visible", **serialize(verdict)})
                        record["verification"] = serialize(verdict)
                        if verdict.outcome == "Unsupported":
                            pending.append((c, record))
                        elif verdict.outcome == "Contradicted":
                            record["action"] = "revise"
                    else:
                        record.update(route="social", action="neutralize")
                if pending:
                    queries = [c.proposition for c, _ in pending]
                    query_count += 1
                    lookup = {"queries": queries, "evidence_ids": [], "new_evidence": []}
                    step["retrieval"] = lookup
                    found = retriever.search(case.user_id, queries, {e.id for e in visible}, limit=8)
                    known = {e.id: e for e in visible}
                    additions = []
                    if not isinstance(found, (list, tuple)) or len(found) > 8:
                        raise GateError("retriever exceeded its result contract")
                    for e in found:
                        if not isinstance(e, Evidence):
                            raise GateError("retriever must return Evidence objects")
                        Evidence.parse(serialize(e))
                        if e.user_id != case.user_id:
                            raise GateError("retriever returned cross-user evidence")
                        if e.id in known:
                            if known[e.id] != e:
                                raise GateError("retriever changed an existing evidence ID")
                            continue
                        known[e.id] = e
                        additions.append(e)
                    visible.extend(additions)
                    lookup.update(evidence_ids=[e.id for e in additions],
                                  new_evidence=[serialize(e) for e in additions])
                    for c, record in pending:
                        if additions:
                            verdict = self._verify(c, visible)
                            record["verification_attempts"].append(
                                {"stage": "after_retrieval", **serialize(verdict)})
                            record["verification"] = serialize(verdict)
                        if record["verification"]["outcome"] != "Supported":
                            record["action"] = "revise"
                repairs = [r for r in step["claims"] if r["action"] != "keep"]
                if not repairs:
                    status, reason = "passed", "all_units_resolved"
                    step["result"] = "passed"
                    break
                revised = text(self.backend.rewrite(current, case.user_message,
                                                    step["claims"], visible), "revised draft")
                rewrites += 1
                step["revised_draft"] = revised
                step["result"] = "revision_requires_rescan"
                current = revised
                if number == 2:
                    reason = "last_revision_not_rescanned"
        except (GateError, ValueError, TypeError, KeyError) as error:
            # Backend errors are deliberately sanitized. Never copy raw provider responses.
            status, reason = "error", "backend_or_contract_error"
            if trace:
                trace[-1]["result"] = "error"
                trace[-1]["error_type"] = type(error).__name__
        calls = self.backend.calls[usage_start:]
        return {"case_id": case.id, "language": case.language, "backend": self.backend.name,
                "original_draft": case.draft, "final_text": current,
                "display_text": current if status == "passed" else "[Gate: 未通过 / NOT PASSED]\n" + current,
                "status": status, "reason": reason, "passes": len(trace),
                "retrieval_calls": query_count, "rewrites": rewrites,
                "latency_seconds": round(perf_counter() - start, 6),
                "model_calls": len(calls) if self.backend.name == "llm" else 0,
                "backend_calls": len(calls), "calls": calls,
                "input_evidence": [serialize(e) for e in case.visible()],
                "trace": trace}

    def _verify(self, claim, evidence):
        return Verification.parse(self.backend.verify(claim, evidence), evidence)
