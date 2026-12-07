"""Exercise the release through its public HTTP contract with no credentials."""
import json
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def check(origin):
    def fetch(path, body=None):
        request = Request(origin + path, data=json.dumps(body).encode() if body else None,
                          headers={"Content-Type": "application/json"} if body else {})
        with urlopen(request, timeout=45) as response:
            return response.read()

    assert b"Search and retrieval report" in fetch("/retrieval")
    benchmark = json.loads(fetch("/retrieval-benchmark.json"))
    version = benchmark["corpusVersion"]
    for strategy in ("weighted", "rrf", "lexical"):
        data = json.loads(fetch("/api/query", {"query": "Rate limits on the API", "strategy": strategy}))
        assert data["corpus_version"] == version and data["strategy"] == strategy
        citation = data["answer"]["citation_id"]
        path = "/api/query?" + urlencode({"chunk_id": citation, "corpus_version": version})
        passage = json.loads(fetch(path))
        assert passage["chunk_id"] == citation and data["answer"]["text"] in passage["text"]
        try:
            fetch(path.replace(version, "0" * 64))
        except HTTPError as error:
            assert error.code == 404
        else:
            raise AssertionError("A stale citation resolved to a newer corpus")
    outside = json.loads(fetch("/api/query", {"query": "What is the capital of France?"}))
    assert outside["answer"] is None
    trace = json.loads(fetch("/retrieval-trace.json"))
    assert trace["readBack"] and trace["corpusVersion"] == version and len(trace["turns"]) == 2
    runs = json.loads(fetch("/managed-runs.json"))["runs"]
    assert runs
    for run in runs:
        managed = json.loads(fetch(run["path"]))
        assert managed["corpus_version"] == version and len(managed["queries"]) == managed["query_count"] == 42
        assert all(len(q["hits"]) == managed["top_k"] for q in managed["queries"])
        hit = managed["queries"][0]["hits"][0]
        passage = json.loads(fetch("/api/query?" + urlencode({"chunk_id": hit["chunk_id"], "corpus_version": version})))
        assert (passage["file"], passage["type"]) == (hit["file"], hit["type"])
    print("Verified all three searches, cited passage lookup, stale-version refusal, answer abstention, MLflow trace and managed search replay.")


if __name__ == "__main__":
    check(sys.argv[1].rstrip("/"))
