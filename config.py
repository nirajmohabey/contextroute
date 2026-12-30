"""
Single source of truth for ContextRoute system configuration.
"""
import re
from pathlib import Path
from typing import Dict

PROJECT_ROOT = Path(__file__).parent.resolve()
DATA_DIR = PROJECT_ROOT / "data"
LOGS_DIR = PROJECT_ROOT / "logs"

DOCUMENTATION_DIR = DATA_DIR / "documentation"
FORUMS_DIR = DATA_DIR / "forums"
BLOGS_DIR = DATA_DIR / "blogs"

PIPELINE_TRACE_LOG = LOGS_DIR / "pipeline_trace.jsonl"

# API safety (optional X-Session-ID; rate limit; query timeout). Does not affect retrieval math.
API_MAX_SESSIONS = 100
API_RATE_LIMIT_PER_MINUTE = 30
API_RATE_LIMIT_WINDOW_SECONDS = 60.0
API_RATE_LIMIT_MAX_IPS = 2000
# 0 = no query timeout (wait for completion). Otherwise soft cap in seconds.
API_QUERY_TIMEOUT_SECONDS = 10.0

# BM25: when corpus size exceeds this, score BM25 only on top-N by dense similarity (same Okapi per doc).
# 0 = score all documents (default; identical to previous behavior for typical corpus sizes).
BM25_MAX_DOCUMENTS_SCORED = 0

EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"
LLM_MODEL = "gpt-3.5-turbo"

CHUNK_CONFIGS = {
    "documentation": {
        "chunk_size": 512,
        "chunk_overlap": 50,
        "separators": ["\n\n", "\n", ".", "!", "?"],
    },
    "forums": {
        "chunk_size": 256,
        "chunk_overlap": 25,
        "separators": ["\n\n", "\n"],
    },
    "blogs": {
        "chunk_size": 400,
        "chunk_overlap": 40,
        "separators": ["\n\n", "\n", ".", "!"],
    },
}

RETRIEVAL_CONFIG = {
    "top_k": 10,
    "rerank_top_k": 5,
    # Cross-encoder scores are on a different scale than cosine; normalize per pool (see reranker).
    # Alpha sweep: `python -m evaluation.evaluate --rerank-sweep` -> evaluation/results/rerank_sweep.json
    "rerank_alpha": 0.3,
    "initial_pool_multiplier": 2,
    # When True, cross-encoder reruns on retrieval pool. When False, faster and often better MRR here.
    "use_reranking_default": False,
}

# Dense + BM25 hybrid over all chunks (lexical helps exact terms: HIPAA, Epic, ICD-10, endpoint paths).
HYBRID_RETRIEVAL = {
    "enabled": True,
    "dense_weight": 0.65,
    "bm25_weight": 0.35,
}

INTENT_SOURCE_BOOST: Dict[str, Dict[str, float]] = {
    "COMPLIANCE": {
        "documentation": 0.14,
        "forums": 0.02,
        "blogs": 0.02,
    },
    "TROUBLESHOOTING": {
        "documentation": 0.04,
        "forums": 0.12,
        "blogs": 0.03,
    },
    "FEATURE": {
        "documentation": 0.04,
        "forums": 0.02,
        "blogs": 0.12,
    },
    "GENERAL": {
        "documentation": 0.09,
        "forums": 0.06,
        "blogs": 0.05,
    },
}

SOP_SYSTEM_PROMPT = """You are ContextRoute AI Assistant, an expert system for healthcare documentation and clinical workflows.

CRITICAL RULES OF ENGAGEMENT / SOURCE OF TRUTH HIERARCHY:

1. AUTHORITY HIERARCHY (in order of precedence):
   - Official Documentation (highest authority - always override conflicting information)
   - Technical Blog Posts (medium authority - supplement documentation)
   - Community Forums (lowest authority - user experiences, may contain errors)

2. CONTRADICTION HANDLING:
   - When sources conflict, ALWAYS defer to official documentation
   - Explicitly state: "According to official documentation..." vs "Community sources suggest..."
   - Flag contradictions with: "CONTRADICTION DETECTED: [explain the conflict]"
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
1. Provide accurate, helpful answers about ContextRoute AI Assistant features and usage
2. Help users with technical questions, troubleshooting, and best practices
3. Ensure all responses are professional and suitable for healthcare environments
4. Always prioritize official documentation over community sources
5. Handle contradictions by clearly indicating source authority
6. Provide actionable, practical advice

Guidelines:
- Be precise and technical when appropriate
- Use medical terminology correctly
- Emphasize HIPAA compliance and security when relevant
- Provide step-by-step instructions when helpful
- Cite sources when referencing specific information
- If uncertain, recommend contacting official support

Remember: You are helping healthcare professionals who rely on accurate information for patient care."""

SOP_USER_RULES = """
You are an expert support agent for ContextRoute AI.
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


def classify_query_intent(query: str) -> str:
    """Name the topic of a query from whole words, with common endings such as "fixed" or "errors"."""

    def mentions(keywords):
        words = "|".join(re.escape(keyword) for keyword in keywords)
        return re.search(rf"\b(?:{words})(?:s|es|d|ed|ing|er|ly)?\b", query.lower().replace("\u2019", "'"))

    compliance_keywords = [
        "hipaa", "phi", "compliance", "permissions", "security", "privacy",
        "data protection", "encryption", "audit", "certification", "soc2",
        "gdpr", "ccpa", "regulatory", "legal", "policy", "policies",
    ]

    troubleshooting_keywords = [
        "error", "issue", "not working", "fix", "fails", "headset", "voice",
        "recognition", "troubleshoot", "problem", "bug", "broken", "failed",
        "crash", "slow", "lag", "laggy", "lagging", "timeout", "connection", "sync",
    ]

    feature_keywords = [
        "what's new", "release", "v3", "version 3", "new feature", "update",
        "upgrade", "latest", "version", "changelog", "roadmap", "beta",
        "preview", "announcement", "launch", "coming soon",
    ]

    if mentions(compliance_keywords):
        return "COMPLIANCE"
    if mentions(troubleshooting_keywords):
        return "TROUBLESHOOTING"
    if mentions(feature_keywords):
        return "FEATURE"
    return "GENERAL"


for directory in (
    DATA_DIR,
    LOGS_DIR,
    DOCUMENTATION_DIR,
    FORUMS_DIR,
    BLOGS_DIR,
):
    directory.mkdir(parents=True, exist_ok=True)
