"""
LLM client: OpenAI when configured; otherwise retrieval-only formatted answers (no chat completion).
"""
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from openai import OpenAI, OpenAIError

from config import LLM_MODEL, SOP_SYSTEM_PROMPT, SOP_USER_RULES
from src.utils.logger import contextroute_logger

from .response_models import (
    ContextRouteResponse,
    QueryIntent,
    SourceType,
    create_citation_from_doc,
    create_contradiction_from_dict,
)


class LLMClient:
    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None):
        self.model = model or LLM_MODEL
        if api_key:
            self.client = OpenAI(api_key=api_key)
        else:
            env_key = os.getenv("OPENAI_API_KEY")
            self.client = OpenAI(api_key=env_key) if env_key else None
            if self.client is None:
                contextroute_logger.logger.warning(
                    "No OpenAI API key provided; using retrieval-only response formatting"
                )
        self.total_requests = 0
        self.total_tokens = 0
        self.total_processing_time = 0.0
        contextroute_logger.logger.info(f"LLM client initialized with model: {self.model}")

    def generate_response(
        self,
        query: str,
        context_docs: List[Dict[str, Any]],
        contradictions: Optional[List[Dict[str, Any]]] = None,
        query_intent: str = "GENERAL",
        processing_time: float = 0.0,
        total_documents: int = 0,
        user_id: str = "anonymous",
    ) -> Dict[str, Any]:
        start_time = time.time()
        contradictions = contradictions or []

        try:
            model_used = "retrieval-only"
            response_text = ""
            if self.client:
                context = self._build_context(context_docs)
                prompt = self._build_prompt(query, context, contradictions)
                try:
                    response = self.client.chat.completions.create(
                        model=self.model,
                        messages=[
                            {"role": "system", "content": SOP_SYSTEM_PROMPT},
                            {"role": "user", "content": prompt},
                        ],
                        max_tokens=500,
                        temperature=0.3,
                        top_p=0.9,
                    )
                except OpenAIError as exc:
                    contextroute_logger.logger.warning(
                        f"Completion failed ({type(exc).__name__}), returning retrieved passages"
                    )
                else:
                    if response.choices:
                        response_text = (response.choices[0].message.content or "").strip()
                    self.total_requests += 1
                    if response.usage:
                        self.total_tokens += response.usage.total_tokens
                    if response_text:
                        model_used = response.model or self.model
            if not response_text:
                response_text = self._generate_retrieval_only_response(query, context_docs)

            sources_used = [
                SourceType(doc.get("source_type", "documentation")) for doc in context_docs
            ]
            citations = [create_citation_from_doc(doc) for doc in context_docs]
            contradiction_objects = [
                create_contradiction_from_dict(c) for c in contradictions
            ]

            try:
                intent_enum = QueryIntent(query_intent)
            except ValueError:
                intent_enum = QueryIntent.GENERAL

            resolved_processing_time = (
                processing_time if processing_time > 0 else (time.time() - start_time)
            )
            structured_response = ContextRouteResponse(
                query=query,
                answer=response_text,
                citations=citations,
                contradictions=contradiction_objects,
                query_intent=intent_enum,
                sources_used=sources_used,
                processing_time=resolved_processing_time,
                model_used=model_used,
                timestamp=datetime.now(),
                total_documents=total_documents,
            )

            self.total_processing_time += time.time() - start_time

            return {
                "response": response_text,
                "sources_used": [s.value for s in sources_used],
                "context_docs": context_docs,
                "contradictions": contradictions,
                "model_used": model_used,
                "structured_response": structured_response,
            }
        except Exception as e:
            contextroute_logger.logger.error(f"Error generating response: {e}")
            return {
                "response": (
                    "I'm unable to generate a response right now. Please try again later."
                ),
                "sources_used": [],
                "context_docs": context_docs,
                "contradictions": contradictions,
                "model_used": "none",
                "error": str(e),
            }

    def _build_context(self, context_docs: List[Dict[str, Any]]) -> str:
        parts = []
        for i, doc in enumerate(context_docs, 1):
            st = doc.get("source_type", "unknown")
            content = doc.get("content", "")
            fp = doc.get("filepath", "unknown")
            score = float(
                doc.get(
                    "final_rerank_score",
                    doc.get(
                        "hybrid_score",
                        doc.get("weighted_score", doc.get("similarity_score", 0.0)),
                    ),
                )
            )
            parts.append(
                f"[Source {i} - {str(st).upper()}]\n"
                f"File: {fp}\n"
                f"Relevance score: {score:.3f}\n"
                f"Content:\n{content}\n"
            )
        return "\n".join(parts)

    def _build_prompt(
        self,
        query: str,
        context: str,
        contradictions: Optional[List[Dict[str, Any]]] = None,
    ) -> str:
        contradictions = contradictions or []
        prompt = (
            f"{SOP_USER_RULES}\n\nUser query:\n{query}\n\nContext:\n{context}\n\n"
            "Answer with citations."
        )
        if contradictions:
            prompt += "\n\nIMPORTANT: Possible contradictions between sources:\n"
            for c in contradictions:
                prompt += f"- {c.get('indicator', 'detected')}\n"
            prompt += (
                "\nAddress these in your answer and state which source is authoritative.\n"
            )
        return prompt

    def _generate_retrieval_only_response(self, query: str, context_docs: List[Dict[str, Any]]) -> str:
        sources = [doc.get("source_type", "unknown") for doc in context_docs]
        lines = [
            f"Retrieved passages for {query!r}\n",
            "Top retrieved passages:\n",
        ]
        for i, doc in enumerate(context_docs[:5], 1):
            fp = doc.get("source_file") or Path(doc.get("filepath", "")).name
            snippet = (doc.get("content") or "")[:280].replace("\n", " ")
            lines.append(f"  {i}. [{doc.get('source_type')}] {fp}: {snippet}...\n")
        lines.append(f"\nSources touched: {', '.join(sorted(set(sources)))}\n")
        lines.append("Set OPENAI_API_KEY for OpenAI chat completion.")
        return "".join(lines)

    def generate_summary(self, documents: List[Dict[str, Any]]) -> str:
        if not documents:
            return "No documents to summarize."
        content = "\n\n".join(d.get("content", "") for d in documents)
        prompt = (
            "Summarize the following ContextRoute-related text in under 200 words:\n\n" + content
        )
        try:
            if self.client:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": "You summarize technical documentation."},
                        {"role": "user", "content": prompt},
                    ],
                    max_tokens=200,
                    temperature=0.3,
                )
                return response.choices[0].message.content
            return "Retrieval-only: no API key for summarization."
        except Exception as e:
            contextroute_logger.logger.error(f"Error generating summary: {e}")
            return "Unable to generate summary at this time."

    def get_model_info(self) -> Dict[str, Any]:
        return {
            "model": self.model,
            "provider": "OpenAI",
            "total_requests": self.total_requests,
            "total_tokens": self.total_tokens,
            "total_processing_time": self.total_processing_time,
        }

    def get_system_stats(self) -> Dict[str, Any]:
        avg = self.total_processing_time / self.total_requests if self.total_requests > 0 else 0.0
        return {
            "total_requests": self.total_requests,
            "total_tokens": self.total_tokens,
            "total_processing_time": self.total_processing_time,
            "average_processing_time": avg,
            "model": self.model,
            "has_api_key": self.client is not None,
        }
