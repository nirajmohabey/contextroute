"""
Reranking model for improving retrieval relevance
"""
import numpy as np
from sentence_transformers import CrossEncoder
from typing import List, Dict, Any, Tuple
import torch

class Reranker:
    """Cross-encoder reranking for improved relevance"""
    
    def __init__(self, model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"):
        self.model_name = model_name
        self.model = CrossEncoder(model_name)
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.model.to(self.device)
    
    def rerank(self, query: str, documents: List[Dict[str, Any]], top_k: int = 5) -> List[Dict[str, Any]]:
        """Rerank documents based on query-document relevance"""
        if not documents:
            return []
        
        # Prepare query-document pairs
        pairs = []
        for doc in documents:
            content = doc.get("content", "")
            pairs.append([query, content])
        
        # Get relevance scores
        scores = self.model.predict(pairs)
        
        # Combine scores with document metadata
        reranked_docs = []
        for doc, score in zip(documents, scores):
            doc_copy = doc.copy()
            doc_copy["rerank_score"] = float(score)
            reranked_docs.append(doc_copy)
        
        # Sort by rerank score
        reranked_docs.sort(key=lambda x: x["rerank_score"], reverse=True)
        
        return reranked_docs[:top_k]
    
    def rerank_with_hybrid_scoring(self, query: str, documents: List[Dict[str, Any]], 
                                 top_k: int = 5, alpha: float = 0.7) -> List[Dict[str, Any]]:
        """Rerank with hybrid scoring combining retrieval and rerank scores"""
        if not documents:
            return []
        
        # Get rerank scores
        reranked_docs = self.rerank(query, documents, len(documents))
        
        # Combine with original retrieval scores
        for doc in reranked_docs:
            original_score = doc.get("similarity_score", 0.0)
            rerank_score = doc.get("rerank_score", 0.0)
            
            # Hybrid score: weighted combination
            hybrid_score = alpha * rerank_score + (1 - alpha) * original_score
            doc["hybrid_score"] = hybrid_score
        
        # Sort by hybrid score
        reranked_docs.sort(key=lambda x: x["hybrid_score"], reverse=True)
        
        return reranked_docs[:top_k]
    
    def rerank_with_source_awareness(self, query: str, documents: List[Dict[str, Any]], 
                                   top_k: int = 5, source_weights: Dict[str, float] = None) -> List[Dict[str, Any]]:
        """Rerank with source type awareness"""
        if not documents:
            return []
        
        # Default source weights
        if source_weights is None:
            source_weights = {
                "documentation": 0.5,
                "forums": 0.3,
                "blogs": 0.2
            }
        
        # Get rerank scores
        reranked_docs = self.rerank(query, documents, len(documents))
        
        # Apply source weighting
        for doc in reranked_docs:
            source_type = doc.get("source_type", "")
            source_weight = source_weights.get(source_type, 0.1)
            
            rerank_score = doc.get("rerank_score", 0.0)
            weighted_score = rerank_score * source_weight
            
            doc["source_aware_score"] = weighted_score
            doc["source_weight"] = source_weight
        
        # Sort by source-aware score
        reranked_docs.sort(key=lambda x: x["source_aware_score"], reverse=True)
        
        return reranked_docs[:top_k]
    
    def get_model_info(self) -> Dict[str, Any]:
        """Get information about the reranking model"""
        return {
            "model_name": self.model_name,
            "device": self.device,
            "model_type": "cross-encoder"
        }
