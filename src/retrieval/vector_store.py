"""
Vector store for document embeddings and retrieval
"""
import numpy as np
import faiss
from typing import List, Dict, Any, Tuple
import pickle
from pathlib import Path
import json

class VectorStore:
    """FAISS-based vector store for document retrieval"""
    
    def __init__(self, dimension: int = 384):
        self.dimension = dimension
        self.index = faiss.IndexFlatIP(dimension)  # Inner product (cosine similarity)
        self.documents = []  # Store document metadata
        self.embeddings = []  # Store embeddings
        self.source_weights = {
            "documentation": 0.5,
            "forums": 0.3,
            "blogs": 0.2
        }
    
    def add_documents(self, chunks: List[Dict[str, Any]], embeddings: np.ndarray):
        """Add document chunks and their embeddings to the store"""
        if len(chunks) != len(embeddings):
            raise ValueError("Number of chunks and embeddings must match")
        
        # Normalize embeddings for cosine similarity
        embeddings = embeddings / np.linalg.norm(embeddings, axis=1, keepdims=True)
        
        # Add to FAISS index
        self.index.add(embeddings.astype('float32'))
        
        # Store metadata
        for chunk in chunks:
            self.documents.append({
                "id": chunk.get("id", ""),
                "content": chunk.get("content", ""),
                "source_type": chunk.get("source_type", ""),
                "source_id": chunk.get("source_id", ""),
                "metadata": chunk.get("metadata", {}),
                "chunk_index": chunk.get("chunk_index", 0)
            })
        
        # Store embeddings for later use
        self.embeddings.extend(embeddings)
    
    def search(self, query_embedding: np.ndarray, top_k: int = 10) -> List[Dict[str, Any]]:
        """Search for similar documents"""
        if self.index.ntotal == 0:
            return []
        
        # Normalize query embedding
        query_embedding = query_embedding / np.linalg.norm(query_embedding)
        query_embedding = query_embedding.reshape(1, -1).astype('float32')
        
        # Search in FAISS index
        scores, indices = self.index.search(query_embedding, min(top_k, self.index.ntotal))
        
        results = []
        for score, idx in zip(scores[0], indices[0]):
            if idx >= 0:  # Valid index
                doc = self.documents[idx].copy()
                doc["similarity_score"] = float(score)
                doc["rank"] = len(results)
                results.append(doc)
        
        return results
    
    def search_with_source_weighting(self, query_embedding: np.ndarray, top_k: int = 10, source_weights: Dict[str, float] = None) -> List[Dict[str, Any]]:
        """Search with source-specific weighting"""
        # Use provided weights or default weights
        weights = source_weights if source_weights else self.source_weights
        
        # Get more results initially to apply weighting
        initial_results = self.search(query_embedding, top_k * 3)
        
        # Apply source weighting
        weighted_results = []
        for result in initial_results:
            source_type = result.get("source_type", "")
            source_weight = weights.get(source_type, 0.1)
            
            # Apply source weight to similarity score
            weighted_score = result["similarity_score"] * source_weight
            
            result["weighted_score"] = weighted_score
            result["source_weight"] = source_weight
            weighted_results.append(result)
        
        # Sort by weighted score and return top_k
        weighted_results.sort(key=lambda x: x["weighted_score"], reverse=True)
        return weighted_results[:top_k]
    
    def get_document_by_id(self, doc_id: str) -> Dict[str, Any]:
        """Get document by ID"""
        for doc in self.documents:
            if doc["id"] == doc_id:
                return doc
        return None
    
    def get_documents_by_source(self, source_type: str) -> List[Dict[str, Any]]:
        """Get all documents from a specific source type"""
        return [doc for doc in self.documents if doc["source_type"] == source_type]
    
    def update_source_weights(self, weights: Dict[str, float]):
        """Update source weights for retrieval"""
        self.source_weights.update(weights)
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get statistics about the vector store"""
        source_counts = {}
        for doc in self.documents:
            source_type = doc.get("source_type", "unknown")
            source_counts[source_type] = source_counts.get(source_type, 0) + 1
        
        return {
            "total_documents": len(self.documents),
            "index_size": self.index.ntotal,
            "dimension": self.dimension,
            "source_counts": source_counts,
            "source_weights": self.source_weights
        }
    
    def save(self, filepath: Path):
        """Save vector store to disk"""
        # Save FAISS index
        faiss.write_index(self.index, str(filepath / "index.faiss"))
        
        # Save documents and metadata
        with open(filepath / "documents.pkl", "wb") as f:
            pickle.dump(self.documents, f)
        
        with open(filepath / "embeddings.pkl", "wb") as f:
            pickle.dump(self.embeddings, f)
        
        # Save configuration
        config = {
            "dimension": self.dimension,
            "source_weights": self.source_weights
        }
        
        with open(filepath / "config.json", "w") as f:
            json.dump(config, f, indent=2)
    
    def load(self, filepath: Path):
        """Load vector store from disk"""
        # Load FAISS index
        self.index = faiss.read_index(str(filepath / "index.faiss"))
        
        # Load documents and metadata
        with open(filepath / "documents.pkl", "rb") as f:
            self.documents = pickle.load(f)
        
        with open(filepath / "embeddings.pkl", "rb") as f:
            self.embeddings = pickle.load(f)
        
        # Load configuration
        with open(filepath / "config.json", "r") as f:
            config = json.load(f)
            self.dimension = config["dimension"]
            self.source_weights = config["source_weights"]
    
    def clear(self):
        """Clear all documents from the store"""
        self.index = faiss.IndexFlatIP(self.dimension)
        self.documents = []
        self.embeddings = []
