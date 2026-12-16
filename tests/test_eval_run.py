import json

from evals import run as eval_run
from graph.workflow import build_graph
from conftest import positional_reply
from services import pdf_loader


def _oracle(fake_llm, label):
    """Make the fake LLM answer exactly what the label says."""
    fake_llm.responses.update({
        "segregator": positional_reply([p["type"] for p in label["pages"]]),
        "id": label["expected"]["id"] or {},
        "discharge": label["expected"]["discharge"] or {},
        "bill": label["expected"]["bill"] or {},
    })


def test_oracle_run_scores_perfectly(fake_llm, monkeypatch):
    monkeypatch.setattr(pdf_loader, "extract_text_from_image", lambda b: "scanned page")
    docs = [d for d in eval_run.load_split("smoke") if len(d[0]["pages"]) <= 10][:5]
    graph = build_graph()
    results = []
    for label, pdf in docs:
        _oracle(fake_llm, label)
        results.append(eval_run.run_document(label, pdf, graph, {"input_per_1m_usd": 1.0, "output_per_1m_usd": 2.0}))
    metrics = eval_run.score([d[0] for d in docs], results)
    assert metrics["routing"]["page_accuracy"] == 1.0
    assert metrics["fields"]["documents_exact_match"] == len(docs)
    assert metrics["schema"]["validity"] == 1.0
    assert metrics["runtime"]["jobs_ok"] == len(docs)
    assert metrics["runtime"]["cost_per_doc_usd"] > 0
    json.dumps(metrics)  # report must be serialisable


def test_failed_document_is_recorded_not_raised(fake_llm, monkeypatch):
    fake_llm.responses["segregator"] = RuntimeError("provider down")
    monkeypatch.setattr(pdf_loader, "extract_text_from_image", lambda b: "")
    label, pdf = eval_run.load_split("golden")[0]
    res = eval_run.run_document(label, pdf, build_graph(), None)
    assert res["status"] == "failed" and "provider down" in res["error"]
    assert res["cost_usd"] is None


def test_gate_compare():
    th = {"max_drop_points": 2, "enforce_targets": True, "schema_validity_min": 0.98}
    base = {"routing_page_accuracy": 0.90, "id_f1": 0.80, "discharge_f1": 0.70, "bill_f1": None}
    ok = {"routing_page_accuracy": 0.885, "id_f1": 0.81, "discharge_f1": 0.70, "bill_f1": 0.5, "schema_validity": 0.99}
    bad = ok | {"id_f1": 0.77, "schema_validity": 0.90}
    assert eval_run.compare(ok, base, th) == []
    failures = eval_run.compare(bad, base, th)
    assert len(failures) == 2 and "id_f1" in failures[0]


def test_summary_markdown_renders(fake_llm, monkeypatch):
    monkeypatch.setattr(pdf_loader, "extract_text_from_image", lambda b: "")
    label, pdf = eval_run.load_split("golden")[0]
    _oracle(fake_llm, label)
    res = eval_run.run_document(label, pdf, build_graph(), None)
    metrics = eval_run.score([label], [res])
    md = eval_run.summary_markdown({"meta": {"split": "golden", "model": "fake", "started_at": "t", "git_commit": "x",
                                             "documents": 1, "label_version": 1}, "metrics": metrics})
    assert "Routing accuracy" in md and "Confusion matrix" in md


def test_main_writes_report_and_baseline(fake_llm, monkeypatch, tmp_path):
    monkeypatch.setattr(pdf_loader, "extract_text_from_image", lambda b: "")
    fake_llm.responses["segregator"] = {"other": [0]}
    baseline = tmp_path / "baseline.json"
    # A --limit run may not become the baseline.
    import pytest
    with pytest.raises(SystemExit):
        eval_run.main(["--split", "smoke", "--limit", "2", "--out", str(tmp_path), "--baseline", str(baseline),
                       "--write-baseline"])
    assert eval_run.main(["--split", "holdout", "--out", str(tmp_path), "--baseline", str(baseline),
                          "--write-baseline"]) == 0
    assert json.loads(baseline.read_text())["meta"]["split"] == "holdout"
    # Same result again passes the gate against that baseline.
    assert eval_run.main(["--split", "holdout", "--out", str(tmp_path), "--baseline", str(baseline), "--gate"]) == 0
    reports = sorted(tmp_path.glob("*/eval_report.json"))
    assert reports and (reports[-1].parent / "summary.md").exists()


def test_gate_refuses_baseline_from_other_label_version(fake_llm, monkeypatch, tmp_path):
    monkeypatch.setattr(pdf_loader, "extract_text_from_image", lambda b: "")
    baseline = tmp_path / "baseline.json"
    assert eval_run.main(["--split", "holdout", "--out", str(tmp_path), "--baseline", str(baseline), "--write-baseline"]) == 0
    data = json.loads(baseline.read_text())
    data["meta"]["label_version"] = -1
    baseline.write_text(json.dumps(data))
    assert eval_run.main(["--split", "holdout", "--out", str(tmp_path), "--baseline", str(baseline), "--gate"]) == 1


def test_compare_groups_models_and_prices_from_tokens(fake_llm, monkeypatch, tmp_path):
    from evals import compare

    monkeypatch.setattr(pdf_loader, "extract_text_from_image", lambda b: "")
    docs = eval_run.load_split("holdout")[:2]
    results = []
    for label, pdf in docs:
        _oracle(fake_llm, label)
        results.append(eval_run.run_document(label, pdf, build_graph(), None))
    metrics = eval_run.score([d[0] for d in docs], results, 0.9)
    dirs = []
    for i, model in enumerate(["model-a", "model-b", "model-b"]):
        d = tmp_path / f"run{i}"
        d.mkdir()
        meta = {"split": "holdout", "model": model, "git_commit": "abc", "label_version": 2, "limit": None}
        (d / "eval_report.json").write_text(json.dumps({"meta": meta, "metrics": metrics, "documents": results}))
        dirs.append(d)
    monkeypatch.setattr(compare, "_prices", lambda: {"model-a": {"input_per_1m_usd": 1.0, "output_per_1m_usd": 2.0}})
    text = compare.build(dirs)
    assert "| Metric | model-a | model-b |" in text
    expected = sum(r["prompt_tokens"] / 1e6 + r["completion_tokens"] * 2 / 1e6 for r in results) / len(results)
    assert f"${expected:.5f}" in text
    assert "model-b: 2 run(s)" in text and "Cost is n/a for model-b" in text
