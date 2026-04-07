"""
Embedding model for document and query encoding.
"""
from typing import List, Union

import numpy as np
import torch
from sentence_transformers import SentenceTransformer


class EmbeddingModel:
    """Handles text embeddings for retrieval."""

    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2"):
        self.model_name = model_name
        self.model = SentenceTransformer(model_name)
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.model.to(self.device)

    def encode_batch(self, texts: List[str]) -> np.ndarray:
        """Alias for encode_documents (batch of arbitrary texts)."""
        return self.encode_documents(texts)

    def encode_queries(self, queries: List[str]) -> np.ndarray:
        if not queries:
            return np.array([])
        if isinstance(queries, str):
            queries = [queries]
        embeddings = self.model.encode(
            queries,
            convert_to_tensor=True,
            show_progress_bar=False,
        )
        return embeddings.cpu().numpy()

    def encode_documents(self, documents: List[str]) -> np.ndarray:
        if not documents:
            return np.array([])
        embeddings = self.model.encode(
            documents,
            convert_to_tensor=True,
            show_progress_bar=False,
        )
        return embeddings.cpu().numpy()

    def encode_single(self, text: str) -> np.ndarray:
        embedding = self.model.encode(
            [text],
            convert_to_tensor=True,
            show_progress_bar=False,
        )
        return embedding.cpu().numpy()[0]

    def similarity(
        self, query_embedding: np.ndarray, doc_embeddings: np.ndarray
    ) -> np.ndarray:
        if len(query_embedding.shape) == 1:
            query_embedding = query_embedding.reshape(1, -1)
        query_norm = query_embedding / np.linalg.norm(query_embedding, axis=1, keepdims=True)
        doc_norm = doc_embeddings / np.linalg.norm(doc_embeddings, axis=1, keepdims=True)
        similarity = np.dot(query_norm, doc_norm.T)
        return similarity.flatten()

    def get_model_info(self) -> dict:
        return {
            "model_name": self.model_name,
            "device": self.device,
            "embedding_dimension": self.model.get_sentence_embedding_dimension(),
            "max_sequence_length": self.model.max_seq_length,
        }
