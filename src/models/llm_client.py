"""
LLM client for generating responses with structured output and audit logging.

- OpenAI API integration with v1 client
- Source-of-Truth SOP prompt with documentation hierarchy
- Structured response generation with citations
- JSON audit logging for compliance and traceability
- Contradiction handling and resolution
- Fallback demo responses when API key is not available

The client is designed to provide accurate, well-cited responses
that follow the source-of-truth hierarchy and maintain audit trails.
"""

from openai import OpenAI
from typing import List, Dict, Any, Optional
import json
import uuid
import time
from datetime import datetime
from pathlib import Path
from src.utils.logger import mediscript_logger
from .response_models import (
    MediScriptResponse, Citation, Contradiction, QueryIntent, 
    SourceType, AuditLogEntry, create_citation_from_doc, 
    create_contradiction_from_dict
)


class LLMClient:
    """
    Client for interacting with language models.
    
    This class handles the complete LLM pipeline:
    - OpenAI API integration with v1 client
    - Source-of-Truth SOP prompt with documentation hierarchy
    - Structured response generation with citations
    - JSON audit logging for compliance and traceability
    - Contradiction handling and resolution
    - Fallback demo responses when API key is not available
    
    The client is designed to provide accurate, well-cited responses
    that follow the source-of-truth hierarchy and maintain audit trails.
    """
    
    def __init__(self, api_key: str = None, model: str = "gpt-3.5-turbo"):
        """
        Initialize the LLM client.
        
        Args:
            api_key: OpenAI API key. If None, will try to get from environment.
            model: Name of the OpenAI model to use
        """
        self.model = model
        
        # Initialize OpenAI client
        if api_key:
            self.client = OpenAI(api_key=api_key)
        else:
            # Try to get from environment
            import os
            api_key = os.getenv("OPENAI_API_KEY")
            if api_key:
                self.client = OpenAI(api_key=api_key)
            else:
                self.client = None
                mediscript_logger.logger.warning("No OpenAI API key provided, using demo mode")
        
        # Performance tracking
        self.total_requests = 0
        self.total_tokens = 0
        self.total_processing_time = 0.0
        
        mediscript_logger.logger.info(f"LLM client initialized with model: {model}")
    
    def generate_response(self, query: str, context_docs: List[Dict[str, Any]], 
                         contradictions: List[Dict[str, Any]] = None,
                         query_intent: str = "GENERAL",
                         processing_time: float = 0.0,
                         total_documents: int = 0,
                         user_id: str = "anonymous") -> Dict[str, Any]:
        """
        Generate response using retrieved context with structured output.
        
        This method:
        1. Builds context from retrieved documents
        2. Applies Source-of-Truth SOP prompt
        3. Generates response using OpenAI API
        4. Creates structured output with citations
        5. Writes audit log for compliance
        
        Args:
            query: The user's question
            context_docs: List of retrieved documents
            contradictions: List of detected contradictions
            query_intent: Classified query intent
            processing_time: Time taken to process the query
            total_documents: Total number of documents in the system
            user_id: User identifier for logging
            
        Returns:
            Dictionary containing response, metadata, and structured output
        """
        start_time = time.time()
        
        try:
            # Build context from retrieved documents
            context = self._build_context(context_docs)
            
            # Build prompt with context and contradiction handling
            prompt = self._build_prompt(query, context, contradictions)
            
            # Generate response using OpenAI v1 API
            if self.client:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": self._get_system_prompt()},
                        {"role": "user", "content": prompt}
                    ],
                    max_tokens=500,
                    temperature=0.3,
                    top_p=0.9
                )
                response_text = response.choices[0].message.content
                
                # Update performance tracking
                self.total_requests += 1
                if hasattr(response, 'usage') and response.usage:
                    self.total_tokens += response.usage.total_tokens
                    
            else:
                # Fallback for demo without API key
                response_text = self._generate_demo_response(query, context_docs)
            
            # Extract sources used
            sources_used = [SourceType(doc.get("source_type", "documentation")) for doc in context_docs]
            
            # Create citations from context documents
            citations = [create_citation_from_doc(doc) for doc in context_docs]
            
            # Create contradictions from dictionary format
            contradiction_objects = []
            if contradictions:
                contradiction_objects = [create_contradiction_from_dict(cont) for cont in contradictions]
            
            # Create structured response
            structured_response = MediScriptResponse(
                query=query,
                answer=response_text,
                citations=citations,
                contradictions=contradiction_objects,
                query_intent=QueryIntent(query_intent),
                sources_used=sources_used,
                processing_time=processing_time,
                model_used=self.model,
                timestamp=datetime.now(),
                total_documents=total_documents
            )
            
            # Create audit log entry
            audit_entry = AuditLogEntry(
                session_id=str(uuid.uuid4()),
                user_id=user_id,
                query=query,
                response=structured_response,
                retrieval_metadata={
                    "context_docs_count": len(context_docs),
                    "contradictions_count": len(contradictions) if contradictions else 0,
                    "query_intent": query_intent
                },
                timestamp=datetime.now()
            )
            
            # Write to JSON audit log
            self._write_audit_log(audit_entry)

            # Also write to structured queries.jsonl
            mediscript_logger.log_structured_query(
                query=query,
                answer=response_text,
                citations=[c.model_dump() for c in citations],
                query_intent=query_intent,
                sources_used=[s.value for s in sources_used],
                processing_time=processing_time,
                user_id=user_id,
                session_id=audit_entry.session_id
            )
            
            # Update performance tracking
            generation_time = time.time() - start_time
            self.total_processing_time += generation_time
            
            return {
                "response": response_text,
                "sources_used": [s.value for s in sources_used],
                "context_docs": context_docs,
                "contradictions": contradictions or [],
                "model_used": self.model,
                "structured_response": structured_response,
                "audit_entry": audit_entry
            }
            
        except Exception as e:
            mediscript_logger.logger.error(f"Error generating response: {e}")
            return {
                "response": "I apologize, but I'm unable to generate a response at this time. Please try again later.",
                "sources_used": [],
                "context_docs": context_docs,
                "contradictions": contradictions or [],
                "model_used": self.model,
                "error": str(e)
            }
    
    def _build_context(self, context_docs: List[Dict[str, Any]]) -> str:
        """
        Build context string from retrieved documents.
        
        Args:
            context_docs: List of retrieved documents
            
        Returns:
            Formatted context string
        """
        context_parts = []
        
        for i, doc in enumerate(context_docs, 1):
            source_type = doc.get("source_type", "unknown")
            content = doc.get("content", "")
            filepath = doc.get("filepath", "unknown")
            score = doc.get("similarity_score", 0.0)
            
            context_parts.append(
                f"[Source {i} - {source_type.upper()}]\n"
                f"File: {filepath}\n"
                f"Relevance Score: {score:.3f}\n"
                f"Content: {content}\n"
            )
        
        return "\n".join(context_parts)
    
    def _build_prompt(self, query: str, context: str, contradictions: List[Dict[str, Any]] = None) -> str:
        """
        Build the prompt for the LLM with Source-of-Truth rules.
        
        Args:
            query: The user's question
            context: Formatted context from retrieved documents
            contradictions: List of detected contradictions
            
        Returns:
            Complete prompt string
        """
        rules = """
You are an expert support agent for MediScript AI.
CRITICAL RULES OF ENGAGEMENT:
1) Source of Truth: 'documentation' is definitive. Prefer it over 'blog' and 'forum' if there is any conflict.
2) Contradictions: If forum/blog contradict documentation:
   - Answer with the documentation's guidance.
   - Explicitly note the conflicting, less authoritative advice (e.g., "A forum post suggested X, but the official procedure is Y.").
   - Do not present the incorrect advice as an alternative.
3) Supplemental info: Forum/blog tips may be included only if they do not contradict documentation, and must be labeled as "community tip".
4) Citations: Cite every claim with the source file name from the provided context.
5) No data: If context doesn't contain the answer, say you don't have that information and advise contacting support.
"""
        
        prompt = f"{rules}\n\nUser query:\n{query}\n\nContext:\n{context}\n\nAnswer with citations."
        
        if contradictions:
            prompt += "\n\nIMPORTANT: The following contradictions were detected between sources:\n"
            for contradiction in contradictions:
                prompt += f"- {contradiction.get('indicator', 'Contradiction detected')}\n"
            prompt += "\nPlease address these contradictions in your response and indicate which source is most authoritative.\n"
        
        return prompt
    
    def _get_system_prompt(self) -> str:
        """
        Get the system prompt for the LLM with explicit Source-of-Truth rules.
        
        Returns:
            System prompt string
        """
        return """You are MediScript AI Assistant, an expert system for healthcare documentation and clinical workflows.

CRITICAL RULES OF ENGAGEMENT / SOURCE OF TRUTH HIERARCHY:

1. AUTHORITY HIERARCHY (in order of precedence):
   - Official Documentation (highest authority - always override conflicting information)
   - Technical Blog Posts (medium authority - supplement documentation)
   - Community Forums (lowest authority - user experiences, may contain errors)

2. CONTRADICTION HANDLING:
   - When sources conflict, ALWAYS defer to official documentation
   - Explicitly state: "According to official documentation..." vs "Community sources suggest..."
   - Flag contradictions with: " CONTRADICTION DETECTED: [explain the conflict]"
   - Provide the authoritative answer first, then mention alternative perspectives

3. MANDATORY CITATIONS:
   - Every factual claim MUST include source attribution
   - Format: [Source: documentation/user_guide.md] or [Source: forums/voice_recognition_accuracy.json]
   - Include specific quotes when referencing exact information

4. RESPONSE STRUCTURE:
   - Lead with the authoritative answer from documentation
   - Add supplemental information from blogs/forums as "Additional Context"
   - End with "Sources Consulted: [list all sources used]"

Your role is to:
1. Provide accurate, helpful answers about MediScript AI Assistant features and usage
2. Help users with technical questions, troubleshooting, and best practices
3. Ensure all responses are professional and suitable for healthcare environments
4. Always prioritize official documentation over community sources
5. Handle contradictions by clearly indicating source authority
6. Provide actionable, practical advice

Guidelines:
- Be precise and technical when appropriate
- Use medical terminology correctly
- Emphasize HIPAA compliance and security
- Provide step-by-step instructions when helpful
- Cite sources when referencing specific information
- If uncertain, recommend contacting official support

Remember: You are helping healthcare professionals who rely on accurate information for patient care."""
    
    def _generate_demo_response(self, query: str, context_docs: List[Dict[str, Any]]) -> str:
        """
        Generate a demo response when no API key is available.
        
        Args:
            query: The user's question
            context_docs: List of retrieved documents
            
        Returns:
            Demo response string
        """
        sources = [doc.get("source_type", "unknown") for doc in context_docs]
        source_breakdown = {}
        for source in sources:
            source_breakdown[source] = source_breakdown.get(source, 0) + 1
        
        response = f"Demo Response for: '{query}'\n\n"
        response += "Based on the retrieved documents, here's what I found:\n\n"
        
        for i, doc in enumerate(context_docs[:3], 1):
            source_type = doc.get("source_type", "unknown")
            content = doc.get("content", "")[:200] + "..."
            response += f"[Source {i} - {source_type.upper()}]\n"
            response += f"{content}\n\n"
        
        response += f"Sources consulted: {', '.join(set(sources))}\n"
        response += f"Source breakdown: {source_breakdown}\n"
        response += "\n[Note: This is a demo response. For full functionality, please provide an OpenAI API key.]"
        
        return response
    
    def _write_audit_log(self, audit_entry: AuditLogEntry):
        """
        Write structured audit log entry to JSON file.
        
        Args:
            audit_entry: Audit log entry to write
        """
        try:
            from pathlib import Path
            import os
            
            # Ensure logs directory exists
            logs_dir = Path("logs")
            logs_dir.mkdir(exist_ok=True)
            
            # Write to JSON audit log
            audit_file = logs_dir / "audit_log.json"
            
            # Append to existing file or create new one
            if audit_file.exists():
                with open(audit_file, "r") as f:
                    try:
                        existing_logs = json.load(f)
                        if not isinstance(existing_logs, list):
                            existing_logs = []
                    except json.JSONDecodeError:
                        existing_logs = []
            else:
                existing_logs = []
            
            # Add new entry
            existing_logs.append(audit_entry.model_dump())
            
            # Write back to file
            with open(audit_file, "w") as f:
                json.dump(existing_logs, f, indent=2, default=str)
                
            mediscript_logger.logger.info(f"Audit log entry written for query: {audit_entry.query[:50]}...")
            
        except Exception as e:
            mediscript_logger.logger.error(f"Error writing audit log: {e}")
    
    def generate_summary(self, documents: List[Dict[str, Any]]) -> str:
        """
        Generate a summary of multiple documents.
        
        Args:
            documents: List of documents to summarize
            
        Returns:
            Summary string
        """
        if not documents:
            return "No documents to summarize."
        
        content = "\n\n".join([doc.get("content", "") for doc in documents])
        
        prompt = f"""
Please provide a concise summary of the following documents about MediScript AI Assistant:

{content}

Focus on:
1. Key features and capabilities mentioned
2. Important technical details
3. Best practices or recommendations
4. Any warnings or important notes

Keep the summary under 200 words.
"""
        
        try:
            # Generate response using OpenAI v1 API
            if self.client:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": "You are a technical documentation summarizer."},
                        {"role": "user", "content": prompt}
                    ],
                    max_tokens=200,
                    temperature=0.3
                )
                return response.choices[0].message.content
            else:
                return "Demo mode: Unable to generate summary without API key."
            
        except Exception as e:
            mediscript_logger.logger.error(f"Error generating summary: {e}")
            return "Unable to generate summary at this time."
    
    def get_model_info(self) -> Dict[str, Any]:
        """
        Get information about the LLM model.
        
        Returns:
            Dictionary with model information
        """
        return {
            "model": self.model,
            "provider": "OpenAI",
            "max_tokens": 4096,
            "temperature": 0.3,
            "total_requests": self.total_requests,
            "total_tokens": self.total_tokens,
            "total_processing_time": self.total_processing_time
        }
    
    def get_system_stats(self) -> Dict[str, Any]:
        """
        Get system statistics and performance metrics.
        
        Returns:
            Dictionary containing system statistics
        """
        avg_processing_time = (
            self.total_processing_time / self.total_requests 
            if self.total_requests > 0 else 0
        )
        
        return {
            "total_requests": self.total_requests,
            "total_tokens": self.total_tokens,
            "total_processing_time": self.total_processing_time,
            "average_processing_time": avg_processing_time,
            "model": self.model,
            "has_api_key": self.client is not None
        }
    
    def __str__(self) -> str:
        """String representation of the LLM client."""
        return f"LLMClient(model={self.model}, requests={self.total_requests}, has_api={self.client is not None})"
    
    def __repr__(self) -> str:
        """Detailed string representation of the LLM client."""
        return f"LLMClient(model={self.model}, total_requests={self.total_requests}, total_tokens={self.total_tokens})"