"""
Configuration settings for MediScript RAG System
"""
import os
from pathlib import Path
from typing import Dict, List

# Project paths
PROJECT_ROOT = Path(__file__).parent
DATA_DIR = PROJECT_ROOT / "data"
LOGS_DIR = PROJECT_ROOT / "logs"
EXAMPLES_DIR = PROJECT_ROOT / "examples"

# Data source paths
DOCUMENTATION_DIR = DATA_DIR / "documentation"
FORUMS_DIR = DATA_DIR / "forums"
BLOGS_DIR = DATA_DIR / "blogs"

# Model configurations
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"
LLM_MODEL = "gpt-3.5-turbo"

# Chunking configurations
CHUNK_CONFIGS = {
    "documentation": {
        "chunk_size": 512,
        "chunk_overlap": 50,
        "separators": ["\n\n", "\n", ".", "!", "?"]
    },
    "forums": {
        "chunk_size": 256,
        "chunk_overlap": 25,
        "separators": ["\n\n", "\n"]
    },
    "blogs": {
        "chunk_size": 400,
        "chunk_overlap": 40,
        "separators": ["\n\n", "\n", ".", "!"]
    }
}

# Retrieval configurations
RETRIEVAL_CONFIG = {
    "top_k": 10,
    "rerank_top_k": 5,
    "source_weights": {
        "documentation": 0.5,  # Highest authority
        "forums": 0.3,         # Medium authority
        "blogs": 0.2           # Lower authority
    }
}

# Logging configuration
LOG_CONFIG = {
    "level": "INFO",
    "format": "{time:YYYY-MM-DD HH:mm:ss} | {level} | {name}:{function}:{line} | {message}",
    "rotation": "1 day",
    "retention": "30 days"
}

# API configuration
API_CONFIG = {
    "host": "0.0.0.0",
    "port": 8000,
    "debug": True
}

# Ensure directories exist
for directory in [DATA_DIR, LOGS_DIR, EXAMPLES_DIR, DOCUMENTATION_DIR, FORUMS_DIR, BLOGS_DIR]:
    directory.mkdir(parents=True, exist_ok=True)
