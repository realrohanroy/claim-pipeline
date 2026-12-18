"""Run the pipeline over a labelled split and report the v2 metrics.

    python -m evals.run                       # golden set, model from LLM_MODEL
    python -m evals.run --split smoke         # 15-document subset
    python -m evals.run --split holdout       # only before a release
    python -m evals.run --split stress        # planted inconsistencies: are they flagged?
    python -m evals.run --gate                # exit 1 if worse than evals/baseline.json
    python -m evals.run --write-baseline      # make this run the new baseline

Writes eval_report.json and summary.md to evals/results/<timestamp>_<split>_<model>/.
This calls the real LLM provider and costs money; nothing is cached yet.
"""

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from evals.score import AGENTS, UNCLASSIFIED, pages_from_classification, score

ROOT = Path(__file__).parent
AGENT_CALL_NAMES = {"id": "id_agent", "discharge": "discharge_agent", "bill": "bill_agent"}
STATE_KEYS = {"id": "id_data", "discharge": "discharge_data", "bill": "billing_data"}


def load_split(split: str) -> list[tuple[dict, Path]]:
    folder = ROOT / ("golden" if split == "smoke" else split)
    docs = []
    for label_path in sorted(folder.glob("*/label.json")):
        label = json.loads(label_path.read_text(encoding="utf-8"))
        if split == "smoke" and not label.get("smoke"):
            continue
        docs.append((label, label_path.parent / "document.pdf"))
    if not docs:
        sys.exit(f"No documents found for split '{split}' in {folder}. Run: python -m evals.generate")
    return docs


def load_pricing(model: str) -> dict | None:
    prices = json.loads((ROOT / "pricing.json").read_text(encoding="utf-8")).get("models", {})
    entry = prices.get(model)
    if entry and entry.get("input_per_1m_usd") is not None and entry.get("output_per_1m_usd") is not None:
        return entry
    return None


def run_document(label: dict, pdf_path: Path, graph, pricing: dict | None) -> dict:
    from services import llm
    from services.pdf_loader import extract_pages_from_pdf

    n_pages = len(label["pages"])
    result = {"id": label["id"], "status": "ok", "error": None, "pred_pages": [UNCLASSIFIED] * n_pages,
              "outputs": {}, "agent_calls": {a: None for a in AGENTS}, "errors": []}
    start = time.perf_counter()
    with llm.track_usage() as usage:
        try:
            errors: list = []
            pages = extract_pages_from_pdf(pdf_path.read_bytes(), errors)
            state = graph.invoke({"claim_id": label["id"], "pages": pages, "errors": errors})
            classification = state["classification"]
            result["errors"] = state.get("errors", [])
            result["review"] = state["result"]["review"]
            result["agent_meta"] = {a: (state.get("agent_meta") or {}).get(n) for a, n in AGENT_CALL_NAMES.items()}
            result["classification"] = classification
            result["pred_pages"] = pages_from_classification(classification, n_pages)
            result["outputs"] = {a: state.get(STATE_KEYS[a]) or {} for a in AGENTS}
        except Exception as exc:  # one bad document must not stop the run
            result["status"] = "failed"
            result["error"] = f"{type(exc).__name__}: {exc}"
    result["latency_s"] = time.perf_counter() - start
    for agent, call_name in AGENT_CALL_NAMES.items():
        calls = [c for c in usage.calls if c.name == call_name]
        if calls:
            result["agent_calls"][agent] = "error" if any(c.error for c in calls) else "ok"
    result["llm_calls"] = [{"name": c.name, "model": c.model, "prompt_tokens": c.prompt_tokens,
                            "completion_tokens": c.completion_tokens, "latency_s": round(c.latency_s, 3),
                            "error": c.error} for c in usage.calls]
    result["prompt_tokens"] = usage.prompt_tokens
    result["completion_tokens"] = usage.completion_tokens
    result["cost_usd"] = (
        usage.prompt_tokens / 1e6 * pricing["input_per_1m_usd"] + usage.completion_tokens / 1e6 * pricing["output_per_1m_usd"]
        if pricing else None
    )
    return result


# ------------------------------------------------------------------ baseline and gate

def headline(metrics: dict) -> dict:
    f = metrics["fields"]["agents"]
    return {
        "routing_page_accuracy": metrics["routing"]["page_accuracy"],
        **{f"{a}_f1": f[a]["f1"] for a in AGENTS},
        "schema_validity": metrics["schema"]["validity"],
    }


def compare(current: dict, baseline: dict, thresholds: dict) -> list[str]:
    """Return the list of gate failures (empty means pass)."""
    failures = []
    tol = thresholds["max_drop_points"] / 100
    for key in ["routing_page_accuracy", *(f"{a}_f1" for a in AGENTS)]:
        cur, base = current.get(key), baseline.get(key)
        if cur is None or base is None:
            continue
        if cur < base - tol:
            failures.append(f"{key} dropped from {base:.3f} to {cur:.3f} (tolerance {thresholds['max_drop_points']} points)")
    if thresholds.get("enforce_targets"):
        sv = current.get("schema_validity")
        if sv is not None and sv < thresholds["schema_validity_min"]:
            failures.append(f"schema_validity {sv:.3f} is below the target {thresholds['schema_validity_min']}")
    return failures


# ------------------------------------------------------------------ reporting

def _fmt(x, pct=True):
    if x is None:
        return "n/a"
    return f"{x * 100:.1f}%" if pct else f"{x:.2f}"


def summary_markdown(report: dict) -> str:
    m, meta = report["metrics"], report["meta"]
    r, f, s, rt = m["routing"], m["fields"], m["schema"], m["runtime"]
    lines = [
        f"# Eval: {meta['split']} split, {meta['model']}",
        "",
        f"Run {meta['started_at']} on commit `{meta['git_commit']}`, {meta['documents']} documents, label version {meta['label_version']}.",
        "",
        "| Metric | Value | Count |",
        "| --- | --- | --- |",
        f"| Routing accuracy (pages) | {_fmt(r['page_accuracy'])} | {r['pages_correct']}/{r['pages_total']} |",
        f"| Documents with every page routed right | {_fmt(r['documents_fully_correct'] / r['documents_total'])} | {r['documents_fully_correct']}/{r['documents_total']} |",
    ]
    for a in AGENTS:
        ag = f["agents"][a]
        lines.append(f"| {a} agent field F1 | {_fmt(ag['f1'])} | tp {ag['tp']}, fp {ag['fp']}, fn {ag['fn']} |")
    fz = f["agents"]["discharge"]["diagnosis_fuzzy_match"]
    lines += [
        f"| Diagnosis fuzzy match (ratio >= 0.85) | {_fmt(fz['match'] / fz['total'] if fz['total'] else None)} | {fz['match']}/{fz['total']} |",
        f"| Documents fully correct (all fields) | {_fmt(f['exact_match_rate'])} | {f['documents_exact_match']}/{f['documents_total']} |",
        f"| Schema validity, first try | {_fmt(s['validity'])} | {s['valid']}/{s['total']} |",
        f"| Schema validity after retries | {_fmt(s.get('final_validity'))} | {s.get('valid_after_retries', '-')}/{s['total']}, {s.get('retries', 0)} retries |",
        f"| Job success | {_fmt(rt['job_success_rate'])} | {rt['jobs_ok']}/{rt['jobs_total']} |",
        f"| Latency p50 / p95 per document | {_fmt(rt['latency_p50_s'], False)} s / {_fmt(rt['latency_p95_s'], False)} s | |",
        f"| Tokens per document (prompt / completion) | {_fmt(rt['prompt_tokens_per_doc'], False)} / {_fmt(rt['completion_tokens_per_doc'], False)} | |",
        f"| Cost per document | {'$' + format(rt['cost_per_doc_usd'], '.5f') if rt['cost_per_doc_usd'] is not None else 'n/a'} | |",
        "",
        "## Routing recall per type",
        "",
        "| Type | Recall | Precision | Support |",
        "| --- | --- | --- | --- |",
    ]
    for t, v in r["per_class"].items():
        lines.append(f"| {t} | {_fmt(v['recall'])} | {_fmt(v['precision'])} | {v['support']} |")
    cols = list(r["confusion"].keys()) + ["multiple", "unclassified"]
    lines += ["", "## Confusion matrix (rows: true type, columns: predicted)", "",
              "| true \\ pred | " + " | ".join(c[:10] for c in cols) + " |",
              "| --- " * (len(cols) + 1) + "|"]
    for t, row in r["confusion"].items():
        lines.append(f"| {t} | " + " | ".join(str(row.get(c, 0)) for c in cols) + " |")
    rv = m.get("review")
    if rv:
        lines += ["", "## Review flags (scalar fields of agents that ran)", "",
                  "| Metric | Value | Count |", "| --- | --- | --- |",
                  f"| Wrong fields caught by needs_review | {_fmt(rv['catch_rate'])} | {rv['wrong_and_flagged']}/{rv['wrong_fields']} |",
                  f"| Fields flagged for review | {_fmt(rv['review_rate'])} | {rv['flagged_fields']}/{rv['fields_judged']} |",
                  f"| Flagged fields that were wrong | {_fmt(rv['flag_precision'])} | {rv['wrong_and_flagged']}/{rv['flagged_fields']} |"]
        for bucket, v in rv["confidence_buckets"].items():
            if v.get("fields"):
                op = ">=" if bucket == "high" else "<"
                lines.append(f"| Wrong rate, confidence {op} {rv['confidence_threshold']} | "
                             f"{_fmt(v['wrong'] / v['fields'])} | {v['wrong']}/{v['fields']} |")
        lines += ["", f"Flag reasons: {rv['flag_reasons'] or 'none'}", "", f"Checks: {rv['checks']}"]
    st = m.get("stress")
    if st:
        lines += ["", "## Stress set: planted problems", "",
                  f"Documents where every expected flag and failed check appeared: {st['detected']}/{st['documents']}. "
                  f"Expected flags raised: {_fmt(st['flag_recall'])}; expected check failures: {_fmt(st['check_recall'])}. "
                  f"Extra flags: {st['extra_flags']}; unexpected check failures: {st['unexpected_check_failures']}.", "",
                  "| Case | Detected | Docs with extra flags |", "| --- | --- | --- |"]
        for case, v in st["per_case"].items():
            lines.append(f"| {case} | {v.get('detected', 0)}/{v['docs']} | {v.get('docs_with_extra_flags', 0)} |")
        for ex in st["extra_examples"]:
            lines.append(f"\n- {ex['id']}: extra flags {ex['extra_flags']}, unexpected check failures {ex['unexpected_check_failures']}")
    if rt["cost_note"]:
        lines += ["", f"Note: {rt['cost_note']}"]
    if report.get("gate"):
        g = report["gate"]
        lines += ["", f"## Gate: {'PASS' if not g['failures'] else 'FAIL'} against {g['baseline']}"]
        lines += [f"- {x}" for x in g["failures"]]
    return "\n".join(lines) + "\n"


def _git_commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                              cwd=ROOT.parent, check=True).stdout.strip()
    except Exception:
        return "unknown"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Run the claim pipeline eval.")
    ap.add_argument("--split", choices=["golden", "smoke", "holdout", "stress"], default="golden")
    ap.add_argument("--limit", type=int, help="only the first N documents (debugging)")
    ap.add_argument("--out", type=Path, default=ROOT / "results")
    ap.add_argument("--baseline", type=Path, default=ROOT / "baseline.json")
    ap.add_argument("--gate", action="store_true", help="exit 1 when metrics regress past tolerance")
    ap.add_argument("--write-baseline", action="store_true")
    args = ap.parse_args(argv)

    from graph.workflow import build_graph
    from services.config import get_settings

    model = get_settings().llm_model
    docs = load_split(args.split)[: args.limit]
    pricing = load_pricing(model)
    graph = build_graph()
    started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    results = []
    for i, (label, pdf) in enumerate(docs, 1):
        res = run_document(label, pdf, graph, pricing)
        results.append(res)
        print(f"[{i}/{len(docs)}] {label['id']} {res['status']} {res['latency_s']:.1f}s", flush=True)

    labels = [d[0] for d in docs]
    metrics = score(labels, results, get_settings().review_confidence_threshold)
    report = {
        "meta": {"split": args.split, "model": model, "started_at": started, "git_commit": _git_commit(),
                 "documents": len(docs), "label_version": labels[0]["label_version"], "limit": args.limit},
        "headline": headline(metrics),
        "metrics": metrics,
        "documents": results,
    }

    thresholds = json.loads((ROOT / "thresholds.json").read_text(encoding="utf-8"))
    failures = []
    if args.baseline.exists():
        base = json.loads(args.baseline.read_text(encoding="utf-8"))
        same_labels = base["meta"].get("label_version") == report["meta"]["label_version"]
        if base["meta"]["split"] == args.split and not args.limit and same_labels:
            failures = compare(report["headline"], base["headline"], thresholds)
            report["gate"] = {"baseline": str(args.baseline.name), "failures": failures}
        elif not same_labels:
            # Scores on different labels are not comparable; a gate run must not pass silently.
            failures = [f"baseline uses label version {base['meta'].get('label_version')}, this run uses "
                        f"{report['meta']['label_version']}: re-run and --write-baseline after a label change"]
            report["gate"] = {"baseline": str(args.baseline.name), "failures": failures}

    stamp = started.replace(":", "").replace("-", "")
    out_dir = args.out / f"{stamp}_{args.split}_{model.replace('/', '_')}"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "eval_report.json").write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    md = summary_markdown(report)
    (out_dir / "summary.md").write_text(md, encoding="utf-8")
    print(md)
    print(f"Wrote {out_dir}")

    if args.write_baseline:
        if args.limit:
            sys.exit("Refusing to write a baseline from a --limit run.")
        args.baseline.write_text(json.dumps({"meta": report["meta"], "headline": report["headline"]}, indent=2) + "\n",
                                 encoding="utf-8")
        print(f"Baseline written to {args.baseline}")
    if args.gate and failures:
        print("GATE FAILED", *failures, sep="\n- ")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
