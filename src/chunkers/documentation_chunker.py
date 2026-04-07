"""
Chunking strategy for official documentation.
"""
import re
from typing import Any, Dict, List, Optional

from .base_chunker import BaseChunker, Chunk


class DocumentationChunker(BaseChunker):
    """Chunking strategy optimized for official documentation."""

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        cfg = config or {}
        super().__init__(
            chunk_size=cfg.get("chunk_size", 512),
            chunk_overlap=cfg.get("chunk_overlap", 50),
            separators=cfg.get("separators", ["\n\n", "\n", ".", "!", "?"]),
        )

    def chunk_document(self, document) -> List[Chunk]:
        chunks: List[Chunk] = []
        content = document.content
        sections = self._split_by_sections(content)
        chunk_index = 0
        current_pos = 0

        for section in sections:
            section_title = self._extract_section_title(section)
            section_chunks = self._split_text(section)

            for chunk_content in section_chunks:
                if not chunk_content.strip():
                    continue
                if section_title:
                    chunk_content = f"[Section: {section_title}]\n{chunk_content}"
                chunk = self._create_chunk(chunk_content, document, chunk_index, current_pos)
                if section_title:
                    chunk.metadata["section"] = section_title
                chunks.append(chunk)
                chunk_index += 1
                current_pos += len(chunk_content)

        return chunks

    def _split_by_sections(self, content: str) -> List[str]:
        header_pattern = r"^(#{1,6}\s+.+|\n#{1,6}\s+.+)"
        sections = re.split(header_pattern, content, flags=re.MULTILINE)
        return [s.strip() for s in sections if s.strip()]

    def _extract_section_title(self, section: str) -> str:
        for line in section.split("\n")[:3]:
            if line.startswith("#"):
                return line.strip("# ").strip()
            if line.startswith("<h"):
                match = re.search(r"<h[1-6][^>]*>(.*?)</h[1-6]>", line)
                if match:
                    return match.group(1).strip()
        return ""

    def _split_text(self, text: str) -> List[str]:
        if len(text) <= self.chunk_size:
            return [text] if text.strip() else []

        chunks: List[str] = []
        current_chunk = ""
        paragraphs = text.split("\n\n")

        for paragraph in paragraphs:
            if len(current_chunk) + len(paragraph) + 2 <= self.chunk_size:
                current_chunk = (
                    current_chunk + "\n\n" + paragraph if current_chunk else paragraph
                )
            else:
                if current_chunk:
                    chunks.append(current_chunk)
                if len(paragraph) > self.chunk_size:
                    chunks.extend(super()._split_text(paragraph))
                else:
                    current_chunk = paragraph

        if current_chunk:
            chunks.append(current_chunk)

        return chunks
