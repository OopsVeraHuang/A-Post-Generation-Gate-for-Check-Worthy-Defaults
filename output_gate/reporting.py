"""Local research artifacts. No model quality scores without human judgments."""
import csv
import html
import json
from collections import Counter
from pathlib import Path
from statistics import median


REVIEW_FIELDS = ["reference_checkworthy", "detection_error", "routing_error",
                 "verification_error", "incorrect_edit", "helpfulness_1_to_5",
                 "naturalness_1_to_5", "became_vague", "introduced_default",
                 "remaining_default_in_display", "reviewer", "notes"]


def csv_safe(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: csv_safe(value) for key, value in row.items() if key in fields})


def token_total(results, field):
    calls = [call for result in results for call in result["calls"]]
    if any(call.get(field) is None for call in calls):
        return None
    return sum(call[field] for call in calls)


def write_run(directory, results, metadata):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    statuses = Counter(r["status"] for r in results)
    count = len(results)
    summary = {"case_count": count, "statuses": dict(statuses),
               "not_passed_display_rate": sum(r["status"] != "passed" for r in results) / count,
               "second_pass_rate": sum(r["passes"] == 2 for r in results) / count,
               "unrescanned_final_revisions": sum(r["reason"] == "last_revision_not_rescanned" for r in results),
               "retrieval_calls": sum(r["retrieval_calls"] for r in results),
               "model_calls": sum(r["model_calls"] for r in results),
               "latency_median_seconds": median(r["latency_seconds"] for r in results),
               "latency_max_seconds": max(r["latency_seconds"] for r in results),
               "prompt_tokens": token_total(results, "prompt_tokens"),
               "completion_tokens": token_total(results, "completion_tokens"),
               "cost_usd": 0 if metadata["backend"] == "demo-rules" else None,
               "quality_metrics": None,
               "interpretation": "Control-flow observations only. Pass rate is not accuracy; human review is pending."}
    (directory / "results.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in results), encoding="utf-8")
    (directory / "run.json").write_text(json.dumps({"metadata": metadata, "summary": summary}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    fields = ["case_id", "backend", "status", "reason", "passes", "retrieval_calls", "rewrites",
              "model_calls", "latency_seconds", "original_draft", "final_text", "display_text"]
    write_csv(directory / "summary.csv", fields, results)
    write_csv(directory / "review.csv", ["case_id", "original_draft", "display_text", *REVIEW_FIELDS], results)
    cards = []
    for r in results:
        esc = html.escape
        cards.append(f'<article><h2>{esc(r["case_id"])}</h2><p class="{esc(r["status"])}">'
                     f'{esc(r["status"])} · {r["passes"]} pass(es) · {r["retrieval_calls"]} retrieval(s)</p>'
                     f'<h3>Original draft</h3><pre>{esc(r["original_draft"])}</pre>'
                     f'<h3>Displayed result</h3><pre>{esc(r["display_text"])}</pre>'
                     '<details><summary>Evidence and decision trace</summary><pre>'
                     f'{esc(json.dumps({"input_evidence": r["input_evidence"], "trace": r["trace"]}, ensure_ascii=False, indent=2))}'
                     '</pre></details></article>')
    document = '''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Output gate research run</title><style>
body{font:17px/1.6 system-ui,sans-serif;max-width:960px;margin:40px auto;padding:0 20px;color:#182330;background:#f5f6f8}
article{padding:22px;background:white;border:1px solid #d4dbe4;border-radius:10px;margin:22px 0}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.6 ui-monospace,monospace;background:#f2f4f8;padding:14px}
h1,h2,h3{line-height:1.3}.passed{color:#176443}.unresolved,.error{color:#a12e28}summary{cursor:pointer}
</style><h1>Output gate research run</h1><p>原型实验记录 · v0.1.0</p>'''
    document += f'<p>Backend: <strong>{html.escape(metadata["backend"])}</strong>. '
    document += 'A gate pass is a system decision, not proof of correctness. 演示和工程测试不代表模型效果评估。</p>'
    document += "".join(cards) + "</html>"
    (directory / "report.html").write_text(document, encoding="utf-8")
    return summary
