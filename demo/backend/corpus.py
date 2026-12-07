"""Identity and displayed text for a reproducible revision of the support corpus."""
import hashlib
import json
from functools import lru_cache
from pathlib import Path

ASSETS = Path(__file__).with_name("assets")


@lru_cache(maxsize=1)
def load_corpus() -> dict:
    return json.loads((ASSETS / "index.json").read_text(encoding="utf-8"))


def passage(chunks: list[dict], pos: int) -> str:
    text = chunks[pos]["text"]
    # The source chunker indexes headings independently. Quote the following body for context.
    if text.startswith("[Section:") and "\n" in text:
        heading = text.split("\n", 1)[1]
        if heading.startswith("#") and "\n" not in heading:
            for following in chunks[pos + 1:]:
                if following["file"] != chunks[pos]["file"]:
                    break
                body = following["text"]
                if not body.startswith("[Section:"):
                    return heading + "\n\n" + body
                next_heading = body.partition("\n")[2]
                if next_heading.startswith("#") and len(next_heading.split()[0]) <= len(heading.split()[0]):
                    break
    return text


@lru_cache(maxsize=1)
def corpus_rows() -> tuple[dict, ...]:
    chunks = load_corpus()["chunks"]
    if len({row["chunk_id"] for row in chunks}) != len(chunks):
        raise ValueError("Duplicate passage ID in the indexed corpus")
    return tuple({**chunk, "text": passage(chunks, pos)} for pos, chunk in enumerate(chunks))


@lru_cache(maxsize=1)
def corpus_version() -> str:
    rows = [[r["chunk_id"], r["file"], r["type"], r["text"]] for r in corpus_rows()]
    encoded = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def get_passage(chunk_id: str, version: str | None = None) -> dict | None:
    current = corpus_version()
    if version is not None and version != current:
        return None
    for row in corpus_rows():
        if row["chunk_id"] == chunk_id:
            return {**row, "corpus_version": current}
    return None
