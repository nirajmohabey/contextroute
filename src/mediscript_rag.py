"""
MediScript RAG System

- Document loading and chunking from multiple sources
- Vector search and retrieval with intent-based weighting
- Response generation with LLM integration
- Source attribution and comprehensive logging
- Contradiction detection and resolution

The system is designed to answer questions about MediScript AI Assistant
by retrieving relevant information from documentation, forums, and blogs,
then generating responses with proper citations and source hierarchy.
"""

import time
import os
from typing import List, Dict, Any, Optional
from pathlib import Path

# Import our custom modules
from src.utils import DataLoader, mediscript_logger
from src.chunkers import DocumentationChunker, ForumChunker, BlogChunker
from src.retrieval import RetrievalSystem
from src.models import LLMClient

# Import configuration
from config import (
    DOCUMENTATION_DIR, FORUMS_DIR, BLOGS_DIR,
    CHUNK_CONFIGS, RETRIEVAL_CONFIG
)


class MediScriptRAG:
    """
    Main RAG system for MediScript AI Assistant.
    
    This class coordinates all the components of the RAG pipeline:
    - Data loading from different sources (documentation, forums, blogs)
    - Document chunking with source-specific strategies
    - Vector search and retrieval with intent-based weighting
    - LLM response generation with source-of-truth hierarchy
    - Comprehensive logging and monitoring
    
    The system is designed to provide accurate, well-cited responses
    about MediScript features, troubleshooting, and compliance.
    """
    
    def __init__(self, openai_api_key: str = None):
        """
        Initialize the RAG system with all necessary components.
        
        Args:
            openai_api_key: OpenAI API key for LLM responses. If None,
                           will try to get from environment variables.
        """
        # Initialize core components
        self.data_loader = DataLoader()
        self.retrieval_system = RetrievalSystem()
        self.llm_client = LLMClient(api_key=openai_api_key)
        
        # Initialize chunkers for different source types
        self.chunkers = {
            "documentation": DocumentationChunker(CHUNK_CONFIGS["documentation"]),
            "forums": ForumChunker(CHUNK_CONFIGS["forums"]),
            "blogs": BlogChunker(CHUNK_CONFIGS["blogs"])
        }
        
        # System state
        self.is_initialized = False
        self.total_documents = 0
        self.document_counts = {
            "documentation": 0,
            "forums": 0,
            "blogs": 0
        }
        
        # Performance tracking
        self.query_count = 0
        self.total_processing_time = 0.0
        
        mediscript_logger.logger.info("MediScript RAG system initialized")
    
    def initialize(self) -> bool:
        """
        Initialize the RAG system by loading and processing all documents.
        
        This method:
        1. Loads documents from all three source types
        2. Chunks them using source-specific strategies
        3. Adds them to the vector store
        4. Prepares the system for query processing
        
        Returns:
            True if initialization successful, False otherwise
        """
        try:
            mediscript_logger.logger.info("Starting RAG system initialization")
            start_time = time.time()
            
            # Load documents from all sources
            documents = self._load_all_documents()
            if not documents:
                mediscript_logger.logger.error("No documents loaded")
                return False
            
            # Process and add documents to vector store
            self._process_and_add_documents(documents)
            
            # Calculate total documents
            self.total_documents = sum(self.document_counts.values())
            
            initialization_time = time.time() - start_time
            mediscript_logger.logger.info(
                f"RAG system initialized successfully in {initialization_time:.2f}s. "
                f"Total documents: {self.total_documents}"
            )
            
            self.is_initialized = True
            return True
            
        except Exception as e:
            mediscript_logger.logger.error(f"Failed to initialize RAG system: {e}")
            return False
    
    def _load_all_documents(self) -> Dict[str, List[Dict[str, Any]]]:
        """
        Load documents from all three source types.
        
        Returns:
            Dictionary with documents organized by source type
        """
        documents = {}
        
        # Load documentation files
        try:
            doc_files = self.data_loader.load_documents(DOCUMENTATION_DIR, "md")
            documents["documentation"] = doc_files
            self.document_counts["documentation"] = len(doc_files)
            mediscript_logger.logger.info(f"Loaded {len(doc_files)} documentation files")
        except Exception as e:
            mediscript_logger.logger.error(f"Error loading documentation: {e}")
            documents["documentation"] = []
        
        # Load forum files
        try:
            forum_files = self.data_loader.load_documents(FORUMS_DIR, "json")
            documents["forums"] = forum_files
            self.document_counts["forums"] = len(forum_files)
            mediscript_logger.logger.info(f"Loaded {len(forum_files)} forum files")
        except Exception as e:
            mediscript_logger.logger.error(f"Error loading forums: {e}")
            documents["forums"] = []
        
        # Load blog files
        try:
            blog_files = self.data_loader.load_documents(BLOGS_DIR, "md")
            documents["blogs"] = blog_files
            self.document_counts["blogs"] = len(blog_files)
            mediscript_logger.logger.info(f"Loaded {len(blog_files)} blog files")
        except Exception as e:
            mediscript_logger.logger.error(f"Error loading blogs: {e}")
            documents["blogs"] = []
        
        return documents
    
    def _process_and_add_documents(self, documents: Dict[str, List[Dict[str, Any]]]):
        """
        Process documents using source-specific chunkers and add to vector store.
        
        Args:
            documents: Dictionary with documents organized by source type
        """
        total_chunks = 0
        
        for source_type, docs in documents.items():
            if not docs:
                continue
                
            chunker = self.chunkers[source_type]
            
            for doc in docs:
                try:
                    # Chunk the document
                    chunks = chunker.chunk_document(doc)
                    
                    # Add metadata to each chunk
                    for chunk in chunks:
                        chunk["source_type"] = source_type
                        chunk["filepath"] = doc["filepath"]
                        chunk["chunk_id"] = f"{source_type}_{doc['filepath']}_{chunk.get('chunk_index', 0)}"
                    
                    # Add chunks to vector store
                    self.retrieval_system.add_documents(chunks)
                    total_chunks += len(chunks)
                    
                except Exception as e:
                    mediscript_logger.logger.error(f"Error processing {doc['filepath']}: {e}")
        
        mediscript_logger.logger.info(f"Added {total_chunks} chunks to vector store")
    
    def query(self, question: str, user_id: str = "anonymous") -> Dict[str, Any]:
        """
        Process a user query and return a comprehensive response.
        
        This is the main method that:
        1. Retrieves relevant documents from all sources
        2. Detects any contradictions between sources
        3. Generates a response using the LLM
        4. Logs everything for audit purposes
        
        Args:
            question: The user's question
            user_id: Optional user identifier for logging
            
        Returns:
            Dictionary containing response, sources, metadata, etc.
        """
        start_time = time.time()
        
        # Log the incoming query
        mediscript_logger.log_query(question, user_id)
        
        # Check if system is initialized
        if not self.is_initialized:
            error_msg = "System not initialized. Please run initialize() first."
            return {
                "response": error_msg,
                "sources_used": [],
                "processing_time": 0,
                "error": "System not initialized",
                "total_documents": self.total_documents
            }
        
        try:
            print(f" Searching for: '{question}'")
            
            # Step 1: Retrieve relevant documents from all sources
            retrieved_docs = self.retrieval_system.search(
                question, 
                top_k=RETRIEVAL_CONFIG["top_k"],
                use_reranking=True
            )
            
            if not retrieved_docs:
                return {
                    "response": "I couldn't find any relevant information for your question. Please try rephrasing it or ask about MediScript features, integration, or troubleshooting.",
                    "sources_used": [],
                    "retrieved_documents": [],
                    "contradictions": [],
                    "processing_time": time.time() - start_time,
                    "total_documents": self.total_documents
                }
            
            print(f"📚 Found {len(retrieved_docs)} relevant documents")
            
            # Step 2: Detect contradictions between sources
            contradictions = self.retrieval_system.get_contradictions(question, retrieved_docs)
            if contradictions:
                print(f"⚠️  Found {len(contradictions)} potential contradictions")
            
            # Step 3: Generate response using LLM
            print("🤖 Generating response...")
            
            # Get query intent for structured response
            query_intent = self.retrieval_system.classify_query_intent(question)
            processing_time = time.time() - start_time
            
            response_data = self.llm_client.generate_response(
                question, 
                retrieved_docs, 
                contradictions,
                query_intent=query_intent,
                processing_time=processing_time,
                total_documents=self.total_documents,
                user_id=user_id
            )
            
            # Step 4: Log the response and any contradictions
            mediscript_logger.log_response(
                question,
                response_data["response"],
                response_data["sources_used"],
                processing_time
            )
            
            if contradictions:
                mediscript_logger.log_contradiction(question, contradictions)
            
            print(f"✅ Response generated in {processing_time:.2f}s")
            
            # Update performance tracking
            self.query_count += 1
            self.total_processing_time += processing_time
            
            return {
                "response": response_data["response"],
                "sources_used": response_data["sources_used"],
                "retrieved_documents": retrieved_docs,
                "contradictions": contradictions,
                "processing_time": processing_time,
                "model_used": response_data.get("model_used", "unknown"),
                "total_documents": self.total_documents,
                "query_intent": query_intent,
                "structured_response": response_data.get("structured_response"),
                "audit_entry": response_data.get("audit_entry")
            }
            
        except Exception as e:
            processing_time = time.time() - start_time
            error_msg = f"Error processing query: {e}"
            print(f"❌ {error_msg}")
            mediscript_logger.logger.error(error_msg)
            
            return {
                "response": "I apologize, but I encountered an error processing your question. Please try again or contact support if the issue persists.",
                "sources_used": [],
                "retrieved_documents": [],
                "contradictions": [],
                "processing_time": processing_time,
                "error": str(e),
                "total_documents": self.total_documents
            }
    
    def get_system_stats(self) -> Dict[str, Any]:
        """
        Get system statistics and performance metrics.
        
        Returns:
            Dictionary containing system statistics
        """
        avg_processing_time = (
            self.total_processing_time / self.query_count 
            if self.query_count > 0 else 0
        )
        
        return {
            "total_documents": self.total_documents,
            "document_counts": self.document_counts,
            "query_count": self.query_count,
            "total_processing_time": self.total_processing_time,
            "average_processing_time": avg_processing_time,
            "is_initialized": self.is_initialized
        }
    
    def reset_system(self):
        """Reset the system to initial state."""
        self.is_initialized = False
        self.total_documents = 0
        self.document_counts = {"documentation": 0, "forums": 0, "blogs": 0}
        self.query_count = 0
        self.total_processing_time = 0.0
        
        # Reinitialize retrieval system
        self.retrieval_system = RetrievalSystem()
        
        mediscript_logger.logger.info("RAG system reset")
    
    def __str__(self) -> str:
        """String representation of the RAG system."""
        return f"MediScriptRAG(documents={self.total_documents}, queries={self.query_count}, initialized={self.is_initialized})"
    
    def __repr__(self) -> str:
        """Detailed string representation of the RAG system."""
        return f"MediScriptRAG(total_documents={self.total_documents}, document_counts={self.document_counts}, query_count={self.query_count})"