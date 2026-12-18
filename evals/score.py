"""Turn per-document predictions into the metrics in the v2 PRD.

Pure functions over plain dicts, so they are unit-tested without the pipeline.

A document result (see evals.run) looks like:
    {"id": ..., "status": "ok" | "failed", "latency_s": float,
     "prompt_tokens": int, "completion_tokens": int, "cost_usd": float | None,
     "pred_pages": ["itemized_bill", ...],   # one entry per page
     "outputs": {"id": {...}, "discharge": {...}, "bill": {...}},
     "agent_calls": {"id": "ok" | "error" | None, ...},
     "agent_meta": {"id": {"attempts": ["schema_error", "valid"], ...}, ...},   # optional
     "review": {"needs_review": [...], "checks": [...], "confidence": {...}}}   # optional
"""

import statistics
from collections import Counter, defaultdict

from pydantic import ValidationError

from app.schemas import AGENT_SCHEMAS, DOC_TYPES
from evals.normalize import amount, fuzzy_equal, name, normalize

AGENTS = ("id", "discharge", "bill")
SCALAR_FIELDS = {
    "id": ("patient_name", "date_of_birth", "policy_number"),
    "discharge": ("diagnosis", "admission_date", "discharge_date", "physician_name"),
    "bill": ("total_amount",),
}
UNCLASSIFIED = "unclassified"
MULTIPLE = "multiple"


def prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    f1 = 2 * p * r / (p + r) if p and r else (0.0 if (tp + fp + fn) else None)
    return {"precision": p, "recall": r, "f1": f1, "tp": tp, "fp": fp, "fn": fn}


def pages_from_classification(classification: dict, n_pages: int) -> list[str]:
    """Invert {type: [page numbers]} into one predicted type per page."""
    seen = defaultdict(list)
    for doc_type, numbers in (classification or {}).items():
        for n in numbers or []:
            try:
                seen[int(n)].append(doc_type)
            except (TypeError, ValueError):
                continue
    out = []
    for n in range(n_pages):
        types = seen.get(n, [])
        out.append(types[0] if len(types) == 1 else (MULTIPLE if types else UNCLASSIFIED))
    return out


# ------------------------------------------------------------------ routing

def routing_metrics(labels: list[dict], results: list[dict]) -> dict:
    confusion = {t: Counter() for t in DOC_TYPES}
    correct = total = docs_all_right = 0
    for label, res in zip(labels, results):
        truth = [p["type"] for p in label["pages"]]
        pred = res.get("pred_pages") or [UNCLASSIFIED] * len(truth)
        doc_ok = True
        for t, p in zip(truth, pred):
            confusion[t][p] += 1
            total += 1
            correct += t == p
            doc_ok &= t == p
        docs_all_right += doc_ok
    per_class = {}
    for t in DOC_TYPES:
        tp = confusion[t][t]
        fn = sum(confusion[t].values()) - tp
        fp = sum(confusion[o][t] for o in DOC_TYPES if o != t)
        per_class[t] = prf(tp, fp, fn) | {"support": sum(confusion[t].values())}
    return {
        "page_accuracy": correct / total if total else None,
        "pages_correct": correct,
        "pages_total": total,
        "documents_fully_correct": docs_all_right,
        "documents_total": len(labels),
        "per_class": per_class,
        "confusion": {t: dict(confusion[t]) for t in DOC_TYPES},
    }


# ------------------------------------------------------------------ fields

def _scalar_counts(agent, expected, predicted, counts, per_field, fuzzy):
    for field in SCALAR_FIELDS[agent]:
        e = normalize(field, (expected or {}).get(field))
        p = normalize(field, (predicted or {}).get(field) if isinstance(predicted, dict) else None)
        c = per_field[field]
        if e is not None and p == e:
            c["tp"] += 1
        else:
            if e is not None:
                c["fn"] += 1
            if p is not None:
                c["fp"] += 1
        if field == "diagnosis" and e is not None:
            fuzzy["total"] += 1
            fuzzy["match"] += fuzzy_equal(e, p)
    return counts


def _item_counts(expected, predicted, c):
    exp = [(name(i.get("name")), amount(i.get("amount"))) for i in (expected or {}).get("items", [])]
    raw = (predicted or {}).get("items") if isinstance(predicted, dict) else None
    pred = []
    for i in raw if isinstance(raw, list) else []:
        if isinstance(i, dict):
            pred.append((name(i.get("name") or i.get("description")), amount(i.get("amount"))))
    unused = list(exp)
    for p in pred:
        hit = next((e for e in unused if e[0] == p[0] and isinstance(p[1], float) and isinstance(e[1], float)
                    and abs(e[1] - p[1]) < 0.01), None)
        if hit:
            unused.remove(hit)
            c["tp"] += 1
        else:
            c["fp"] += 1
    c["fn"] += len(unused)


def field_metrics(labels: list[dict], results: list[dict]) -> dict:
    out = {}
    doc_exact = []
    per_doc_errors = defaultdict(int)
    for agent in AGENTS:
        per_field = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})
        fuzzy = {"match": 0, "total": 0}
        for label, res in zip(labels, results):
            expected = label["expected"].get(agent)
            predicted = (res.get("outputs") or {}).get(agent)
            before = sum(v["fp"] + v["fn"] for v in per_field.values())
            _scalar_counts(agent, expected, predicted, None, per_field, fuzzy)
            if agent == "bill":
                _item_counts(expected, predicted, per_field["line_items"])
            per_doc_errors[label["id"]] += sum(v["fp"] + v["fn"] for v in per_field.values()) - before
        tp = sum(v["tp"] for v in per_field.values())
        fp = sum(v["fp"] for v in per_field.values())
        fn = sum(v["fn"] for v in per_field.values())
        out[agent] = prf(tp, fp, fn) | {"per_field": {k: prf(**v) for k, v in per_field.items()}}
        if agent == "discharge":
            out[agent]["diagnosis_fuzzy_match"] = fuzzy
    for label in labels:
        doc_exact.append(per_doc_errors[label["id"]] == 0)
    macro = [out[a]["f1"] for a in AGENTS if out[a]["f1"] is not None]
    return {
        "agents": out,
        "macro_f1": sum(macro) / len(macro) if macro else None,
        "documents_exact_match": sum(doc_exact),
        "documents_total": len(labels),
        "exact_match_rate": sum(doc_exact) / len(labels) if labels else None,
    }


# ------------------------------------------------------------------ schema validity

def schema_metrics(results: list[dict]) -> dict:
    """Validity of agent output on the first try and after repair retries.

    Uses the attempt log in "agent_meta" when present; older reports without it
    are judged by validating the stored output, and count as first tries.
    """
    counts = {a: Counter() for a in AGENTS}
    attempts_total = 0
    for res in results:
        meta = res.get("agent_meta")
        for agent in AGENTS:
            if meta is not None:
                attempts = (meta.get(agent) or {}).get("attempts")
                if not attempts:
                    continue  # agent did not run
                attempts_total += len(attempts)
                c = counts[agent]
                c["runs"] += 1
                c["valid_first_try"] += attempts[0] == "valid"
                c["valid_after_retries"] += "valid" in attempts
                c["call_error"] += attempts[-1] == "call_error"
                for outcome in attempts:
                    if outcome in ("schema_error", "bad_response"):
                        c[outcome] += 1
                continue
            call = (res.get("agent_calls") or {}).get(agent)
            if call is None:
                continue  # agent had no pages, so no LLM output to judge
            output = (res.get("outputs") or {}).get(agent)
            c = counts[agent]
            c["runs"] += 1
            if call == "error":
                c["call_error"] += 1
            elif not output:
                c["bad_response"] += 1
            else:
                try:
                    AGENT_SCHEMAS[agent][1].model_validate(output)
                    c["valid_first_try"] += 1
                    c["valid_after_retries"] += 1
                except ValidationError:
                    c["schema_error"] += 1
    total = sum(c["runs"] for c in counts.values())
    first = sum(c["valid_first_try"] for c in counts.values())
    final = sum(c["valid_after_retries"] for c in counts.values())
    return {
        "validity": first / total if total else None,
        "valid": first,
        "final_validity": final / total if total else None,
        "valid_after_retries": final,
        "total": total,
        "retries": (attempts_total - total) if attempts_total else 0,
        "per_agent": {a: dict(c) for a, c in counts.items()},
    }


# ------------------------------------------------------------------ review flags

RESULT_KEYS = {"id": "id", "discharge": "discharge_summary", "bill": "itemized_bill"}


def review_metrics(labels: list[dict], results: list[dict], threshold: float | None = None) -> dict | None:
    """How well needs_review separates wrong scalar fields from right ones.

    A field is judged when its agent returned output. It is wrong when its
    normalised value differs from the label (a wrong null counts). It is flagged
    when it, or its whole agent, is on needs_review. Line items are not judged here.
    """
    if not any(r.get("review") for r in results):
        return None
    c = Counter()
    reasons = Counter()
    conf_buckets = {"high": Counter(), "low": Counter()}
    for label, res in zip(labels, results):
        review = res.get("review") or {}
        flagged = {}
        for entry in review.get("needs_review", []):
            flagged[entry["field"]] = entry["reasons"]
        confidence = review.get("confidence", {})
        for agent in AGENTS:
            out = (res.get("outputs") or {}).get(agent)
            if not out:
                continue
            expected = label["expected"].get(agent) or {}
            key = RESULT_KEYS[agent]
            for field in SCALAR_FIELDS[agent]:
                path = f"{key}.{field}"
                wrong = normalize(field, expected.get(field)) != normalize(field, out.get(field))
                why = flagged.get(path) or flagged.get(key)
                c["fields"] += 1
                c["wrong"] += wrong
                c["flagged"] += bool(why)
                c["wrong_flagged"] += wrong and bool(why)
                if why:
                    for r in why:
                        reasons[r.split(":")[0]] += 1
                conf = confidence.get(path)
                if conf is not None and threshold is not None and out.get(field) is not None:
                    b = conf_buckets["high" if conf >= threshold else "low"]
                    b["fields"] += 1
                    b["wrong"] += wrong
    checks = Counter()
    for res in results:
        for chk in (res.get("review") or {}).get("checks", []):
            checks[(chk["name"], chk["status"])] += 1
    return {
        "fields_judged": c["fields"],
        "wrong_fields": c["wrong"],
        "flagged_fields": c["flagged"],
        "wrong_and_flagged": c["wrong_flagged"],
        "catch_rate": c["wrong_flagged"] / c["wrong"] if c["wrong"] else None,
        "review_rate": c["flagged"] / c["fields"] if c["fields"] else None,
        "flag_precision": c["wrong_flagged"] / c["flagged"] if c["flagged"] else None,
        "flag_reasons": dict(reasons),
        "confidence_threshold": threshold,
        "confidence_buckets": {k: dict(v) for k, v in conf_buckets.items()},
        "checks": {f"{n}:{st}": k for (n, st), k in sorted(checks.items())},
    }


# ------------------------------------------------------------------ runtime

def _pct(values, q):
    if not values:
        return None
    if len(values) == 1:
        return values[0]
    return statistics.quantiles(sorted(values), n=100, method="inclusive")[q - 1]


def runtime_metrics(results: list[dict]) -> dict:
    lat = [r["latency_s"] for r in results if r.get("status") == "ok"]
    costs = [r.get("cost_usd") for r in results if r.get("status") == "ok"]
    known_costs = [c for c in costs if c is not None]
    ok = sum(r.get("status") == "ok" for r in results)
    return {
        "job_success_rate": ok / len(results) if results else None,
        "jobs_ok": ok,
        "jobs_total": len(results),
        "latency_p50_s": _pct(lat, 50),
        "latency_p95_s": _pct(lat, 95),
        "prompt_tokens_per_doc": statistics.mean(r.get("prompt_tokens", 0) for r in results) if results else None,
        "completion_tokens_per_doc": statistics.mean(r.get("completion_tokens", 0) for r in results) if results else None,
        "cost_per_doc_usd": statistics.mean(known_costs) if known_costs and len(known_costs) == len(costs) else None,
        "cost_note": None if known_costs and len(known_costs) == len(costs)
        else "No verified price for this model in evals/pricing.json, so cost is not reported.",
    }


def stress_metrics(labels: list[dict], results: list[dict]) -> dict | None:
    """For labels with "review_expected": were the planted problems flagged, and nothing else?

    A document is "detected" when every expected field is on needs_review and
    every expected check failed; a control document only when nothing at all is
    flagged. Extra flags are fields flagged that the label does not expect.
    """
    rows = [(l, r) for l, r in zip(labels, results) if "review_expected" in l]
    if not rows:
        return None
    by_case = defaultdict(Counter)
    totals = Counter()
    extra_examples = []
    for label, res in rows:
        case = label["tags"][1] if len(label["tags"]) > 1 else "unknown"
        exp = label["review_expected"]
        review = res.get("review") or {}
        flagged = {e["field"]: e["reasons"] for e in review.get("needs_review", [])}
        failed = {c["name"] for c in review.get("checks", []) if c["status"] == "fail"}
        flags_hit = sum(f in flagged for f in exp["flags"])
        checks_hit = sum(c in failed for c in exp["checks_fail"])
        extra = sorted(set(flagged) - set(exp["flags"]))
        extra_checks = sorted(failed - set(exp["checks_fail"]))
        is_control = not exp["flags"] and not exp["checks_fail"]
        # A planted problem is detected when all its flags and failed checks appear;
        # a control is "detected" (handled right) only when nothing is flagged.
        detected = flags_hit == len(exp["flags"]) and checks_hit == len(exp["checks_fail"])
        if is_control:
            detected = not extra and not extra_checks
        c = by_case[case]
        c["docs"] += 1
        c["detected"] += detected
        c["docs_with_extra_flags"] += bool(extra or extra_checks)
        totals["expected_flags"] += len(exp["flags"])
        totals["expected_flags_hit"] += flags_hit
        totals["expected_checks"] += len(exp["checks_fail"])
        totals["expected_checks_hit"] += checks_hit
        totals["extra_flags"] += len(extra)
        totals["unexpected_check_failures"] += len(extra_checks)
        totals["docs"] += 1
        totals["detected"] += detected
        if extra or extra_checks:
            extra_examples.append({"id": label["id"], "extra_flags": {f: flagged[f] for f in extra},
                                   "unexpected_check_failures": extra_checks})
    return {
        "documents": totals["docs"],
        "detected": totals["detected"],
        "flag_recall": (totals["expected_flags_hit"] / totals["expected_flags"]) if totals["expected_flags"] else None,
        "check_recall": (totals["expected_checks_hit"] / totals["expected_checks"]) if totals["expected_checks"] else None,
        "extra_flags": totals["extra_flags"],
        "unexpected_check_failures": totals["unexpected_check_failures"],
        "per_case": {k: dict(v) for k, v in by_case.items()},
        "extra_examples": extra_examples,
    }


def score(labels: list[dict], results: list[dict], review_threshold: float | None = None) -> dict:
    return {
        "routing": routing_metrics(labels, results),
        "fields": field_metrics(labels, results),
        "schema": schema_metrics(results),
        "review": review_metrics(labels, results, review_threshold),
        "stress": stress_metrics(labels, results),
        "runtime": runtime_metrics(results),
    }
