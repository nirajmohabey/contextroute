"""
Pydantic response models for structured output and audit logging
"""
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
from datetime import datetime
from enum import Enum

class SourceType(str, Enum):
    """Enum for source types"""
    DOCUMENTATION = "documentation"
    FORUMS = "forums"
    BLOGS = "blogs"

class QueryIntent(str, Enum):
    """Enum for query intents"""
    COMPLIANCE = "COMPLIANCE"
    TROUBLESHOOTING = "TROUBLESHOOTING"
    FEATURE_ANNOUNCEMENT = "FEATURE_ANNOUNCEMENT"
    GENERAL = "GENERAL"

class Citation(BaseModel):
    """Citation model for source attribution"""
    source_file: str = Field(..., description="Name of the source file")
    source_type: SourceType = Field(..., description="Type of source")
    quote: str = Field(..., description="Exact quote from the source")
    relevance_score: float = Field(..., description="Relevance score of the citation")
    chunk_id: Optional[str] = Field(None, description="ID of the document chunk")

class Contradiction(BaseModel):
    """Contradiction model for conflict detection"""
    contradiction_type: str = Field(..., description="Type of contradiction detected")
    query: str = Field(..., description="Original query")
    documentation_source: Optional[Citation] = Field(None, description="Documentation citation")
    conflicting_source: Optional[Citation] = Field(None, description="Conflicting source citation")
    indicator: str = Field(..., description="Keyword or phrase that indicates contradiction")
    confidence: float = Field(..., description="Confidence score for contradiction detection")

class MediScriptResponse(BaseModel):
    """Structured response model for MediScript RAG system"""
    query: str = Field(..., description="Original user query")
    answer: str = Field(..., description="Generated answer")
    citations: List[Citation] = Field(default_factory=list, description="List of citations used")
    contradictions: List[Contradiction] = Field(default_factory=list, description="Detected contradictions")
    query_intent: QueryIntent = Field(..., description="Classified query intent")
    sources_used: List[SourceType] = Field(..., description="Types of sources consulted")
    processing_time: float = Field(..., description="Time taken to process query in seconds")
    model_used: str = Field(..., description="LLM model used for generation")
    timestamp: datetime = Field(default_factory=datetime.now, description="Response timestamp")
    total_documents: int = Field(..., description="Total documents in the system")
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }
        protected_namespaces = ()

class AuditLogEntry(BaseModel):
    """Audit log entry for compliance and traceability"""
    session_id: str = Field(..., description="Unique session identifier")
    user_id: str = Field(..., description="User identifier")
    query: str = Field(..., description="Original user query")
    response: MediScriptResponse = Field(..., description="Structured response")
    retrieval_metadata: Dict[str, Any] = Field(default_factory=dict, description="Retrieval system metadata")
    timestamp: datetime = Field(default_factory=datetime.now, description="Audit log timestamp")
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }

def create_citation_from_doc(doc: Dict[str, Any]) -> Citation:
    """Create a Citation from a document dictionary"""
    return Citation(
        source_file=doc.get("source_file", "unknown"),
        source_type=SourceType(doc.get("source_type", "documentation")),
        quote=doc.get("content", "")[:200] + "..." if len(doc.get("content", "")) > 200 else doc.get("content", ""),
        relevance_score=doc.get("similarity_score", 0.0),
        chunk_id=doc.get("chunk_id")
    )

def create_contradiction_from_dict(contradiction_dict: Dict[str, Any]) -> Contradiction:
    """Create a Contradiction from a dictionary"""
    return Contradiction(
        contradiction_type=contradiction_dict.get("type", "unknown"),
        query=contradiction_dict.get("query", ""),
        documentation_source=create_citation_from_doc(contradiction_dict.get("documentation", {})) if contradiction_dict.get("documentation") else None,
        conflicting_source=create_citation_from_doc(contradiction_dict.get("other_source", {})) if contradiction_dict.get("other_source") else None,
        indicator=contradiction_dict.get("indicator", ""),
        confidence=contradiction_dict.get("confidence", 0.0)
    )
