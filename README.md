# ContextRoute

> **Evaluation-driven multi-source RAG system** for technical support.

[Open the live retrieval playground](https://contextroute.vercel.app/) · [Browse the corpus](https://contextroute.vercel.app/#corpus) · [Explore the evaluation](https://contextroute.vercel.app/#evaluation)

The public demo accepts free-text questions and shows the five highest-ranked passages when it finds a relevant match. Each passage links to its source and shows its dense, BM25 and intent-boost scores. The Vercel function uses a bundled quantized MiniLM query encoder and 257 precomputed corpus embeddings. It runs without an external model API or visitor credentials. The optional completion model and cross-encoder reranking are available in the full Python project.

To run the website locally, use `vercel dev` from `demo/` with Python 3.12. The Vercel project uses `demo/` as its root directory. To run the hosted engine's checks independently, install `demo/requirements.txt` in a Python 3.12 environment and run `python demo/tools/test_search.py` from the repository root.

## What this system demonstrates

- **Multi-source retrieval under one index** — documentation, forums, and blogs indexed together while respecting different source authority.
- **Retrieval engineering** — hybrid dense + BM25 fusion, rule-based intent routing with additive source boosts, optional cross-encoder reranking (α + per-pool score normalization).
- **Evaluation-driven defaults** — gold set and scripts (`evaluate`, `--rerank-sweep`) compare configurations (rerank on/off, α), not absolute production metrics.
- **Traceability** — `pipeline_trace.jsonl` records query, intent, per-document scores, answer, and latency.
- **Generation policy** — SOP-style prompts favor official docs; with `OPENAI_API_KEY`, OpenAI chat completion; otherwise **retrieval-only** formatted answers from retrieved passages.

The indexed material is a **synthetic technical-support corpus** (healthcare-style, ContextRoute–branded fictional product). Run the engine end-to-end via `app.py` or `api.py`.

## Problem

Support-style questions arrive from **sources with different trust levels**. This stack **routes by intent**, **boosts** retrieval scores by source type, **fuses dense and lexical** signals, **optionally reranks** with a cross-encoder, and **generates** with a single hierarchy-aware prompt.

## Key engineering decisions

| Decision | Chosen approach | Alternative | Reasoning |
|----------|-----------------|-------------|-----------|
| **Hybrid retrieval** | Weighted fusion of cosine (MiniLM) + in-process Okapi BM25 (`HYBRID_RETRIEVAL`: dense 0.65, BM25 0.35) | Dense-only; separate lexical index service | Exact tokens (HIPAA, Epic, API paths) help without new infrastructure; fits small corpora. |
| **Reranking** | Off by default (`use_reranking_default: False`); when on, MS MARCO–trained CE + min–max norm + `final = α·CE_norm + (1-α)·retrieval_norm`, default `rerank_alpha: 0.3` | Always-on CE; no normalization | Sweep showed higher α **hurts MRR** on this data; default trades latency for no regression at α=0.3. |
| **Intent routing** | Keyword buckets → `INTENT_SOURCE_BOOST` (additive on hybrid score) | LLM router; learned classifier | Deterministic, no extra API cost; coarse buckets are a documented limitation. |
| **Vector store** | FAISS `IndexFlatIP` on L2-normalized embeddings (cosine via inner product) | IVF/HNSW; hosted vector DB | ~257 chunks: exact search is sufficient and simple to reason about. |
| **Evaluation** | 16-query gold set: intent match, Hit@5, MRR vs **expected source filenames** | Human graded answers; large IR benchmarks | Gold is **for relative comparison** of retrieval settings on this corpus, not absolute performance claims. |

Config source of truth: `config.py` (`RETRIEVAL_CONFIG`, `HYBRID_RETRIEVAL`, `INTENT_SOURCE_BOOST`).

## Architecture

```
data/{documentation,forums,blogs}
        │
        ▼
  DataLoader → Document → source-specific chunkers
        │
        ▼
  MiniLM embeddings → FAISS (IndexFlatIP)
        │
        ▼
  BM25 + intent source boosts → hybrid retrieval score
        │
        ▼
  Optional: cross-encoder rerank (α-blend after per-pool min–max norm)
        │
        ▼
  OpenAI (optional) or retrieval-only formatted answer from retrieved text
        │
        ▼
  logs/pipeline_trace.jsonl
```

| Layer | Location |
|--------|----------|
| CLI | `app.py` |
| HTTP | `api.py` — `POST /query`, `GET /health` |
| Orchestration | `src/pipeline.py` |
| Hybrid + FAISS | `src/retrieval/vector_store.py`, `bm25.py` |
| Intent, retrieval, rerank | `config.py`, `src/retrieval/retrieval_system.py`, `src/retrieval/reranker.py` |
| Generation | `src/models/llm_client.py`, SOP prompts in `config.py` |
| Trace | `src/utils/logger.py` |

## Pipeline

1. Chunk per source type (`CHUNK_CONFIGS`).
2. Embed with `sentence-transformers/all-MiniLM-L6-v2`.
3. Retrieve `initial_pool_multiplier × top_k` candidates; score = hybrid (if enabled) + additive intent boosts.
4. Optionally rerank top pool with `cross-encoder/ms-marco-MiniLM-L-6-v2` (normalized scores + α).
5. Generate with citations. If no API key is configured or the provider returns no usable completion, show retrieved passages and report `model_used` as `retrieval-only` in the response and trace.

## Reranking (behavior vs evaluation)

- **Default in code:** `use_reranking_default: False` → `ContextRouteRAG` / API use hybrid retrieval only unless you set it `True` in `config.py`.
- **Sweep artifact:** `python -m evaluation.evaluate --rerank-sweep` → `evaluation/results/rerank_sweep.json`.

| Mode | α | MRR | Hit@5 |
|------|---|-----|-------|
| No rerank | — | 0.9375 | 1.0 |
| Rerank | 0.3 | 0.9375 | 1.0 |
| Rerank | 0.5 | 0.875 | 1.0 |
| Rerank | 0.7 | 0.8438 | 1.0 |

**Interpretation:** Hit@5 is uninformative when it saturates (16 queries, ~257 chunks). **MRR** differentiates modes. High α over-trusts an out-of-domain CE and reorders good hybrid results.

## Evaluation methodology

- **Corpus:** 9 source files → **257 chunks** after chunking (see `app.py` / indexer logs).
- **Gold:** `evaluation/gold_set.json` — **16** queries; labels are **expected intent** and **acceptable source filenames** (first matching chunk defines MRR rank).
- **Commands:** `python -m evaluation.evaluate` → `evaluation/results/summary.json`; add `--rerank-sweep` for the table above.

**How to read the numbers:** Metrics are **for relative comparison** of retrieval configurations on this fixed synthetic set (e.g. rerank vs no rerank, α). They are **not** estimates of production accuracy, user satisfaction, or generalization. Re-run after changing models or data; HF/torch versions can shift scores slightly.

The November 29, 2026 CPU run used PyTorch 2.1.2, sentence-transformers 3.4.1, and FAISS 1.13.2. All 16 queries matched their expected intent. An expected source appeared in the top five for every query at all four settings.

## Failure analysis

| Query | Issue | Root cause | Fix direction |
|-------|-------|------------|---------------|
| What are the HIPAA compliance features? | Blog `security_best_practices.md` often outranks doc `hipaa_compliance.md`; high α can float `user_guide.md` above HIPAA chunks. | Token overlap on “compliance”; CE favors conversational passages vs formal doc headers. | Stronger documentation prior for COMPLIANCE; lower α; domain-tuned CE; or demote `blogs` for that intent. |
| How do I troubleshoot voice recognition issues? | At α=0.7, `epic_integration_issues.json` can hit rank 1. | Query ambiguity (“issues”); CE links to integration-themed forum text. | Query rewriting; forum cap for non-integration intents; keep α ≤ 0.3. |
| My headset fails during dictation | At α=0.7, `coding_suggestions_workflow.json` can outrank voice forum chunks. | Shared generic “workflow” / error vocabulary across JSON types. | Metadata routing (exclude coding corpus for hardware queries); hybrid weight tuning. |
| What is the REST API for transcription? | At α=0.7, narrative `user_guide.md` can outrank `api_reference.md`. | MS MARCO-style CE prefers prose over sparse endpoint listings. | API-specific intent + doc boost; skip rerank for “API” queries. |
| What languages does voice recognition support? | Gold intent is TROUBLESHOOTING (keyword “voice”); doc-first behavior may be preferable for this FAQ shape. | Single-keyword intent rules. | Finer patterns (“support” + “language” → GENERAL) or small classifier. |

## Tradeoffs and limitations

- Synthetic **corpus** (ContextRoute-branded sample product text) and a **hand-built** gold set — useful for **regression-style** checks, not external benchmarks.
- Rule-based intent — wrong bucket shifts boosts predictably (see failure table).
- Contradiction signal — keyword overlap heuristic, not entailment models.
- **API** — no authentication (local / trusted use only).

### At scale and production

- **Breaking point:** `IndexFlatIP` and full-corpus BM25 scoring are **O(n)** per query over the index; latency and memory grow linearly with chunk count (roughly >10⁵–10⁶ vectors you’d redesign).
- **Production retrieval:** ANN (IVF/HNSW or managed vector search), **persistent** lexical index (e.g. OpenSearch), optional **caching** of frequent queries.
- **Operations:** authn/z on `POST /query`, rate limits, model lifecycle, PII handling, and eval sets **separate from** this toy gold file.
- **Quality:** reranking and hybrid weights should be **re-tuned** on real query logs and human judgments, not extrapolated from 16 queries.

## How to run

**Prerequisites:** Python 3.10+; virtualenv recommended.

```bash
cd <repository-root>
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python setup_data.py
python app.py
```

**LLM:** set `OPENAI_API_KEY` for chat completion; otherwise the engine returns **retrieval-only** text assembled from retrieved chunks.

**Rerank in CLI/API:** set `use_reranking_default: True` in `config.RETRIEVAL_CONFIG`.

**Evaluation:**

```bash
python -m evaluation.evaluate
python -m evaluation.evaluate --rerank-sweep
```

**API:** `uvicorn api:app --host 127.0.0.1 --port 8000` (OpenAPI title: **ContextRoute API**).

- **`POST /query`** — JSON `{"query": "<string>"}` (1–8000 chars). Returns `response`, `query_intent`, `sources_used`, `processing_time`, `model_used`, `total_documents`, `retrieved_documents` (score fields + `content_preview`), `contradictions_count`, and `error` (may be null). On hard failure with no user-facing `response`, responds **500** with `detail`.
- **`GET /health`** — `{"status": "ok"}` when the RAG finished startup; `"not_ready"` otherwise.

**Observability:** append-only `logs/pipeline_trace.jsonl`. Stdout: loguru for startup, warnings, and errors.

## Repository layout

```
./
├── app.py
├── api.py
├── config.py
├── setup_data.py
├── requirements.txt
├── data/
├── evaluation/
│   ├── gold_set.json
│   ├── evaluate.py
│   └── results/          # local; gitignored
├── logs/
└── src/
```

## Origin

**ContextRoute** is an **evaluation-driven multi-source retrieval system** with a reproducible gold set and documented tradeoffs; the bundled corpus is fictional technical-support content.
