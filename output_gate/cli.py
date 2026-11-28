import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys

from . import __version__
from .backends import DemoBackend, JsonLLMBackend, PROMPT_VERSION, DETECT, VERIFY, REWRITE
from .engine import Gate
from .models import Case, GateError
from .reporting import write_run


def load_cases(path):
    raw = Path(path).read_bytes()
    cases = []
    seen = set()
    for number, line in enumerate(raw.decode("utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        try:
            case = Case.parse(json.loads(line))
            if case.id in seen:
                raise GateError("duplicate case ID")
        except (ValueError, TypeError, KeyError):
            raise GateError(f"invalid case at line {number}; check the documented schema") from None
        seen.add(case.id)
        cases.append(case)
    if not cases:
        raise GateError("input contains no cases")
    return cases, hashlib.sha256(raw).hexdigest()


def main(argv=None):
    parser = argparse.ArgumentParser(description="English post-generation output gate research prototype")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--input", required=True, help="JSONL cases without reference labels")
    parser.add_argument("--out", required=True, help="new output directory; existing directories are never overwritten")
    parser.add_argument("--backend", choices=("demo", "llm"), default="demo")
    parser.add_argument("--endpoint", help="explicit Chat Completions URL; HTTPS or localhost HTTP")
    parser.add_argument("--model", help="provider model identifier")
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--max-tokens", type=int, default=4096)
    args = parser.parse_args(argv)
    try:
        if Path(args.out).exists():
            raise GateError("output directory already exists; choose a new --out")
        cases, data_hash = load_cases(args.input)
        if args.backend == "llm":
            if not args.endpoint or not args.model:
                raise GateError("llm requires --endpoint and --model; API key is read only from OUTPUT_GATE_API_KEY")
            backend = JsonLLMBackend(args.endpoint, args.model, os.environ.get("OUTPUT_GATE_API_KEY", ""),
                                     args.timeout, args.max_tokens)
        else:
            if args.endpoint or args.model:
                raise GateError("endpoint/model are only used with --backend llm")
            backend = DemoBackend()
        gate = Gate(backend)
        results = []
        for case in cases:
            results.append(gate.run(case))
            # Do not print user text or provider responses to the terminal.
            print(f"{len(results)}/{len(cases)}: {results[-1]['status']}", file=sys.stderr)
        metadata = {"version": __version__, "prompt_version": PROMPT_VERSION,
                    "prompt_sha256": hashlib.sha256((DETECT + VERIFY + REWRITE).encode()).hexdigest(),
                    "input_sha256": data_hash, "backend": backend.name, "model": args.model,
                    "created_at_utc": datetime.now(timezone.utc).isoformat(),
                    "max_passes": 2, "retrieval": "lexical-v1", "max_results_per_retrieval": 8,
                    "timeout_seconds": args.timeout if args.backend == "llm" else None,
                    "max_output_tokens_per_call": args.max_tokens if args.backend == "llm" else None}
        summary = write_run(args.out, results, metadata)
        print(json.dumps({"output": str(Path(args.out).resolve()), "summary": summary}, ensure_ascii=False, indent=2))
        return 2 if any(r["status"] == "error" for r in results) else 0
    except (GateError, OSError, UnicodeError) as error:
        # OS error paths can be sensitive; avoid including arbitrary paths or request bodies.
        print(str(error) if isinstance(error, GateError) else "Could not read/write local files.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
