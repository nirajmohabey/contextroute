"""
Main retrieval system that coordinates all components of the RAG pipeline.

- Query intent classification using rule-based approach
- Intent-based source weighting for different query types
- Vector search and retrieval from multiple sources
- Cross-encoder reranking for improved relevance
- Contradiction detection between sources

The system is designed to provide intelligent retrieval that adapts
to different types of queries (compliance, troubleshooting, features, general)
by adjusting source weights accordingly.
"""

from typing import List, Dict, Any, Tuple
import numpy as np
import re
from .embedding_model import EmbeddingModel
from .vector_store import VectorStore
from .reranker import Reranker
from src.utils.logger import mediscript_logger

# Intent-based source weighting configuration
# Different query intents favor different sources based on their authority and relevance
INTENT_WEIGHTS = {
    "COMPLIANCE": {
        "documentation": 0.70,  # Favor authoritative docs for compliance questions
        "forums": 0.15,
        "blogs": 0.15
    },
    "TROUBLESHOOTING": {
        "documentation": 0.30,
        "forums": 0.55,  # Favor user experiences for troubleshooting
        "blogs": 0.15
    },
    "FEATURE": {
        "documentation": 0.25,
        "forums": 0.15,
        "blogs": 0.60  # Favor blog posts for new features
    },
    "GENERAL": {
        "documentation": 0.50,
        "forums": 0.30,
        "blogs": 0.20
    }
}


def classify_query_intent(query: str) -> str:
    """
    Classify query intent using rule-based approach.
    
    This function analyzes the user's query to determine what type of information
    they're looking for, which helps the system adjust source weighting accordingly.
    
    Args:
        query: The user's question
        
    Returns:
        Intent category: COMPLIANCE, TROUBLESHOOTING, FEATURE, or GENERAL
    """
    query_lower = query.lower()
    
    # Compliance keywords - favor official documentation
    compliance_keywords = [
        "hipaa", "phi", "compliance", "permissions", "security", "privacy",
        "data protection", "encryption", "audit", "certification", "soc2",
        "gdpr", "ccpa", "regulatory", "legal", "policy"
    ]
    
    # Troubleshooting keywords - favor user experiences from forums
    troubleshooting_keywords = [
        "error", "issue", "not working", "fix", "fails", "headset", "voice",
        "recognition", "troubleshoot", "problem", "bug", "broken", "failed",
        "crash", "slow", "lag", "timeout", "connection"
    ]
    
    # Feature announcement keywords - favor blog posts
    feature_keywords = [
        "what's new", "release", "v3", "version 3", "new feature", "update",
        "upgrade", "latest", "version", "changelog", "roadmap", "beta",
        "preview", "announcement", "launch", "coming soon"
    ]
    
    # Check for compliance intent
    if any(keyword in query_lower for keyword in compliance_keywords):
        return "COMPLIANCE"
    
    # Check for troubleshooting intent
    if any(keyword in query_lower for keyword in troubleshooting_keywords):
        return "TROUBLESHOOTING"
    
    # Check for feature announcement intent
    if any(keyword in query_lower for keyword in feature_keywords):
        return "FEATURE"
    
    # Default to general
    return "GENERAL"


class RetrievalSystem:
    """
    Main retrieval system that coordinates embedding, vector store, and reranking.
    
    This class handles the complete retrieval pipeline:
    - Document embedding and vector storage
    - Query intent classification and source weighting
    - Vector search with intent-based weighting
    - Cross-encoder reranking for improved relevance
    - Contradiction detection between sources
    
    The system is designed to provide intelligent retrieval that adapts
    to different types of queries by adjusting source weights accordingly.
    """
    
    def __init__(self, embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
                 rerank_model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"):
        """
        Initialize the retrieval system with embedding model, vector store, and reranker.
        
        Args:
            embedding_model_name: Name of the sentence transformer model for embeddings
            rerank_model_name: Name of the cross-encoder model for reranking
        """
        # Initialize core components
        self.embedding_model = EmbeddingModel(embedding_model_name)
        self.vector_store = VectorStore(
            dimension=self.embedding_model.get_model_info()["embedding_dimension"]
        )
        self.reranker = Reranker(rerank_model_name)
        
        # Configuration for retrieval parameters
        self.retrieval_config = {
            "top_k": 10,  
            "rerank_top_k": 5,  
            "source_weights": {  
                "documentation": 0.5,
                "forums": 0.3,
                "blogs": 0.2
            }
        }
        
        # Performance tracking
        self.total_queries = 0
        self.total_retrieval_time = 0.0
        
        mediscript_logger.logger.info("Retrieval system initialized")
    
    def add_documents(self, documents: List[Dict[str, Any]]) -> bool:
        """
        Add documents to the vector store for retrieval.
        
        Args:
            documents: List of document dictionaries with content and metadata
            
        Returns:
            True if documents added successfully, False otherwise
        """
        try:
            if not documents:
                mediscript_logger.logger.warning("No documents provided to add")
                return False
            
            # Extract content and metadata
            contents = [doc["content"] for doc in documents]
            metadatas = [{k: v for k, v in doc.items() if k != "content"} for doc in documents]
            
            # Generate embeddings
            embeddings = self.embedding_model.encode_batch(contents)
            
            # Add to vector store
            self.vector_store.add_documents(embeddings, contents, metadatas)
            
            mediscript_logger.logger.info(f"Added {len(documents)} documents to vector store")
            return True
            
        except Exception as e:
            mediscript_logger.logger.error(f"Error adding documents: {e}")
            return False
    
    def search(self, query: str, top_k: int = None, use_reranking: bool = True) -> List[Dict[str, Any]]:
        """
        Search for relevant documents with intent-based weighting.
        
        This method:
        1. Classifies the query intent
        2. Retrieves documents with intent-based source weighting
        3. Optionally reranks results for improved relevance
        
        Args:
            query: The user's question
            top_k: Maximum number of results to return
            use_reranking: Whether to use cross-encoder reranking
            
        Returns:
            List of relevant documents with metadata and scores
        """
        start_time = time.time()
        
        if top_k is None:
            top_k = self.retrieval_config["top_k"]
        
        try:
            # Step 1: Classify query intent and get appropriate weights
            intent = classify_query_intent(query)
            intent_weights = INTENT_WEIGHTS.get(intent, INTENT_WEIGHTS["GENERAL"])
            
            # Log intent classification
            mediscript_logger.logger.info(f"Query intent classified as: {intent}")
            
            # Step 2: Encode query
            query_embedding = self.embedding_model.encode_single(query)
            
            # Step 3: Initial retrieval with intent-based source weighting
            initial_results = self.vector_store.search_with_source_weighting(
                query_embedding, 
                top_k * 2,  # Get more results for reranking
                source_weights=intent_weights
            )
            
            # Log retrieval results
            sources = [doc.get("source_type", "unknown") for doc in initial_results]
            scores = [doc.get("weighted_score", 0.0) for doc in initial_results]
            mediscript_logger.log_retrieval(query, sources, scores)
            
            if not use_reranking:
                return initial_results[:top_k]
            
            # Step 4: Rerank results with intent-based weights
            rerank_top_k = min(self.retrieval_config["rerank_top_k"], len(initial_results))
            reranked_results = self.reranker.rerank_with_source_awareness(
                query, 
                initial_results, 
                rerank_top_k,
                intent_weights
            )
            
            # Update performance tracking
            retrieval_time = time.time() - start_time
            self.total_queries += 1
            self.total_retrieval_time += retrieval_time
            
            return reranked_results
            
        except Exception as e:
            mediscript_logger.logger.error(f"Error in search: {e}")
            return []
    
    def search_by_source(self, query: str, source_type: str, top_k: int = 5) -> List[Dict[str, Any]]:
        """
        Search for documents from a specific source type.
        
        Args:
            query: The user's question
            source_type: Type of source to search (documentation, forums, blogs)
            top_k: Maximum number of results to return
            
        Returns:
            List of relevant documents from the specified source
        """
        try:
            query_embedding = self.embedding_model.encode_single(query)
            results = self.vector_store.search_by_source(query_embedding, source_type, top_k)
            
            mediscript_logger.logger.info(f"Found {len(results)} documents from {source_type}")
            return results
            
        except Exception as e:
            mediscript_logger.logger.error(f"Error searching by source {source_type}: {e}")
            return []
    
    def get_contradictions(self, query: str, documents: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Detect contradictions between different sources.
        
        This method analyzes the retrieved documents to identify potential
        contradictions between official documentation and community sources.
        
        Args:
            query: The user's question
            documents: List of retrieved documents
            
        Returns:
            List of detected contradictions with metadata
        """
        contradictions = []
        
        try:
            # Group documents by source type
            source_groups = {}
            for doc in documents:
                source_type = doc.get("source_type", "unknown")
                if source_type not in source_groups:
                    source_groups[source_type] = []
                source_groups[source_type].append(doc)
            
            # Look for contradictions between documentation and other sources
            if "documentation" in source_groups:
                doc_content = " ".join([doc["content"] for doc in source_groups["documentation"]])
                
                for source_type, docs in source_groups.items():
                    if source_type == "documentation":
                        continue
                    
                    other_content = " ".join([doc["content"] for doc in docs])
                    
                    # Simple contradiction detection based on conflicting keywords
                    contradiction_indicators = [
                        "should", "should not", "must", "must not", "required", "not required",
                        "recommended", "not recommended", "supported", "not supported"
                    ]
                    
                    for indicator in contradiction_indicators:
                        if indicator in doc_content.lower() and indicator in other_content.lower():
                            contradictions.append({
                                "query": query,
                                "indicator": indicator,
                                "documentation": source_groups["documentation"][0] if source_groups["documentation"] else None,
                                "other_source": docs[0] if docs else None,
                                "confidence": 0.7 
                            })
                            break
            
            if contradictions:
                mediscript_logger.logger.info(f"Detected {len(contradictions)} potential contradictions")
            
            return contradictions
            
        except Exception as e:
            mediscript_logger.logger.error(f"Error detecting contradictions: {e}")
            return []
    
    def get_system_stats(self) -> Dict[str, Any]:
        """
        Get system statistics and performance metrics.
        
        Returns:
            Dictionary containing system statistics
        """
        avg_retrieval_time = (
            self.total_retrieval_time / self.total_queries 
            if self.total_queries > 0 else 0
        )
        
        return {
            "total_queries": self.total_queries,
            "total_retrieval_time": self.total_retrieval_time,
            "average_retrieval_time": avg_retrieval_time,
            "vector_store_size": self.vector_store.get_document_count(),
            "embedding_model": self.embedding_model.get_model_info(),
            "reranker_model": self.reranker.get_model_info()
        }
    
    def reset_system(self):
        """Reset the system to initial state."""
        self.vector_store.reset()
        self.total_queries = 0
        self.total_retrieval_time = 0.0
        mediscript_logger.logger.info("Retrieval system reset")
    
    def __str__(self) -> str:
        """String representation of the retrieval system."""
        return f"RetrievalSystem(queries={self.total_queries}, documents={self.vector_store.get_document_count()})"
    
    def __repr__(self) -> str:
        """Detailed string representation of the retrieval system."""
        return f"RetrievalSystem(total_queries={self.total_queries}, total_time={self.total_retrieval_time:.2f}s)"


# Import time module for performance tracking
import time