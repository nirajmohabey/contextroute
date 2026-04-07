"""
Data loading utilities for different source types.
"""
import json
from pathlib import Path
from typing import Any, Dict, List

from dataclasses import dataclass


@dataclass
class Document:
    """Standard document structure for all sources."""

    id: str
    content: str
    source_type: str
    metadata: Dict[str, Any]
    title: str = ""
    author: str = ""
    date: str = ""


class DataLoader:
    """Loads and processes documents from different sources."""

    def __init__(self):
        self.supported_formats = [".txt", ".md", ".json", ".html"]

    def load_documents(self, directory: Path, extension: str) -> List[Document]:
        """Load all files with the given extension (without dot) from a directory."""
        ext = f".{extension.lstrip('.')}"
        out: List[Document] = []
        if not directory.exists():
            return out
        for file_path in sorted(directory.glob(f"*{ext}")):
            if not file_path.is_file():
                continue
            try:
                if "documentation" in str(directory).replace("\\", "/"):
                    out.append(self.load_documentation(file_path))
                elif "forums" in str(directory).replace("\\", "/"):
                    out.append(self.load_forum_post(file_path))
                elif "blogs" in str(directory).replace("\\", "/"):
                    out.append(self.load_blog_post(file_path))
            except Exception as e:
                print(f"Error loading {file_path}: {e}")
        return out

    def load_documentation(self, file_path: Path) -> Document:
        content = self._read_file(file_path)
        title = file_path.stem.replace("_", " ").title()
        author = "ContextRoute Technical Team"

        if file_path.suffix == ".md" and content.startswith("#"):
            for line in content.split("\n")[:5]:
                if line.startswith("#"):
                    title = line.strip("# ").strip()
                    break

        return Document(
            id=f"doc_{file_path.stem}",
            content=content,
            source_type="documentation",
            metadata={
                "file_path": str(file_path),
                "file_size": len(content),
                "authority_level": "high",
            },
            title=title,
            author=author,
            date="2024-01-15",
        )

    def load_forum_post(self, file_path: Path) -> Document:
        content = self._read_file(file_path)
        if file_path.suffix == ".json":
            try:
                data = json.loads(content)
                thread_id = data.get("thread_id") or file_path.stem
                replies = data.get("replies") or []
                responses = [
                    {
                        "author": r.get("author", "Unknown"),
                        "date": r.get("date", ""),
                        "content": r.get("content", ""),
                    }
                    for r in replies
                ]
                return Document(
                    id=f"forum_{data.get('id', file_path.stem)}",
                    content=data.get("content", ""),
                    source_type="forums",
                    metadata={
                        "file_path": str(file_path),
                        "thread_id": thread_id,
                        "author": data.get("author", "Anonymous"),
                        "replies": len(replies),
                        "upvotes": data.get("upvotes", 0),
                        "authority_level": "medium",
                        "responses": responses,
                    },
                    title=data.get("title", "Forum Discussion"),
                    author=data.get("author", "Anonymous"),
                    date=data.get("date", "2024-01-10"),
                )
            except json.JSONDecodeError:
                pass

        return Document(
            id=f"forum_{file_path.stem}",
            content=content,
            source_type="forums",
            metadata={
                "authority_level": "medium",
                "file_path": str(file_path),
                "thread_id": file_path.stem,
            },
            title=f"Forum Discussion: {file_path.stem}",
            author="Community User",
            date="2024-01-10",
        )

    def load_blog_post(self, file_path: Path) -> Document:
        content = self._read_file(file_path)
        title = file_path.stem.replace("_", " ").title()
        author = "ContextRoute Engineering Team"
        date = "2024-01-12"

        if file_path.suffix == ".md":
            for line in content.split("\n")[:15]:
                if line.startswith("# "):
                    title = line.strip("# ").strip()
                elif line.startswith("**Author:**"):
                    author = line.replace("**Author:**", "").strip()
                elif line.startswith("**Date:**"):
                    date = line.replace("**Date:**", "").strip()

        return Document(
            id=f"blog_{file_path.stem}",
            content=content,
            source_type="blogs",
            metadata={
                "file_path": str(file_path),
                "authority_level": "low",
                "content_type": "blog_post",
            },
            title=title,
            author=author,
            date=date,
        )

    def _read_file(self, file_path: Path) -> str:
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                return f.read()
        except UnicodeDecodeError:
            with open(file_path, "r", encoding="latin-1") as f:
                return f.read()
