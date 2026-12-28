"""
ContextRoute orchestrator: load, chunk, index, retrieve, optional rerank, generate.
"""
import time
from pathlib import Path
from typing import Any, Dict, List

from config import (
    BLOGS_DIR,
    CHUNK_CONFIGS,
    DOCUMENTATION_DIR,
    FORUMS_DIR,
    RETRIEVAL_CONFIG,
)
from src.chunkers import BlogChunker, DocumentationChunker, ForumChunker
from src.chunkers.base_chunker import Chunk
from src.models import LLMClient
from src.retrieval import RetrievalError, RetrievalSystem
from src.utils import DataLoader, contextroute_logger


def _chunks_to_records(chunks: List[Chunk], source_type: str, file_path: str) -> List[Dict[str, Any]]:
    name = Path(file_path).name if file_path else ""
    records: List[Dict[str, Any]] = []
    for chunk in chunks:
        records.append(
            {
                "id": chunk.id,
                "content": chunk.content,
                "source_type": source_type,
                "source_id": chunk.source_id,
                "metadata": dict(chunk.metadata),
                "chunk_index": chunk.chunk_index,
                "filepath": file_path,
                "source_file": name,
                "chunk_id": f"{source_type}_{name}_{chunk.chunk_index}",
            }
        )
    return records


class ContextRouteRAG:
    """End-to-end RAG pipeline for ContextRoute knowledge sources."""

    def __init__(self, openai_api_key: str = None):
        self.data_loader = DataLoader()
        self.retrieval_system = RetrievalSystem()
        self.llm_client = LLMClient(api_key=openai_api_key)

        self.chunkers = {
            "documentation": DocumentationChunker(CHUNK_CONFIGS["documentation"]),
            "forums": ForumChunker(CHUNK_CONFIGS["forums"]),
            "blogs": BlogChunker(CHUNK_CONFIGS["blogs"]),
        }

        self.is_initialized = False
        self.total_documents = 0
        self.document_counts = {"documentation": 0, "forums": 0, "blogs": 0}
        self.query_count = 0
        self.total_processing_time = 0.0

        contextroute_logger.logger.info("ContextRoute engine initialized")

    def initialize(self) -> bool:
        if self.is_initialized:
            return True
        try:
            contextroute_logger.logger.info("Starting RAG system initialization")
            t0 = time.time()
            documents = self._load_all_documents()
            if not any(documents.values()):
                contextroute_logger.logger.error("No documents loaded")
                return False
            self._process_and_add_documents(documents)
            self.total_documents = sum(self.document_counts.values())
            if not self.total_documents:
                contextroute_logger.logger.error("No source files were indexed")
                return False
            contextroute_logger.logger.info(
                f"RAG system initialized in {time.time() - t0:.2f}s. "
                f"Total source files: {self.total_documents}"
            )
            self.is_initialized = True
            return True
        except Exception as e:
            contextroute_logger.logger.error(f"Failed to initialize RAG system: {e}")
            return False

    def _load_all_documents(self) -> Dict[str, List[Any]]:
        documents: Dict[str, List[Any]] = {}
        try:
            documents["documentation"] = self.data_loader.load_documents(DOCUMENTATION_DIR, "md")
            contextroute_logger.logger.info(
                f"Loaded {len(documents['documentation'])} documentation files"
            )
        except Exception as e:
            contextroute_logger.logger.error(f"Error loading documentation: {e}")
            documents["documentation"] = []

        try:
            documents["forums"] = self.data_loader.load_documents(FORUMS_DIR, "json")
            contextroute_logger.logger.info(f"Loaded {len(documents['forums'])} forum files")
        except Exception as e:
            contextroute_logger.logger.error(f"Error loading forums: {e}")
            documents["forums"] = []

        try:
            documents["blogs"] = self.data_loader.load_documents(BLOGS_DIR, "md")
            contextroute_logger.logger.info(f"Loaded {len(documents['blogs'])} blog files")
        except Exception as e:
            contextroute_logger.logger.error(f"Error loading blogs: {e}")
            documents["blogs"] = []

        return documents

    def _process_and_add_documents(self, documents: Dict[str, List[Any]]) -> None:
        total_chunks = 0
        for source_type, docs in documents.items():
            if not docs:
                continue
            chunker = self.chunkers[source_type]
            for doc in docs:
                try:
                    fp = doc.metadata.get("file_path", "")
                    chunks = chunker.chunk_document(doc)
                    records = _chunks_to_records(chunks, source_type, fp)
                    if records and self.retrieval_system.add_documents(records):
                        self.document_counts[source_type] += 1
                        total_chunks += len(records)
                except Exception as e:
                    contextroute_logger.logger.error(f"Error processing {doc.metadata.get('file_path')}: {e}")
        contextroute_logger.logger.info(f"Indexed {total_chunks} chunks in vector store")

    def query(
        self, question: str, user_id: str = "anonymous", verbose: bool = True, strategy: str = "weighted"
    ) -> Dict[str, Any]:
        start_time = time.time()

        if not self.is_initialized:
            return {
                "response": "System not initialized. Please run initialize() first.",
                "sources_used": [],
                "processing_time": 0.0,
                "error": "retrieval_unavailable",
                "total_documents": self.total_documents,
            }

        try:
            if verbose:
                print(f"Searching for: {question!r}")
            query_intent = self.retrieval_system.classify_query_intent(question)
            retrieved_docs = self.retrieval_system.search(
                question,
                top_k=RETRIEVAL_CONFIG["top_k"],
                use_reranking=None,
                strategy=strategy,
            )

            if not retrieved_docs:
                elapsed = time.time() - start_time
                return {
                    "response": (
                        "I couldn't find any relevant information for your question. "
                        "Try rephrasing or ask about ContextRoute features, integration, or troubleshooting."
                    ),
                    "sources_used": [],
                    "retrieved_documents": [],
                    "contradictions": [],
                    "processing_time": elapsed,
                    "total_documents": self.total_documents,
                    "query_intent": query_intent,
                    "strategy": strategy,
                }

            if verbose:
                print(f"Retrieved {len(retrieved_docs)} chunks for context")
            contradictions = self.retrieval_system.get_contradictions(question, retrieved_docs)
            if verbose and contradictions:
                print(f"Potential contradictions flagged: {len(contradictions)}")

            if verbose:
                print("Generating response...")

            response_data = self.llm_client.generate_response(
                question,
                retrieved_docs,
                contradictions,
                query_intent=query_intent,
                processing_time=0.0,
                total_documents=self.total_documents,
                user_id=user_id,
            )
            if response_data.get("error"):
                raise RuntimeError("Response generation failed")
            processing_time = time.time() - start_time

            contextroute_logger.log_pipeline_trace(
                query=question,
                intent=query_intent,
                retrieved_documents=retrieved_docs,
                answer=response_data["response"],
                latency_seconds=processing_time,
                user_id=user_id,
                model_used=response_data.get("model_used"),
            )

            if verbose:
                print(f"Done in {processing_time:.2f}s")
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
                "strategy": strategy,
            }
        except Exception as e:
            processing_time = time.time() - start_time
            contextroute_logger.logger.error("Query failed ({})", type(e).__name__)
            if isinstance(e, TimeoutError) or isinstance(e.__cause__, TimeoutError):
                code = "timeout"
            elif isinstance(e, RetrievalError):
                code = "retrieval_unavailable"
            else:
                code = "query_failed"
            return {
                "response": (
                    "I encountered an error processing your question. Please try again or contact support."
                ),
                "sources_used": [],
                "retrieved_documents": [],
                "contradictions": [],
                "processing_time": processing_time,
                "error": code,
                "total_documents": self.total_documents,
            }

    def get_system_stats(self) -> Dict[str, Any]:
        avg = self.total_processing_time / self.query_count if self.query_count > 0 else 0.0
        return {
            "total_documents": self.total_documents,
            "document_counts": self.document_counts,
            "query_count": self.query_count,
            "total_processing_time": self.total_processing_time,
            "average_processing_time": avg,
            "is_initialized": self.is_initialized,
        }

    def reset_system(self) -> None:
        self.is_initialized = False
        self.total_documents = 0
        self.document_counts = {"documentation": 0, "forums": 0, "blogs": 0}
        self.query_count = 0
        self.total_processing_time = 0.0
        self.retrieval_system = RetrievalSystem()
        contextroute_logger.logger.info("RAG system reset")

    def __str__(self) -> str:
        return (
            f"ContextRouteRAG(documents={self.total_documents}, queries={self.query_count}, "
            f"initialized={self.is_initialized})"
        )
