"""CLI.

    python -m amt_encoder run                 # Claude (needs ANTHROPIC_API_KEY or a warm cache)
    python -m amt_encoder run --provider mock # offline, no network
    python -m amt_encoder evaluate            # accuracy vs human-reviewed ground truth
    python -m amt_encoder serve               # open the review console on :8000
"""
import argparse
import functools
import http.server
import socketserver
from collections import Counter

from . import config
from .pipeline import run
from .evaluate import evaluate
from .report import all_rows, write_all


def cmd_run(args):
    print(f"AMT invoice encoder - provider={args.provider} model={args.model}")
    results = run(args.provider, args.model)
    if not results["invoices"]:
        raise SystemExit("\nNo document could be processed:\n  " + results["errors"][0]["error"]
                         if results["errors"] else "\nNo documents found.")
    paths = write_all(results)
    rows = all_rows(results)
    conf = Counter(r["Confidence"] for r in rows)
    review = sum(r["Needs_Review"] == "YES" for r in rows)
    st = results["meta"]["llm_stats"]
    print(f"\n{len(results['invoices'])} documents, {len(rows)} lines | "
          f"HIGH {conf['HIGH']} / MEDIUM {conf['MEDIUM']} / LOW {conf['LOW']} | {review} to review")
    if results["errors"]:
        print(f"{len(results['errors'])} document(s) failed: {results['errors']}")
    print(f"LLM calls {st['calls']} (cache hits {st['cache_hits']}), tokens in/out "
          f"{st['input_tokens']}/{st['output_tokens']}")
    for k, p in paths.items():
        print(f"  {k:5} -> {p.relative_to(config.ROOT)}")


def cmd_evaluate(args):
    r = evaluate()
    print(f"Entity gate accuracy: {r['entity_accuracy']}   Item code accuracy: {r['line_accuracy']}")
    for m in r["misses"]:
        print("  miss:", m)


def cmd_serve(args):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(config.OUTPUT_DIR))
    with socketserver.TCPServer(("0.0.0.0", args.port), handler) as httpd:
        print(f"Review console: http://localhost:{args.port}/review.html  (Ctrl+C to stop)")
        httpd.serve_forever()


def main():
    p = argparse.ArgumentParser(prog="amt_encoder")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="process every PDF in data/invoices")
    r.add_argument("--provider", default=config.LLM_PROVIDER, choices=["claude", "mock"])
    r.add_argument("--model", default=config.CLAUDE_MODEL)
    r.set_defaults(func=cmd_run)
    e = sub.add_parser("evaluate", help="compare output with tests/expected.json")
    e.set_defaults(func=cmd_evaluate)
    s = sub.add_parser("serve", help="serve the review console")
    s.add_argument("--port", type=int, default=8000)
    s.set_defaults(func=cmd_serve)
    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
