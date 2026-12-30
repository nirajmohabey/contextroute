"""Refresh the portable index using the original chunkers, encoder and routing rules."""
import inspect
import json
import shutil
import sys
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

DEMO = Path(__file__).resolve().parents[1]
ROOT = DEMO.parent
sys.path.insert(0, str(ROOT))

from config import (  # noqa: E402
    CHUNK_CONFIGS, DATA_DIR, EMBEDDING_MODEL, HYBRID_RETRIEVAL,
    INTENT_SOURCE_BOOST, RETRIEVAL_CONFIG, classify_query_intent,
)
from src.chunkers import BlogChunker, DocumentationChunker, ForumChunker  # noqa: E402
from src.utils.data_loader import DataLoader  # noqa: E402

MODEL_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"


def main() -> None:
    assets = DEMO / "backend" / "assets"
    loader = DataLoader()
    chunks = []
    for source, extension, chunker_type in [
        ("documentation", "md", DocumentationChunker),
        ("forums", "json", ForumChunker),
        ("blogs", "md", BlogChunker),
    ]:
        chunker = chunker_type(CHUNK_CONFIGS[source])
        for document in loader.load_documents(DATA_DIR / source, extension):
            filename = Path(document.metadata["file_path"]).name
            for chunk in chunker.chunk_document(document):
                chunks.append({
                    "chunk_id": f"{source}_{filename}_{chunk.chunk_index}", "file": filename,
                    "type": source, "text": chunk.content,
                })

    if not chunks:
        raise ValueError("The corpus is empty")
    encoder = SentenceTransformer(EMBEDDING_MODEL, revision=MODEL_REVISION, device="cpu")
    vectors = encoder.encode([item["text"] for item in chunks], normalize_embeddings=True)
    np.save(assets / "vectors.npy", vectors.astype(np.float32), allow_pickle=False)
    with (assets / "index.json").open("w", encoding="utf-8") as target:
        json.dump({
            "chunks": chunks,
            "boosts": INTENT_SOURCE_BOOST,
            "dense_weight": HYBRID_RETRIEVAL["dense_weight"],
            "bm25_weight": HYBRID_RETRIEVAL["bm25_weight"],
            "pool_multiplier": RETRIEVAL_CONFIG["initial_pool_multiplier"],
        }, target, ensure_ascii=False, separators=(",", ":"))
    (DEMO / "backend" / "intent.py").write_text(
        "# Generated from config.py by demo/tools/build_index.py.\nimport re\n\n\n"
        + inspect.getsource(classify_query_intent), encoding="utf-8",
    )
    for module in ["bm25.py", "fusion.py"]:
        shutil.copyfile(ROOT / "src" / "retrieval" / module, DEMO / "backend" / module)
    print(f"Exported {len(chunks)} passages and {vectors.shape[1]}-dimensional vectors.")


if __name__ == "__main__":
    main()
