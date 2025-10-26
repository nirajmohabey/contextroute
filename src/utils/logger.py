"""
Logging utilities for MediScript RAG System
"""
import sys
import json
from datetime import datetime
from pathlib import Path
from loguru import logger
from config import LOGS_DIR, LOG_CONFIG

class MediScriptLogger:
    """Centralized logging system for the RAG application"""
    
    def __init__(self):
        self.setup_logging()
    
    def setup_logging(self):
        """Configure loguru logger with file and console outputs"""
        # Remove default handler
        logger.remove()
        
        # Console logging
        logger.add(
            sys.stdout,
            level=LOG_CONFIG["level"],
            format=LOG_CONFIG["format"],
            colorize=True
        )
        
        # File logging for general logs
        logger.add(
            LOGS_DIR / "mediscript.log",
            level=LOG_CONFIG["level"],
            format=LOG_CONFIG["format"],
            rotation=LOG_CONFIG["rotation"],
            retention=LOG_CONFIG["retention"]
        )
        
        # Separate file for query logs (for audit trail)
        logger.add(
            LOGS_DIR / "queries.log",
            level="INFO",
            format=LOG_CONFIG["format"],
            rotation=LOG_CONFIG["rotation"],
            retention=LOG_CONFIG["retention"],
            filter=lambda record: "QUERY" in record["extra"]
        )
        
        # Separate file for retrieval logs
        logger.add(
            LOGS_DIR / "retrieval.log",
            level="INFO",
            format=LOG_CONFIG["format"],
            rotation=LOG_CONFIG["rotation"],
            retention=LOG_CONFIG["retention"],
            filter=lambda record: "RETRIEVAL" in record["extra"]
        )
    
    def log_query(self, query: str, user_id: str = "anonymous"):
        """Log user queries for audit trail"""
        logger.bind(QUERY=True).info(f"User {user_id} asked: {query}")
    
    def log_retrieval(self, query: str, sources: list, scores: list):
        """Log retrieval results for analysis"""
        source_info = ", ".join([f"{s}({score:.3f})" for s, score in zip(sources, scores)])
        logger.bind(RETRIEVAL=True).info(f"Retrieved for '{query}': {source_info}")
    
    def log_contradiction(self, query: str, contradiction_details: dict):
        """Log detected contradictions for analysis"""
        logger.warning(f"Contradiction detected for '{query}': {contradiction_details}")
    
    def log_response(self, query: str, response: str, sources_used: list, processing_time: float):
        """Log final response generation"""
        logger.info(f"Response generated in {processing_time:.2f}s using sources: {sources_used}")
    
    def log_structured_query(self, query: str, answer: str, citations: list, 
                           query_intent: str, sources_used: list, processing_time: float,
                           user_id: str = "anonymous", session_id: str = None):
        """Log structured query response to JSON audit log"""
        if session_id is None:
            import uuid
            session_id = str(uuid.uuid4())
        
        # Create structured log entry
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "session_id": session_id,
            "user_id": user_id,
            "query": query,
            "answer": answer,
            "citations": citations,
            "query_intent": query_intent,
            "sources_used": sources_used,
            "processing_time": processing_time
        }
        
        # Write to JSON audit log
        audit_file = LOGS_DIR / "queries.jsonl"
        with open(audit_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(log_entry, ensure_ascii=False) + "\n")
        
        # Also log to regular queries.log for compatibility
        logger.bind(QUERY=True).info(f"Structured query logged for user {user_id}: {query[:50]}...")

# Global logger instance
mediscript_logger = MediScriptLogger()
