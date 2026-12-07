"""Run real AI Search on a confirmed Free Edition workspace and export a public receipt."""
import argparse
import hashlib
import json
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "demo"), str(ROOT)]
from backend.corpus import ASSETS, corpus_rows, corpus_version
from backend.search import encode_query, validate_query
from evaluation.benchmark_demo import load_cases, normalized

ENDPOINTS = "/api/2.0/vector-search/endpoints"
INDEXES = "/api/2.0/vector-search/indexes"
STATEMENTS = "/api/2.0/sql/statements"
SCHEMA = "workspace.contextroute_search"


class Workspace:
    def __init__(self, cli, profile):
        self.cli = cli
        self.profile = profile

    def call(self, *args, body=None):
        cmd = [self.cli, *args, "--profile", self.profile, "--output", "json"]
        if body is not None:
            cmd += ["--json", "@-"]
        result = subprocess.run(cmd, input=json.dumps(body, ensure_ascii=True) if body is not None else None,
                                capture_output=True, text=True, encoding="utf-8", timeout=120)
        if result.returncode:
            raise RuntimeError(f"{args[0]} {args[1]}: {result.stderr.strip()[:900]}")
        return json.loads(result.stdout) if result.stdout.strip() else {}

    def api(self, method, path, body=None):
        return self.call("api", method, path, body=body)

    def sql(self, warehouse, statement, parameters=()):
        result = self.api("post", STATEMENTS, {"warehouse_id": warehouse, "statement": statement,
                          "parameters": list(parameters), "wait_timeout": "10s", "on_wait_timeout": "CONTINUE"})
        deadline = time.monotonic() + 300
        while result["status"]["state"] in {"PENDING", "RUNNING"}:
            if time.monotonic() >= deadline:
                self.api("post", f"{STATEMENTS}/{result['statement_id']}/cancel")
                raise TimeoutError("SQL statement timed out")
            time.sleep(3)
            result = self.api("get", f"{STATEMENTS}/{result['statement_id']}")
        if result["status"]["state"] != "SUCCEEDED":
            raise RuntimeError(str(result["status"].get("error", {}))[:800])
        return result


def load_table(ws, warehouse, table, rows, vectors):
    # SQL binds all corpus text as a parameter. Only names derived from our UUID enter SQL.
    payload = [{"chunk_id": r["chunk_id"], "source_file": r["file"], "source_type": r["type"],
                "passage_text": r["text"], "embedding": vector.tolist()} for r, vector in zip(rows, vectors, strict=True)]
    insert = f"""INSERT INTO {table} SELECT passage.* FROM (
        SELECT explode(from_json(:rows,
        'array<struct<chunk_id:string,source_file:string,source_type:string,passage_text:string,embedding:array<float>>>')) passage
      )"""
    for start in range(0, len(payload), 40):
        ws.sql(warehouse, insert, [{"name": "rows", "type": "STRING",
               "value": json.dumps(payload[start:start + 40], separators=(",", ":"))}])
    result = ws.sql(warehouse, f"SELECT count(*), count(DISTINCT chunk_id), min(size(embedding)), max(size(embedding)) FROM {table}")
    expected = [len(rows), len(rows), vectors.shape[1], vectors.shape[1]]
    if list(map(int, result["result"]["data_array"][0])) != expected:
        raise RuntimeError("Delta table did not preserve all unique passages and embedding dimensions")


def await_index(ws, index, n):
    deadline = time.monotonic() + 2100
    last = ""
    while time.monotonic() < deadline:
        status = ws.api("get", f"{INDEXES}/{index}").get("status", {})
        state = status.get("detailed_state", "")
        if state != last:
            print(f"Index state: {state}", flush=True)
            last = state
        indexed = int(status.get("indexed_row_count") or 0)
        if status.get("ready") and indexed == n:
            return indexed
        if "FAIL" in state or "ERROR" in state:
            raise RuntimeError("Index sync failed: " + str(status.get("message", state))[:600])
        time.sleep(10)
    raise TimeoutError("Index did not finish the triggered sync within 35 minutes")


def expected_match(case, hits, passages):
    if not case["expectedFiles"]:
        return None
    return any(hit["file"] in case["expectedFiles"] and all(
        normalized(fragment) in normalized(passages[hit["chunk_id"]]["text"]) for fragment in case["evidence"]
    ) for hit in hits)


def exact_sql(ws, warehouse, table, cases):
    """Check the same vectors in one exact cosine search statement on the managed Delta source."""
    questions = [{"id": c["id"], "query_vector": encode_query(c["query"]).tolist()} for c in cases]
    sql = f"""WITH questions AS (
      SELECT q.id, q.query_vector FROM (
        SELECT explode(from_json(:queries, 'array<struct<id:string,query_vector:array<float>>>')) AS q)),
      scored AS (SELECT q.id, p.chunk_id, p.source_file, p.source_type,
        aggregate(zip_with(p.embedding, q.query_vector, (x,y) -> double(x)*double(y)), 0D, (a,v) -> a+v)
        / sqrt(aggregate(p.embedding, 0D, (a,x) -> a+double(x)*double(x))
             * aggregate(q.query_vector, 0D, (a,x) -> a+double(x)*double(x))) AS score
        FROM {table} AS p CROSS JOIN questions AS q),
      ranked AS (SELECT *, row_number() OVER (PARTITION BY id ORDER BY score DESC, chunk_id) AS pos FROM scored)
      SELECT id,chunk_id,source_file,source_type,score FROM ranked WHERE pos <= 5 ORDER BY id,pos"""
    result = ws.sql(warehouse, sql, [{"name": "queries", "type": "STRING", "value": json.dumps(questions, separators=(",", ":"))}])
    hits = {case["id"]: [] for case in cases}
    passages = {row["chunk_id"]: row for row in corpus_rows()}
    for ident, key, file, typ, score in result["result"]["data_array"]:
        if (passages[key]["file"], passages[key]["type"]) != (file, typ):
            raise RuntimeError("SQL returned a passage outside the exported revision")
        hits[ident].append({"chunk_id": key, "file": file, "type": typ, "score": float(score)})
    if any(len(group) != 5 or len({hit["chunk_id"] for hit in group}) != 5 for group in hits.values()):
        raise RuntimeError("Unexpected SQL top-five result counts")
    return {"engine": "Databricks SQL", "query_type": "EXACT_COSINE", "platform": "Databricks Free Edition",
            "statement_id": result["statement_id"], "recorded_at": datetime.now(timezone.utc).isoformat(),
            "corpus_version": corpus_version(), "passage_count": len(passages), "query_count": len(cases),
            "top_k": 5, "queries": [{"id": c["id"], "query": c["query"],
                "expected_match_in_top5": expected_match(c, hits[c["id"]], passages), "hits": hits[c["id"]]} for c in cases]}


def measure(ws, index, cases, rows, checkpoint=None):
    source = {r["chunk_id"]: r for r in rows}
    records = []
    for case in cases:
        vector = encode_query(case["query"]).tolist()
        start = time.monotonic()
        # The control plane can report every row indexed before the query plane serves it.
        deadline = time.monotonic() + 900
        while True:
            try:
                response = ws.api("post", f"{INDEXES}/{index}/query", {"columns": ["chunk_id", "source_file", "source_type", "passage_text"],
                                  "query_vector": vector, "query_type": "ANN", "num_results": 5})
                break
            except RuntimeError as exc:
                retryable = ("not ready", "temporarily unavailable", "rate limit", "too many requests", "unavailable", "timed out")
                if time.monotonic() >= deadline or not any(reason in str(exc).casefold() for reason in retryable):
                    raise
                time.sleep(8)
                start = time.monotonic()
        elapsed = round((time.monotonic() - start) * 1000)
        cols = [c["name"] for c in response["manifest"]["columns"]]
        hits = []
        for values in response["result"].get("data_array", []):
            r = dict(zip(cols, values, strict=True))
            passage = source[r["chunk_id"]]
            if (r["source_file"], r["source_type"], r["passage_text"]) != (passage["file"], passage["type"], passage["text"]):
                raise RuntimeError("Remote result disagrees with the current app's passage")
            hits.append({"chunk_id": r["chunk_id"], "file": r["source_file"], "type": r["source_type"], "score": float(r["score"])})
        if len(hits) != 5 or len({h["chunk_id"] for h in hits}) != 5:
            raise RuntimeError("Expected five distinct managed search results")
        records.append({"id": case["id"], "query": case["query"], "duration_ms": elapsed,
                        "expected_match_in_top5": expected_match(case, hits, source), "hits": hits})
        if checkpoint:
            checkpoint.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
        if len(records) in {1, len(cases)}:
            print(f"Verified {len(records)}/{len(cases)} managed AI Search queries.", flush=True)
    return records


def remove_search_resource(ws, path):
    """Databricks accepts deletion before the index or endpoint has disappeared."""
    ws.api("delete", path)
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        try:
            ws.api("get", path)
        except RuntimeError as exc:
            message = str(exc).casefold()
            if any(marker in message for marker in ("not found", "does not exist", "resource_does_not_exist")):
                return
            if "being deleted or has been deleted" not in message:
                raise
            if path.startswith(ENDPOINTS + "/"):
                remaining = ws.api("get", ENDPOINTS).get("endpoints", [])
                if path.rsplit("/", 1)[-1] not in {ep["name"] for ep in remaining}:
                    return
        time.sleep(3)
    raise TimeoutError("Deletion did not finish for " + path.rsplit("/", 1)[-1])


def make_receipt(run_id, native_ids, indexed, queries):
    return {"platform": "Databricks Free Edition", "engine": "Databricks AI Search", "recorded_at": datetime.now(timezone.utc).isoformat(),
            "verification_run": run_id, "native_ids": native_ids, "index_type": "DELTA_SYNC", "pipeline_type": "TRIGGERED", "query_type": "ANN",
            "embedding_dimensions": 384, "vector_sha256": hashlib.sha256((ASSETS / "vectors.npy").read_bytes()).hexdigest(),
            "corpus_version": corpus_version(), "passage_count": len(corpus_rows()), "indexed_rows": indexed, "query_count": len(queries),
            "top_k": 5, "queries": queries, "resource_cleanup": {"index_deleted": True, "endpoint_deleted": True, "source_table_deleted": True}}


def run(args):
    ws = Workspace(args.cli, args.profile)
    if ws.call("auth", "describe")["details"]["host"].rstrip("/") != args.free_edition_host.rstrip("/"):
        raise ValueError("The CLI profile does not match the specified Free Edition workspace")
    warehouse = ws.call("warehouses", "get", args.warehouse_id)
    if not warehouse.get("enable_serverless_compute") or warehouse["cluster_size"].lower() != "2x-small":
        raise ValueError("Use the existing Free Edition serverless 2X-Small warehouse")
    if not args.sql_only and ws.api("get", ENDPOINTS).get("endpoints"):
        raise ValueError("The workspace already has a search endpoint. This drill needs a free endpoint slot.")
    rows = corpus_rows()
    vectors = np.load(ASSETS / "vectors.npy", allow_pickle=False)
    if vectors.shape != (len(rows), 384):
        raise ValueError("Corpus and bundled MiniLM vectors differ")
    if args.query:
        cases = [{"id": "custom", "query": validate_query({"query": args.query}), "expectedFiles": [], "evidence": []}]
    else:
        suites = load_cases()
        cases = suites["original"] + suites["challenge"]
    run_id = uuid.uuid4().hex[:12]
    endpoint = f"contextroute-{run_id}"
    index, table = f"{SCHEMA}.idx_{run_id}", f"{SCHEMA}.passages_{run_id}"
    print(f"Run {run_id} · {len(rows)} passages · {len(cases)} questions", flush=True)
    created_endpoint = created_index = loaded_table = False
    try:
        ws.sql(args.warehouse_id, f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
        ws.sql(args.warehouse_id, f"""CREATE TABLE {table}
               (chunk_id STRING,source_file STRING,source_type STRING,passage_text STRING,embedding ARRAY<FLOAT>)
               USING DELTA TBLPROPERTIES ('delta.enableChangeDataFeed'='true')""")
        loaded_table = True
        load_table(ws, args.warehouse_id, table, rows, vectors)
        print(f"Verified {len(rows)} distinct Delta rows", flush=True)
        if args.sql_only:
            return exact_sql(ws, args.warehouse_id, table, cases)
        ws.api("post", ENDPOINTS, {"name": endpoint, "endpoint_type": "STANDARD"})
        created_endpoint = True
        endpoint_deadline = time.monotonic() + 300
        while ws.api("get", f"{ENDPOINTS}/{endpoint}")["endpoint_status"]["state"] != "ONLINE":
            if time.monotonic() >= endpoint_deadline:
                raise TimeoutError("Endpoint did not become ready")
            time.sleep(5)
        ws.api("post", INDEXES, {"name": index, "endpoint_name": endpoint, "primary_key": "chunk_id", "index_type": "DELTA_SYNC",
               "delta_sync_index_spec": {"source_table": table, "pipeline_type": "TRIGGERED",
               "embedding_vector_columns": [{"name": "embedding", "embedding_dimension": 384}]}})
        created_index = True
        if args.sql_output:
            sql_receipt = exact_sql(ws, args.warehouse_id, table, cases)
            args.sql_output.write_text(json.dumps(sql_receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"Verified {len(cases)} exact SQL searches on the managed Delta source.", flush=True)
        indexed = await_index(ws, index, len(rows))
        native_ids = {
            "endpoint_id": ws.api("get", f"{ENDPOINTS}/{endpoint}")["id"],
            "delta_table_id": ws.call("tables", "get", table)["table_id"],
            "pipeline_id": ws.api("get", f"{INDEXES}/{index}")["delta_sync_index_spec"]["pipeline_id"],
        }
        queries = measure(ws, index, cases, rows, args.progress_file)
    finally:
        errors = []
        for label, enabled, cleanup in [
            ("index", created_index, lambda: remove_search_resource(ws, f"{INDEXES}/{index}")),
            ("endpoint", created_endpoint, lambda: remove_search_resource(ws, f"{ENDPOINTS}/{endpoint}")),
            ("source table", loaded_table, lambda: ws.sql(args.warehouse_id, f"DROP TABLE IF EXISTS {table}")),
        ]:
            if enabled:
                try:
                    cleanup()
                except Exception as exc:
                    errors.append(f"{label}: {exc}")
        if warehouse["state"] in {"STOPPED", "STOPPING"}:
            current = ws.call("warehouses", "get", args.warehouse_id)
            if current["state"] == "RUNNING" and current.get("num_active_sessions") == 0:
                ws.call("warehouses", "stop", args.warehouse_id, "--no-wait")
        if errors:
            raise RuntimeError(f"Cleanup failed for run {run_id}: " + "; ".join(errors))
    return make_receipt(run_id, native_ids, indexed, queries)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", default="databricks")
    parser.add_argument("--profile", required=True)
    parser.add_argument("--free-edition-host", required=True)
    parser.add_argument("--warehouse-id", required=True)
    parser.add_argument("--query", help="Search one new question instead of running the benchmark")
    parser.add_argument("--output", type=Path, help="Write a public JSON receipt to this file")
    parser.add_argument("--sql-only", action="store_true", help="Run exact cosine in the SQL warehouse without creating an AI Search endpoint")
    parser.add_argument("--sql-output", type=Path, help="Also record exact cosine results independently from Databricks SQL")
    parser.add_argument("--progress-file", type=Path, help="Save completed native query records during the run")
    args = parser.parse_args()
    receipt = run(args)
    default_file = "databricks-sql-retrieval.json" if args.sql_only else "databricks-retrieval.json"
    output = args.output or (None if args.query else ROOT / "demo/public" / default_file)
    result = json.dumps(receipt, indent=2, ensure_ascii=False) + "\n"
    if output is None:
        print(result)
    else:
        output.write_text(result, encoding="utf-8")
        print(f"Saved {receipt['query_count']} managed queries to {output}")
