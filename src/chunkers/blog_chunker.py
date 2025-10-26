"""
Chunking strategy for blog posts and articles
"""
from typing import List
from .base_chunker import BaseChunker, Chunk
import re

class BlogChunker(BaseChunker):
    """Chunking strategy optimized for blog posts and articles"""
    
    def __init__(self, chunk_size: int = 400, chunk_overlap: int = 40):
        super().__init__(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            separators=["\n\n", "\n", ".", "!"]
        )
    
    def chunk_document(self, document) -> List[Chunk]:
        """Chunk blog posts with section awareness"""
        chunks = []
        content = document.content
        
        # Extract metadata from markdown frontmatter
        frontmatter, content = self._extract_frontmatter(content)
        
        # Split by sections (headers)
        sections = self._split_by_sections(content)
        
        chunk_index = 0
        current_pos = 0
        
        for section in sections:
            section_chunks = self._split_text(section)
            
            for chunk_content in section_chunks:
                if chunk_content.strip():
                    chunk = self._create_chunk(
                        chunk_content,
                        document,
                        chunk_index,
                        current_pos
                    )
                    
                    # Add blog-specific metadata
                    chunk.metadata.update({
                        "content_type": "blog_post",
                        "section": self._extract_section_title(section),
                        "frontmatter": frontmatter
                    })
                    
                    chunks.append(chunk)
                    chunk_index += 1
                    current_pos += len(chunk_content)
        
        return chunks
    
    def _extract_frontmatter(self, content: str) -> tuple:
        """Extract YAML frontmatter from markdown"""
        frontmatter = {}
        
        if content.startswith('---'):
            parts = content.split('---', 2)
            if len(parts) >= 3:
                frontmatter_text = parts[1].strip()
                content = parts[2].strip()
                
                # Parse simple YAML-like frontmatter
                for line in frontmatter_text.split('\n'):
                    if ':' in line:
                        key, value = line.split(':', 1)
                        frontmatter[key.strip()] = value.strip().strip('"\'')
        
        return frontmatter, content
    
    def _split_by_sections(self, content: str) -> List[str]:
        """Split content by sections (headers)"""
        # Look for markdown headers
        header_pattern = r'^(#{1,6}\s+.+|\n#{1,6}\s+.+)'
        sections = re.split(header_pattern, content, flags=re.MULTILINE)
        
        # Filter out empty sections
        return [section.strip() for section in sections if section.strip()]
    
    def _extract_section_title(self, section: str) -> str:
        """Extract section title from markdown header"""
        lines = section.split('\n')
        for line in lines[:3]:  # Check first 3 lines
            if line.startswith('#'):
                return line.strip('# ').strip()
        return ""
    
    def _split_text(self, text: str) -> List[str]:
        """Override to handle blog-specific splitting"""
        if len(text) <= self.chunk_size:
            return [text] if text.strip() else []
        
        chunks = []
        current_chunk = ""
        
        # Split by paragraphs first
        paragraphs = text.split('\n\n')
        
        for paragraph in paragraphs:
            if len(current_chunk) + len(paragraph) + 2 <= self.chunk_size:
                if current_chunk:
                    current_chunk += '\n\n' + paragraph
                else:
                    current_chunk = paragraph
            else:
                if current_chunk:
                    chunks.append(current_chunk)
                
                # If paragraph is too large, split it further
                if len(paragraph) > self.chunk_size:
                    chunks.extend(super()._split_text(paragraph))
                else:
                    current_chunk = paragraph
        
        if current_chunk:
            chunks.append(current_chunk)
        
        return chunks
