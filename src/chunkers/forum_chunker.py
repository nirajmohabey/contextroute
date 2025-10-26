"""
Chunking strategy for forum posts and discussions
"""
from typing import List
from .base_chunker import BaseChunker, Chunk
import json

class ForumChunker(BaseChunker):
    """Chunking strategy optimized for forum discussions"""
    
    def __init__(self, chunk_size: int = 256, chunk_overlap: int = 25):
        super().__init__(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            separators=["\n\n", "\n"]
        )
    
    def chunk_document(self, document) -> List[Chunk]:
        """Chunk forum posts with thread context"""
        chunks = []
        
        # Handle JSON forum posts
        if hasattr(document, 'metadata') and 'thread_id' in document.metadata:
            chunks.extend(self._chunk_json_forum_post(document))
        else:
            # Handle plain text forum posts
            chunks.extend(self._chunk_text_forum_post(document))
        
        return chunks
    
    def _chunk_json_forum_post(self, document) -> List[Chunk]:
        """Chunk structured JSON forum posts"""
        chunks = []
        content = document.content
        
        # Split main post content
        main_chunks = self._split_text(content)
        
        for i, chunk_content in enumerate(main_chunks):
            if chunk_content.strip():
                chunk = self._create_chunk(
                    chunk_content,
                    document,
                    i
                )
                
                # Add forum-specific metadata
                chunk.metadata.update({
                    "post_type": "main_post",
                    "thread_id": document.metadata.get("thread_id", ""),
                    "author": document.metadata.get("author", "Unknown"),
                    "upvotes": document.metadata.get("upvotes", 0),
                    "replies": document.metadata.get("replies", 0)
                })
                
                chunks.append(chunk)
        
        # Add responses as separate chunks if they exist
        if hasattr(document, 'metadata') and 'responses' in document.metadata:
            responses = document.metadata.get('responses', [])
            for response in responses:
                response_chunks = self._split_text(response.get('content', ''))
                
                for j, response_chunk in enumerate(response_chunks):
                    if response_chunk.strip():
                        chunk = self._create_chunk(
                            response_chunk,
                            document,
                            len(chunks) + j
                        )
                        
                        chunk.metadata.update({
                            "post_type": "response",
                            "response_author": response.get('author', 'Unknown'),
                            "response_date": response.get('date', ''),
                            "response_upvotes": response.get('upvotes', 0),
                            "thread_id": document.metadata.get("thread_id", "")
                        })
                        
                        chunks.append(chunk)
        
        return chunks
    
    def _chunk_text_forum_post(self, document) -> List[Chunk]:
        """Chunk plain text forum posts"""
        chunks = []
        content = document.content
        
        # Split by paragraphs or natural breaks
        text_chunks = self._split_text(content)
        
        for i, chunk_content in enumerate(text_chunks):
            if chunk_content.strip():
                chunk = self._create_chunk(
                    chunk_content,
                    document,
                    i
                )
                
                # Add basic forum metadata
                chunk.metadata.update({
                    "post_type": "forum_post",
                    "authority_level": "medium"
                })
                
                chunks.append(chunk)
        
        return chunks
    
    def _split_text(self, text: str) -> List[str]:
        """Override to handle forum-specific splitting"""
        if not text.strip():
            return []
        
        # For forums, we want to preserve conversation flow
        # Split by double newlines first (paragraphs)
        paragraphs = text.split('\n\n')
        chunks = []
        
        for paragraph in paragraphs:
            if len(paragraph) <= self.chunk_size:
                chunks.append(paragraph.strip())
            else:
                # Split long paragraphs by single newlines
                lines = paragraph.split('\n')
                current_chunk = ""
                
                for line in lines:
                    if len(current_chunk) + len(line) + 1 <= self.chunk_size:
                        if current_chunk:
                            current_chunk += '\n' + line
                        else:
                            current_chunk = line
                    else:
                        if current_chunk:
                            chunks.append(current_chunk.strip())
                        current_chunk = line
                
                if current_chunk:
                    chunks.append(current_chunk.strip())
        
        return [chunk for chunk in chunks if chunk.strip()]
