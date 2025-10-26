"""
Base chunking class for all document types
"""
from abc import ABC, abstractmethod
from typing import List, Dict, Any
from dataclasses import dataclass
import re

@dataclass
class Chunk:
    """Represents a text chunk with metadata"""
    id: str
    content: str
    source_type: str
    source_id: str
    chunk_index: int
    metadata: Dict[str, Any]
    start_char: int = 0
    end_char: int = 0

class BaseChunker(ABC):
    """Abstract base class for all chunking strategies"""
    
    def __init__(self, chunk_size: int, chunk_overlap: int, separators: List[str]):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.separators = separators
    
    @abstractmethod
    def chunk_document(self, document) -> List[Chunk]:
        """Chunk a document into smaller pieces"""
        pass
    
    def _split_text(self, text: str) -> List[str]:
        """Split text using the configured separators"""
        if not text.strip():
            return []
        
        # Start with the full text
        chunks = [text]
        
        # Apply separators in order of preference
        for separator in self.separators:
            new_chunks = []
            for chunk in chunks:
                if len(chunk) <= self.chunk_size:
                    new_chunks.append(chunk)
                else:
                    # Split by separator
                    parts = chunk.split(separator)
                    current_chunk = ""
                    
                    for part in parts:
                        # If adding this part would exceed chunk size
                        if len(current_chunk) + len(separator) + len(part) > self.chunk_size:
                            if current_chunk:
                                new_chunks.append(current_chunk.strip())
                                current_chunk = part
                            else:
                                # Part is too large, split it further
                                new_chunks.extend(self._split_large_text(part))
                        else:
                            if current_chunk:
                                current_chunk += separator + part
                            else:
                                current_chunk = part
                    
                    if current_chunk:
                        new_chunks.append(current_chunk.strip())
            
            chunks = new_chunks
        
        return [chunk for chunk in chunks if chunk.strip()]
    
    def _split_large_text(self, text: str) -> List[str]:
        """Split text that's too large for any separator"""
        chunks = []
        start = 0
        
        while start < len(text):
            end = start + self.chunk_size
            chunk = text[start:end]
            
            # Try to break at word boundary
            if end < len(text):
                last_space = chunk.rfind(' ')
                if last_space > start + self.chunk_size // 2:
                    chunk = chunk[:last_space]
                    end = start + last_space
            
            chunks.append(chunk.strip())
            start = end - self.chunk_overlap if end < len(text) else end
        
        return chunks
    
    def _create_chunk(self, content: str, document, chunk_index: int, start_char: int = 0) -> Chunk:
        """Create a chunk object with metadata"""
        return Chunk(
            id=f"{document.id}_chunk_{chunk_index}",
            content=content.strip(),
            source_type=document.source_type,
            source_id=document.id,
            chunk_index=chunk_index,
            metadata={
                **document.metadata,
                "chunk_size": len(content),
                "start_char": start_char,
                "end_char": start_char + len(content)
            },
            start_char=start_char,
            end_char=start_char + len(content)
        )
