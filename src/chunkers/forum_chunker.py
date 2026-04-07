"""
Chunking strategy for forum posts and discussions.
"""
from typing import Any, Dict, List, Optional

from .base_chunker import BaseChunker, Chunk


class ForumChunker(BaseChunker):
    """Chunking strategy optimized for forum discussions."""

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        cfg = config or {}
        super().__init__(
            chunk_size=cfg.get("chunk_size", 256),
            chunk_overlap=cfg.get("chunk_overlap", 25),
            separators=cfg.get("separators", ["\n\n", "\n"]),
        )

    def chunk_document(self, document) -> List[Chunk]:
        if hasattr(document, "metadata") and "responses" in document.metadata:
            return self._chunk_json_forum_post(document)
        return self._chunk_text_forum_post(document)

    def _chunk_json_forum_post(self, document) -> List[Chunk]:
        chunks: List[Chunk] = []
        title = getattr(document, "title", "") or ""
        prefix = f"[Thread: {title}]\n" if title else ""

        main_chunks = self._split_text(prefix + document.content)
        for i, chunk_content in enumerate(main_chunks):
            if not chunk_content.strip():
                continue
            chunk = self._create_chunk(chunk_content, document, i)
            chunk.metadata.update(
                {
                    "post_type": "main_post",
                    "thread_id": document.metadata.get("thread_id", ""),
                    "author": document.metadata.get("author", "Unknown"),
                    "upvotes": document.metadata.get("upvotes", 0),
                    "replies": document.metadata.get("replies", 0),
                }
            )
            chunks.append(chunk)

        responses = document.metadata.get("responses") or []
        idx = len(chunks)
        for response in responses:
            r_author = response.get("author", "Unknown")
            r_content = response.get("content", "")
            labeled = f"[Reply from {r_author}]\n{r_content}"
            response_chunks = self._split_text(labeled)
            for response_chunk in response_chunks:
                if not response_chunk.strip():
                    continue
                chunk = self._create_chunk(response_chunk, document, idx)
                chunk.metadata.update(
                    {
                        "post_type": "response",
                        "response_author": r_author,
                        "response_date": response.get("date", ""),
                        "thread_id": document.metadata.get("thread_id", ""),
                    }
                )
                chunks.append(chunk)
                idx += 1

        return chunks

    def _chunk_text_forum_post(self, document) -> List[Chunk]:
        chunks: List[Chunk] = []
        text_chunks = self._split_text(document.content)
        for i, chunk_content in enumerate(text_chunks):
            if not chunk_content.strip():
                continue
            chunk = self._create_chunk(chunk_content, document, i)
            chunk.metadata.update({"post_type": "forum_post", "authority_level": "medium"})
            chunks.append(chunk)
        return chunks

    def _split_text(self, text: str) -> List[str]:
        if not text.strip():
            return []

        paragraphs = text.split("\n\n")
        chunks: List[str] = []

        for paragraph in paragraphs:
            if len(paragraph) <= self.chunk_size:
                chunks.append(paragraph.strip())
            else:
                lines = paragraph.split("\n")
                current_chunk = ""
                for line in lines:
                    if len(current_chunk) + len(line) + 1 <= self.chunk_size:
                        current_chunk = current_chunk + "\n" + line if current_chunk else line
                    else:
                        if current_chunk:
                            chunks.append(current_chunk.strip())
                        current_chunk = line
                if current_chunk:
                    chunks.append(current_chunk.strip())

        return [c for c in chunks if c.strip()]
