"""
Pydantic response models for structured output.
"""
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class SourceType(str, Enum):
    DOCUMENTATION = "documentation"
    FORUMS = "forums"
    BLOGS = "blogs"


class QueryIntent(str, Enum):
    COMPLIANCE = "COMPLIANCE"
    TROUBLESHOOTING = "TROUBLESHOOTING"
    FEATURE = "FEATURE"
    GENERAL = "GENERAL"


class Citation(BaseModel):
    source_file: str = Field(..., description="Name of the source file")
    source_type: SourceType = Field(..., description="Type of source")
    quote: str = Field(..., description="Exact quote from the source")
    relevance_score: float = Field(..., description="Relevance score of the citation")
    chunk_id: Optional[str] = Field(None, description="ID of the document chunk")


class Contradiction(BaseModel):
    contradiction_type: str = Field(..., description="Type of contradiction detected")
    query: str = Field(..., description="Original query")
    documentation_source: Optional[Citation] = Field(None, description="Documentation citation")
    conflicting_source: Optional[Citation] = Field(None, description="Conflicting source citation")
    indicator: str = Field(..., description="Keyword or phrase that indicates contradiction")
    confidence: float = Field(..., description="Confidence score for contradiction detection")


class ContextRouteResponse(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    query: str = Field(..., description="Original user query")
    answer: str = Field(..., description="Generated answer")
    citations: List[Citation] = Field(default_factory=list, description="List of citations used")
    contradictions: List[Contradiction] = Field(
        default_factory=list, description="Detected contradictions"
    )
    query_intent: QueryIntent = Field(..., description="Classified query intent")
    sources_used: List[SourceType] = Field(..., description="Types of sources consulted")
    processing_time: float = Field(..., description="Time taken to process query in seconds")
    model_used: str = Field(..., description="Completion model identifier or retrieval-only for passage summaries")
    timestamp: datetime = Field(default_factory=datetime.now, description="Response timestamp")
    total_documents: int = Field(..., description="Total documents in the system")


def create_citation_from_doc(doc: Dict[str, Any]) -> Citation:
    sf = doc.get("source_file") or ""
    if not sf and doc.get("filepath"):
        sf = Path(str(doc["filepath"])).name
    if not sf:
        sf = "unknown"
    content = doc.get("content", "")
    quote = content[:200] + "..." if len(content) > 200 else content
    rel = float(
        doc.get(
            "final_rerank_score",
            doc.get(
                "hybrid_score",
                doc.get("weighted_score", doc.get("similarity_score", 0.0)),
            ),
        )
    )
    st = doc.get("source_type", "documentation")
    try:
        source_type = SourceType(st)
    except ValueError:
        source_type = SourceType.DOCUMENTATION
    return Citation(
        source_file=sf,
        source_type=source_type,
        quote=quote,
        relevance_score=rel,
        chunk_id=doc.get("chunk_id"),
    )


def create_contradiction_from_dict(contradiction_dict: Dict[str, Any]) -> Contradiction:
    doc_a = contradiction_dict.get("documentation")
    doc_b = contradiction_dict.get("other_source")
    return Contradiction(
        contradiction_type=contradiction_dict.get("type", "keyword_overlap"),
        query=contradiction_dict.get("query", ""),
        documentation_source=create_citation_from_doc(doc_a) if isinstance(doc_a, dict) else None,
        conflicting_source=create_citation_from_doc(doc_b) if isinstance(doc_b, dict) else None,
        indicator=contradiction_dict.get("indicator", ""),
        confidence=float(contradiction_dict.get("confidence", 0.0)),
    )
