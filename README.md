# ContextRoute

> **Production deployment paused.** Vercel still builds previews. Before re-enabling deployment, configure both shared Redis settings and verify search and MCP discovery with the deployed quota service. Once the checks pass, remove the `git.deploymentEnabled` rule for `main` in `demo/vercel.json` in a reviewed release PR. The merge will resume automatic production builds. Manual deployments require the same checks.

> **Evaluation-driven multi-source RAG system** for technical support.

[Open the live retrieval playground](https://contextroute.vercel.app/) · [Search report and Databricks replay](https://contextroute.vercel.app/retrieval) · [Browse the corpus](https://contextroute.vercel.app/#corpus) · [Explore the evaluation](https://contextroute.vercel.app/#evaluation)

ContextRoute searches 257 passages from nine fictional support files. It compares BM25 keyword search with weighted hybrid retrieval and reciprocal rank fusion (RRF). The two hybrid methods combine MiniLM and BM25 with intent-based source boosts. The public app serves new questions with bundled models. Every search identifies the corpus version so a reader or agent can reopen the exact quoted passage.

### Evidence and answers

The website returns up to five ranked passages. A separate MS MARCO cross-encoder reads each question alongside the source title and candidate passage. It quotes a passage when the strongest raw relevance logit reaches 0.10. Below that threshold, visitors can still inspect the search results. The margin was calibrated on the synthetic challenge after ONNX Runtime's CPU graph optimizations produced logits on opposite sides of zero for the same keyword-search candidate. The questions used to choose this threshold are part of the reported benchmark. The [numerical comparison](demo/public/retrieval-numerics.json) records the four graph configurations and their decisions. The margin does not cover every processor. With VNNI instructions, one keyword-search question scores 0.36 instead of -0.007 and shows its quote. The checks accept either recorded result for that question and one other. The native project also supports optional completion-model generation and cross-encoder reranking.

| Frozen evaluation | Weighted | RRF | BM25 |
| --- | ---: | ---: | ---: |
| Expected source in top five, original 16 | 16/16 | 16/16 | 16/16 |
| Expected evidence in top five, 18 answerable challenge questions | 17/18 | 17/18 | 16/18 |
| Evidence MRR, answerable challenge questions | 0.9074 | 0.8426 | 0.8102 |
| Quotes containing the labeled evidence | 14/18 | 14/18 | 13/18 |
| Answers withheld on eight unsupported questions | 8/8 | 8/8 | 8/8 |

Weighted fusion remains the default because it ranked the expected evidence earlier on the challenge questions. Its answer selector withheld four answerable cases as well. Without that selector, weighted retrieval displayed an answer on all 18 positives, including 16 that contained the labeled evidence, and on five of eight unsupported questions. See the [per-question outcomes and warm p95 latency](demo/public/retrieval-benchmark.json), the [challenge labels](evaluation/passage_challenge.v1.json) and the [two-turn MLflow trace](demo/public/retrieval-trace.json).

### Running and integrating

Run `docker compose up --build --wait` from the repository root, then open [the local playground](http://127.0.0.1:8000). From another terminal, run `python demo/tools/check_release.py http://127.0.0.1:8000` to exercise all three rankings, citation lookup and the managed replay. Stop it with `docker compose down`. The image bundles its models and corpus. Running it needs no platform account, API key, card or trial.

- **Website and delivery.** Vercel builds previews from `demo/`. Pull requests run the native tests, retrieval benchmark and Docker HTTP/MCP checks in GitHub Actions. [Release checks](https://github.com/nirajmohabey/contextroute/actions/workflows/retrieval.yml)
- **Hosted API.** Send `{"query":"Rate limits on the API","strategy":"rrf"}` to `POST /api/query`. The optional strategy defaults to `weighted`. A nullable `answer` contains the exact excerpt and citation ID.
- **Citation lookup.** Request `GET /api/query?chunk_id=ID&corpus_version=VERSION` using values returned by a search. A missing passage or stale version returns 404.
- **Databricks.** AI Search and exact cosine search in SQL each answered all 42 searches over the same 257 vectors in Free Edition. Both returned the same five passage IDs in the same order on every question. The verifier checked all 210 AI Search passages against the app and independently reproduced SQL scores. The report replays both rankings and opens their source passages. [AI Search results](demo/public/databricks-retrieval.json) · [SQL results](demo/public/databricks-sql-retrieval.json) · [Free Edition reproduction steps](databricks/README.md)
- **MCP.** Connect a Streamable HTTP client to `https://contextroute.vercel.app/api/mcp`. Call `search_support` and pass a returned `chunk_id` to `get_passage`. Both operations are read-only.
- **Native engine.** Run `python app.py --strategy rrf` or send the same strategy field to the native `POST /query` endpoint.
- **Verification.** Install `demo/requirements.txt` in a Python 3.12 environment. From the repository root run `python demo/tools/test_search.py`, `python demo/tools/test_agent_access.py` and `python -m evaluation.benchmark_demo`. Pass the live MCP URL to the agent-access test to check a deployment.

## What this system demonstrates

- **Multi-source retrieval under one index** — documentation, forums, and blogs indexed together while respecting different source authority.
- **Retrieval engineering** — hybrid dense + BM25 fusion, rule-based intent routing with additive source boosts, optional cross-encoder reranking (α + per-pool score normalization).
- **Evaluation-driven defaults** — gold set and scripts (`evaluate`, `--rerank-sweep`) compare configurations (rerank on/off, α), not absolute production metrics.
- **Traceability** — `pipeline_trace.jsonl` records query, intent, per-document scores, answer, and latency.
- **Generation policy** — SOP-style prompts favor official docs; with `OPENAI_API_KEY`, OpenAI chat completion; otherwise **retrieval-only** formatted answers from retrieved passages.

The indexed material is a **synthetic technical-support corpus** (healthcare-style, ContextRoute–branded fictional product). Run the engine end-to-end via `app.py` or `api.py`.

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

The November 29, 2026 CPU run used PyTorch 2.1.2, sentence-transformers 3.4.1, and FAISS 1.13.2. All 16 queries matched their expected intent. An expected source appeared in the top five for every query at all four settings. A December 30, 2026 CPU run with PyTorch 2.16.0, sentence-transformers 6.3.0, and FAISS 1.16.1 gave the same MRR and Hit@5 in every row above.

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
## Search capacity

The HTTP and MCP endpoints share a limit of 30 POST requests per client and
120 total per minute, with two concurrent requests per process. The count includes
MCP setup and tool requests. Clients should honor the Retry-After header.

For Vercel or multiple workers, configure the same `UPSTASH_REDIS_REST_URL` and
`UPSTASH_REDIS_REST_TOKEN` on every instance. Vercel returns 503 for POSTs if
the shared counter is unavailable. The local single-process demo needs no service.
Counters expire after 60 seconds. The shared store receives a digest of the client
address and counts. Queries and passages stay out of the counter keys.
