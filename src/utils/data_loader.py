"""
Data loading utilities for different source types
"""
import json
import markdown
from pathlib import Path
from typing import Dict, List, Any
from bs4 import BeautifulSoup
from dataclasses import dataclass

@dataclass
class Document:
    """Standard document structure for all sources"""
    id: str
    content: str
    source_type: str
    metadata: Dict[str, Any]
    title: str = ""
    author: str = ""
    date: str = ""

class DataLoader:
    """Loads and processes documents from different sources"""
    
    def __init__(self):
        self.supported_formats = ['.txt', '.md', '.json', '.html']
    
    def load_documentation(self, file_path: Path) -> Document:
        """Load official documentation files"""
        content = self._read_file(file_path)
        
        # Extract metadata from filename and content
        title = file_path.stem.replace('_', ' ').title()
        author = "MediScript Technical Team"
        
        # Try to extract title from markdown header
        if file_path.suffix == '.md' and content.startswith('#'):
            lines = content.split('\n')
            for line in lines[:5]:  # Check first 5 lines
                if line.startswith('#'):
                    title = line.strip('# ').strip()
                    break
        
        return Document(
            id=f"doc_{file_path.stem}",
            content=content,
            source_type="documentation",
            metadata={
                "file_path": str(file_path),
                "file_size": len(content),
                "authority_level": "high"
            },
            title=title,
            author=author,
            date="2024-01-15"  # Simulated date
        )
    
    def load_forum_post(self, file_path: Path) -> Document:
        """Load forum discussion posts"""
        content = self._read_file(file_path)
        
        # Parse JSON if it's a structured forum post
        if file_path.suffix == '.json':
            try:
                data = json.loads(content)
                return Document(
                    id=f"forum_{data.get('id', file_path.stem)}",
                    content=data.get('content', ''),
                    source_type="forums",
                    metadata={
                        "thread_id": data.get('thread_id', ''),
                        "author": data.get('author', 'Anonymous'),
                        "replies": data.get('replies', 0),
                        "upvotes": data.get('upvotes', 0),
                        "authority_level": "medium"
                    },
                    title=data.get('title', 'Forum Discussion'),
                    author=data.get('author', 'Anonymous'),
                    date=data.get('date', '2024-01-10')
                )
            except json.JSONDecodeError:
                pass
        
        # Fallback for plain text
        return Document(
            id=f"forum_{file_path.stem}",
            content=content,
            source_type="forums",
            metadata={
                "authority_level": "medium",
                "file_path": str(file_path)
            },
            title=f"Forum Discussion: {file_path.stem}",
            author="Community User",
            date="2024-01-10"
        )
    
    def load_blog_post(self, file_path: Path) -> Document:
        """Load technical blog posts"""
        content = self._read_file(file_path)
        
        # Parse markdown to extract metadata
        title = file_path.stem.replace('_', ' ').title()
        author = "MediScript Engineering Team"
        
        if file_path.suffix == '.md':
            # Extract title and author from markdown frontmatter or headers
            lines = content.split('\n')
            for i, line in enumerate(lines[:10]):
                if line.startswith('# '):
                    title = line.strip('# ').strip()
                elif line.startswith('**Author:**'):
                    author = line.replace('**Author:**', '').strip()
                elif line.startswith('**Date:**'):
                    date = line.replace('**Date:**', '').strip()
                    break
        
        return Document(
            id=f"blog_{file_path.stem}",
            content=content,
            source_type="blogs",
            metadata={
                "file_path": str(file_path),
                "authority_level": "low",
                "content_type": "blog_post"
            },
            title=title,
            author=author,
            date="2024-01-12"
        )
    
    def _read_file(self, file_path: Path) -> str:
        """Read file content with proper encoding handling"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                return f.read()
        except UnicodeDecodeError:
            # Fallback to latin-1 encoding
            with open(file_path, 'r', encoding='latin-1') as f:
                return f.read()
    
    def load_all_documents(self, data_dir: Path) -> List[Document]:
        """Load all documents from a directory"""
        documents = []
        
        if not data_dir.exists():
            return documents
        
        for file_path in data_dir.rglob('*'):
            if file_path.is_file() and file_path.suffix in self.supported_formats:
                try:
                    if 'documentation' in str(data_dir):
                        doc = self.load_documentation(file_path)
                    elif 'forums' in str(data_dir):
                        doc = self.load_forum_post(file_path)
                    elif 'blogs' in str(data_dir):
                        doc = self.load_blog_post(file_path)
                    else:
                        continue
                    
                    documents.append(doc)
                except Exception as e:
                    print(f"Error loading {file_path}: {e}")
                    continue
        
        return documents
