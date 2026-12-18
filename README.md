# Claim Processing Pipeline

A FastAPI + LangGraph service that reads a health-insurance claim PDF (text pages and scans),
sorts every page into one of nine document types, extracts patient identity, discharge details and
bill line items into validated JSON, and flags fields a person should check.

What makes it more than a demo is the evaluation around it: a seeded synthetic test set with
labels derived from what is printed on each page, a scorer, a regression gate, a stress set with
planted errors, and a two-model comparison. Every number below comes from a run whose files are
committed under `evals/results/`.

> **Status of the numbers.** All data is synthetic and fictional (invented names, `TST-` policy
> numbers, `TEST` bank codes). The ground-truth labels are still awaiting my manual review
> (`evals/LABEL_REVIEW.md`), so every result here is provisional until that is done.

## Results

Golden set: 67 synthetic claim documents, 109 pages, gpt-4o-mini. "Before" is the original
pipeline with only call logging added (commit `66d2641`); "now" is the current code (`c656712`).

| Metric | Before | Now |
| --- | --- | --- |
| Pages routed to the right document type | 98/109 | 108/109 and 109/109 (two runs) |
| Identity fields, F1 | 0.870 | 0.992 |
| Discharge-summary fields, F1 | 0.829 | 0.965 |
| Bill fields, F1 | 0.757 | 1.000 |
| Documents with every field correct | 55/67 | 66/67 |
| Agent replies valid against the schema on the first try | 48/48 | 47/47 and 48/48 |

Sources: `evals/results/20261216T143658Z_golden_gpt-4o-mini` (before) and
`20261216T181620Z_…`, `20261216T181909Z_…` (now). The one document still wrong (g033) is a blurry
scan that OCR cannot read; the pipeline now returns nulls for it instead of invented values, and
all 4 of its wrong fields are on the review list.

A 15-document holdout set scored 15/15 fully correct, but I ran it several times while working,
so it is no longer an independent check. A fresh holdout from a new seed is on the to-do list.

### Two models, same pipeline

From `evals/MODEL_COMPARISON.md` (golden ×2, holdout ×1, stress ×2 per model, same commit):

| Golden set | gpt-4o-mini | gpt-4o |
| --- | --- | --- |
| Field F1 (identity / discharge / bill) | 0.992 / 0.965 / 1.000 | 0.992 / 0.965 / 1.000 |
| Documents fully correct | 66/67 | 66/67 |
| Pages routed correctly | 108/109, 109/109 | 109/109, 109/109 |
| Cost per document (USD) | $0.00025 | $0.00424 |
| Latency per document, p50 / p95 | 1.4–1.6 s / 7.8–8.0 s | 1.3–1.4 s / 4.0–4.1 s |

On this data the larger model buys no accuracy for about 17× the cost, so gpt-4o-mini is the
default. Prices are from OpenAI's pricing page, checked 2026-12-17 (`evals/pricing.json`). The
latency gap is from runs done one after another, so provider load is not controlled for.

### Stress set: are bad documents flagged?

27 documents. 21 have a planted problem:

- a printed total that does not match the lines;
- a line where amount ≠ qty × rate;
- discharge before admission;
- birth after admission;
- a missing total;
- a missing diagnosis.

The other 6 are consistent controls.

Both models, both runs: **27/27 handled as expected**, meaning every planted problem raised its
flag and failed check, and no control was flagged. Extraction stayed faithful (F1 1.0): the
model copied wrong totals as printed instead of quietly "fixing" them, which is what lets the
checks catch them. These checks were written alongside the faults they detect, so this shows the
review layer works end to end. It does not show it catches kinds of error I did not plant.

## How it works

```text
PDF ──► page text (PyMuPDF; Tesseract for pages with no text layer)
          │
          ▼
     segregator ── one LLM call per 8 pages, returns a type for each page by position
          │
          ├──► identity agent ─────┐
          ├──► discharge agent ────┼──► aggregator ──► JSON result
          └──► bill agent ─────────┘     (cross-checks, review list)
```

LangGraph runs only the agents that have pages to read, in parallel. Each agent:

- sees only its own pages, within a shared token budget;
- must return JSON that passes a strict Pydantic model. On failure it retries up to 2 times,
  with the validation error fed back to the model;
- records per-field confidence from token log-probabilities.

The aggregator then runs checks that do not use the LLM:

- bill lines sum to the printed total, within ₹1;
- each line's qty × rate matches its amount;
- the discharge date is not before the admission date;
- the date of birth is before admission.

A field goes on `needs_review` for any of these reasons:

- a check failed;
- the value cannot be found in the page text;
- it is required but missing;
- its agent failed;
- its confidence is below 0.9.

### Decisions the evals drove

- **Batch the classifier and OCR the scan's own image.** Scanned pages were being rasterised
  at 72 dpi. Those two commits were measured together: they moved routing from 98 to 104/109 and
  identity F1 from 0.870 to 0.970 (runs `…145359Z…` and `…145756Z…`).
- **Positional classification output.** After I added category definitions, the model began
  numbering pages from 1 and routing fell to 101–102/109. Returning a list of types in page order,
  with no page numbers, fixed it: 108/109.
- **Plain JSON numbers and a token cap.** "Copy values as printed" made one bill reply loop on
  whitespace for 16,384 tokens (246 s) and another return `"Rs. 10,050.00"`. Asking for plain
  numbers and capping replies at 2,048 tokens fixed both. Bill F1 went to 1.000.
- **Confidence is recorded but not trusted yet.** In a golden run, all 531 field confidences
  were 0.994 or higher, wrong values included, so the threshold never fired. The checks and source
  grounding do the flagging.
- **Changing models was not the fix.** An extraction mistake on holdout document h011 happened
  with gpt-4o too. The prompt was at fault, and the fix went into the prompt.

## API

`POST /api/process` (multipart: `claim_id`, `file`), with `X-API-Key: <key>` or
`Authorization: Bearer <key>`. A trimmed real response, from stress document s001 (printed
total deliberately wrong):

```json
{
  "claim_id": "s001",
  "classification": {"itemized_bill": [0], "discharge_summary": [], "...": []},
  "extracted": {
    "id": null,
    "discharge_summary": null,
    "itemized_bill": {
      "items": [{"name": "Dietician consultation", "qty": 3.0, "rate": 350.0, "amount": 1050.0}, "..."],
      "total_amount": 20700.0
    }
  },
  "review": {
    "needs_review": [{"field": "itemized_bill.total_amount", "reasons": ["check_failed:bill_items_sum_to_total"]}],
    "checks": [{"name": "bill_items_sum_to_total", "status": "fail", "detail": "items sum to 35550.00, total is 20700.00"}, "..."],
    "confidence": {"itemized_bill.total_amount": 1.0, "...": 1.0}
  },
  "errors": []
}
```

| Status | When |
| --- | --- |
| 401 | Missing or wrong API key (checked before the upload is read) |
| 400 | Empty file, or a PDF that cannot be opened |
| 413 | Over `MAX_UPLOAD_MB` (20) or `MAX_PAGES` (100) |
| 415 | Not a PDF (checked from the bytes, not the file name) |
| 422 | `claim_id` not 1–64 plain characters |
| 502 | The LLM provider failed |
| 503 | No API keys configured: the endpoint stays closed rather than open |

If an OCR page or one agent fails, the request still succeeds: the failure is listed in `errors`
and the affected fields go on `needs_review`. `GET /health` is for liveness. `GET /ready` checks
that Tesseract, an LLM key and API keys are present.

Every response carries `X-Request-ID`. Logs are JSON lines, and every line during a request has
the same `request_id`, including lines from the parallel agent threads. Page text and extracted
values are never logged. LangSmith tracing is optional, and it hides claim content by default.

## Run it

```bash
cp .env.example .env               # set LLM_API_KEY and API_KEYS
docker compose up --build          # API on localhost:8000, Tesseract included
curl -H "X-API-Key: <your key>" -F claim_id=CLM-1 \
     -F "file=@evals/golden/g011/document.pdf;type=application/pdf" localhost:8000/api/process
```

Without Docker: Python 3.12, Tesseract on PATH (or `TESSERACT_CMD`), then
`pip install -r requirements.txt` and `uvicorn app.main:app`.
Deploying to Render or Railway is covered in [docs/DEPLOY.md](docs/DEPLOY.md). I have run the
container locally but have not deployed it to either platform.

## Tests and evals

```bash
pip install -r requirements-dev.txt
pytest                                       # 203 tests, LLM mocked, no API key needed
python -m evals.run --split golden --gate    # real model; fails on a >2-point drop vs baseline
python -m evals.run --split stress           # planted problems: flagged or not?
python -m evals.compare evals/results/<run> ...   # side-by-side models, cost from token counts
python -m evals.generate                     # regenerate the seeded synthetic sets
```

CI runs the test suite, then builds the Docker image and waits for `/health`. The eval gate
needs an API key, so it runs locally, not in CI.

## Limitations

- **Synthetic data only.** The documents are generated, so real scans, handwriting and hospital
  layouts will be harder than this. The labels are still awaiting my review.
- **Confidence is uninformative so far,** as described above.
- **Retries and low-confidence flags are tested only with a mocked model.** No real run has
  needed them yet.
- **Requests are synchronous.** A long PDF holds the HTTP request open, and there is no job queue.
- **No rate limit per API key.**
- **No measurement of reviewer time saved.** Nothing in this repo measures it, so I make no claim
  about it.

## Layout

```text
app/        FastAPI app, routes, Pydantic schemas
graph/      LangGraph workflow: segregator, agents, aggregator
services/   PDF/OCR loading, LLM client, review checks, auth, logging, tracing
evals/      data generator, golden/holdout/stress sets, scorer, runner, model comparison, results
tests/      pytest suite (mocked LLM)
docs/       deployment guide
```

The original version is shown in an earlier demo video:
https://www.loom.com/share/31eb711cc7464bcc8ce8ddb64d62d85b

**Rohan**: backend developer, AI systems
