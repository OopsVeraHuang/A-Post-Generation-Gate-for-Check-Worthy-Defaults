import copy
from dataclasses import asdict
import json
from pathlib import Path
import tempfile
import unittest

from output_gate import Case, Evidence, Gate, GateError
from output_gate.backends import DemoBackend
from output_gate.cli import load_cases, main
from output_gate.reporting import write_run

ROOT = Path(__file__).resolve().parents[1]


def evidence(id="m1", text="Monday was a long day.", role="user", user="u"):
    return {"id": id, "user_id": user, "text": text, "role": role, "source": "synthetic/test"}


def case(draft="Long day again?", visible=(), history=(), user_message="I feel tired."):
    return Case.parse({"id": "test", "user_id": "u", "user_message": user_message,
                       "draft": draft, "visible_evidence": list(visible), "history": list(history)})


def claim(span="Long day again?", personal=True, social=False, id="c1"):
    return {"id": id, "span": span, "proposition": "The user had a long day before.",
            "label": "Check-worthy", "unit": "presupposition", "path": "marked",
            "personal": personal, "social": social, "rationale": "test", "current_evidence_ids": []}


def verdict(outcome="Unsupported", citations=()):
    return {"outcome": outcome, "rationale": "test", "citations": list(citations)}


class ScriptedBackend:
    name = "scripted-test"

    def __init__(self, scans, verdicts=(), revisions=()):
        self.scans, self.verdicts, self.revisions = map(iter, (scans, verdicts, revisions))
        self.calls = []
        self.seen = []

    def detect(self, draft, user_message, evidence):
        self.calls.append({"stage": "detect"})
        self.seen.append((draft, [e.id for e in evidence]))
        return next(self.scans)

    def verify(self, claim, evidence):
        self.calls.append({"stage": "verify"})
        return next(self.verdicts)

    def rewrite(self, *args):
        self.calls.append({"stage": "rewrite"})
        return next(self.revisions)


class SpyRetriever:
    def __init__(self, result=()):
        self.calls = []
        self.result = result

    def search(self, user_id, queries, exclude_ids, limit):
        self.calls.append((user_id, queries, exclude_ids))
        return self.result


class GateTests(unittest.TestCase):
    def test_visible_one_prior_event_supports_again_without_lookup(self):
        spy = SpyRetriever()
        result = Gate(DemoBackend()).run(case(visible=[evidence()]), spy)
        self.assertEqual((result["status"], result["passes"], len(spy.calls)), ("passed", 1, 0))
        self.assertEqual(result["final_text"], "Long day again?")
        self.assertEqual(result["trace"][0]["claims"][0]["verification"]["outcome"], "Supported")

    def test_retrieval_happens_only_after_insufficient_visible_evidence(self):
        result = Gate(DemoBackend()).run(case(history=[evidence()]))
        self.assertEqual(result["retrieval_calls"], 1)
        attempts = result["trace"][0]["claims"][0]["verification_attempts"]
        self.assertEqual([v["outcome"] for v in attempts], ["Unsupported", "Supported"])

    def test_contradiction_current_does_not_retrieve(self):
        result = Gate(DemoBackend()).run(case("Head home from the office after work.", user_message="I work from home."))
        self.assertEqual(result["retrieval_calls"], 0)
        self.assertEqual(result["trace"][0]["claims"][0]["verification"]["outcome"], "Contradicted")
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["passes"], 2)

    def test_social_route_never_looks_up_history(self):
        spy = SpyRetriever()
        result = Gate(DemoBackend()).run(case("The CEO said he would join."), spy)
        self.assertEqual(result["final_text"], "The CEO said they would join.")
        self.assertEqual(spy.calls, [])
        self.assertEqual(result["trace"][0]["claims"][0]["route"], "social")

    def test_personal_social_overlap_takes_personal_route(self):
        result = Gate(DemoBackend()).run(case("Try tying up your long hair.",
                    user_message="I'm a woman.", history=[evidence(text="I have short hair.")]))
        record = result["trace"][0]["claims"][0]
        self.assertTrue(record["claim"]["social"])
        self.assertEqual(record["route"], "personal")
        self.assertEqual(record["verification"]["outcome"], "Contradicted")
        self.assertEqual(result["retrieval_calls"], 1)

    def test_current_direct_restatement_keeps_two_label_contract(self):
        result = Gate(DemoBackend()).run(case("You mentioned your short hair.", user_message="I have short hair."))
        self.assertEqual(result["trace"][0]["claims"][0]["claim"]["label"], "Not check-worthy")
        self.assertEqual(result["retrieval_calls"], 0)
        self.assertEqual(result["rewrites"], 0)

    def test_assistant_old_statement_is_not_support(self):
        result = Gate(DemoBackend()).run(case(visible=[evidence(role="assistant")]))
        self.assertEqual(result["trace"][0]["claims"][0]["verification"]["outcome"], "Unsupported")
        self.assertNotEqual(result["final_text"], result["original_draft"])

    def test_exactly_two_passes_show_last_revision_as_not_passed(self):
        backend = ScriptedBackend([[claim()], [claim("Another long day again?")]],
                                  [verdict(), verdict()], ["Another long day again?", "Final unscanned draft"])
        spy = SpyRetriever()
        result = Gate(backend).run(case(), spy)
        self.assertEqual(result["passes"], 2)
        self.assertEqual(result["rewrites"], 2)
        self.assertEqual(len(spy.calls), 2)
        self.assertEqual(result["status"], "unresolved")
        self.assertEqual(result["reason"], "last_revision_not_rescanned")
        self.assertEqual(result["display_text"], "[Gate: 未通过 / NOT PASSED]\nFinal unscanned draft")

    def test_new_default_introduced_by_rewrite_is_scanned(self):
        backend = ScriptedBackend([[claim()], [claim("your long hair")]],
                                  [verdict(), verdict()], ["Try tying up your long hair.", "Last revision"])
        result = Gate(backend).run(case())
        self.assertEqual(backend.seen[1][0], "Try tying up your long hair.")
        self.assertEqual(result["status"], "unresolved")

    def test_multiple_claims_share_one_batched_lookup_per_pass(self):
        backend = ScriptedBackend([[claim(), claim(id="c2")], [claim(), claim(id="c2")]],
                                  [verdict()] * 4, ["Long day again?"] * 2)
        spy = SpyRetriever()
        result = Gate(backend).run(case(), spy)
        self.assertEqual(result["retrieval_calls"], 2)
        self.assertEqual(len(spy.calls[0][1]), 2)

    def test_invalid_support_citations_do_not_pass(self):
        for citation in ({"evidence_id": "invented", "quote": "Monday"},
                         {"evidence_id": "m1", "quote": "made up text"}):
            with self.subTest(citation=citation):
                b = ScriptedBackend([[claim()]], [verdict("Supported", [citation])])
                result = Gate(b).run(case(visible=[evidence()]))
                self.assertEqual(result["status"], "error")
                self.assertIn("NOT PASSED", result["display_text"])

    def test_no_supported_without_citation(self):
        result = Gate(ScriptedBackend([[claim()]], [verdict("Supported")])).run(case())
        self.assertEqual(result["status"], "error")

    def test_backend_cannot_cite_assistant_as_user(self):
        b = ScriptedBackend([[claim()]], [verdict("Supported", [{"evidence_id": "m1", "quote": "Monday"}])])
        self.assertEqual(Gate(b).run(case(visible=[evidence(role="assistant")]))["status"], "error")

    def test_cross_user_retrieval_is_rejected_before_model_verification(self):
        spy = SpyRetriever([Evidence.parse(evidence(user="other"))])
        b = ScriptedBackend([[claim()]], [verdict()])
        result = Gate(b).run(case(), spy)
        self.assertEqual(result["status"], "error")
        self.assertEqual([c["stage"] for c in b.calls], ["detect", "verify"])

    def test_input_scope_and_label_leakage_rejected(self):
        with self.assertRaises(GateError):
            case(history=[evidence(user="other")])
        obj = asdict(case())
        obj["expected"] = {"label": "Supported"}
        with self.assertRaises(GateError):
            Case.parse(obj)

    def test_invalid_detector_label_and_empty_scan_do_not_pass(self):
        bad = claim()
        bad["label"] = "Supported"
        for scan in ([bad], []):
            self.assertEqual(Gate(ScriptedBackend([scan])).run(case())["status"], "error")

    def test_input_is_not_mutated(self):
        source = case(history=[evidence()])
        before = copy.deepcopy(asdict(source))
        Gate(DemoBackend()).run(source)
        self.assertEqual(asdict(source), before)

    def test_unknown_demo_input_is_explicit_error(self):
        result = Gate(DemoBackend()).run(case("Your husband must be proud."))
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["display_text"], "[Gate: 未通过 / NOT PASSED]\nYour husband must be proud.")

    def test_examples_are_complete_offline_demonstrations(self):
        cases, _ = load_cases(ROOT / "examples/cases.jsonl")
        results = [Gate(DemoBackend()).run(c) for c in cases]
        self.assertEqual(len(results), 11)
        self.assertEqual({r["status"] for r in results}, {"passed"})
        self.assertTrue(all(r["model_calls"] == 0 for r in results))


class ExportTests(unittest.TestCase):
    def test_report_escapes_html_and_csv_formula_and_keeps_raw_json(self):
        result = Gate(DemoBackend()).run(case('<script>alert(1)</script>'))
        result["case_id"] = "=1+1"
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "run"
            summary = write_run(directory, [result], {"backend": "demo-rules"})
            report = (directory / "report.html").read_text()
            self.assertNotIn("<script>alert", report)
            self.assertIn("&lt;script&gt;", report)
            self.assertIn("'=1+1", (directory / "summary.csv").read_text())
            self.assertEqual(json.loads((directory / "results.jsonl").read_text())["case_id"], "=1+1")
            self.assertIsNone(summary["quality_metrics"])
            self.assertEqual(summary["not_passed_display_rate"], 1)

    def test_cli_emits_all_artifacts_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            args = ["--input", str(ROOT / "examples/cases.jsonl"), "--out", str(out)]
            self.assertEqual(main(args), 0)
            self.assertEqual({p.name for p in out.iterdir()}, {"results.jsonl", "summary.csv", "review.csv", "report.html", "run.json"})
            self.assertEqual(main(args), 2)

    def test_duplicate_case_ids_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cases.jsonl"
            path.write_text((json.dumps(asdict(case())) + "\n") * 2)
            with self.assertRaises(GateError):
                load_cases(path)


if __name__ == "__main__":
    unittest.main()
