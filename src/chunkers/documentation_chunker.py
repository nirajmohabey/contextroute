"""
Chunking strategy for official documentation
"""
from typing import List
from .base_chunker import BaseChunker, Chunk
import re

class DocumentationChunker(BaseChunker):
    """Chunking strategy optimized for official documentation"""
    
    def __init__(self, chunk_size: int = 512, chunk_overlap: int = 50):
        super().__init__(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            separators=["\n\n", "\n", ".", "!", "?"]
        )
    
    def chunk_document(self, document) -> List[Chunk]:
        """Chunk documentation with section awareness"""
        chunks = []
        content = document.content
        
        # Split by major sections (headers)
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
                    
                    # Add section metadata
                    section_title = self._extract_section_title(section)
                    if section_title:
                        chunk.metadata["section"] = section_title
                    
                    chunks.append(chunk)
                    chunk_index += 1
                    current_pos += len(chunk_content)
        
        return chunks
    
    def _split_by_sections(self, content: str) -> List[str]:
        """Split content by major sections (headers)"""
        # Look for markdown headers or HTML headers
        header_pattern = r'^(#{1,6}\s+.+|\n#{1,6}\s+.+)'
        sections = re.split(header_pattern, content, flags=re.MULTILINE)
        
        # Filter out empty sections
        return [section.strip() for section in sections if section.strip()]
    
    def _extract_section_title(self, section: str) -> str:
        """Extract section title from markdown or HTML"""
        lines = section.split('\n')
        for line in lines[:3]:  # Check first 3 lines
            if line.startswith('#'):
                return line.strip('# ').strip()
            elif line.startswith('<h'):
                # Extract from HTML header
                match = re.search(r'<h[1-6][^>]*>(.*?)</h[1-6]>', line)
                if match:
                    return match.group(1).strip()
        return ""
    
    def _split_text(self, text: str) -> List[str]:
        """Override to handle documentation-specific splitting"""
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
