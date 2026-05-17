"""
Local embedding engine for MemForge.
Provides TF-IDF, Bag-of-Words, and Hash-based embedding generation.
Zero external dependencies - pure Python implementation.
"""

import math
import struct
from typing import List, Dict, Optional, Tuple

from ..core.preprocessor import TextPreprocessor


class EmbeddingEngine:
    """Local embedding engine using TF-IDF vectorization."""

    def __init__(self, vector_dim: int = 256, model: str = "tfidf",
                 normalize: bool = True, stop_words: Optional[List[str]] = None,
                 ngram_range: Tuple[int, int] = (1, 2),
                 max_features: int = 10000):
        self.vector_dim = vector_dim
        self.model = model
        self.normalize = normalize
        self.preprocessor = TextPreprocessor(
            stop_words=stop_words,
            ngram_range=ngram_range,
            max_features=max_features
        )
        self._is_initialized = False

    @property
    def is_initialized(self) -> bool:
        return self._is_initialized

    def initialize(self, documents: Optional[List[str]] = None) -> None:
        """Initialize the embedding engine with sample documents."""
        if documents:
            self.preprocessor.build_vocabulary(documents)
        else:
            # Use default seed vocabulary for zero-shot usage
            default_docs = [
                "authentication middleware jwt token validation",
                "database connection pooling optimization performance",
                "error handling exception logging debugging",
                "api endpoint routing request response",
                "user interface component state management",
                "configuration environment variable deployment",
                "testing unit integration end to end",
                "security encryption authorization access control",
                "caching strategy memory performance optimization",
                "code review refactoring documentation",
                "git version control branch merge conflict",
                "docker container orchestration deployment",
                "microservice architecture communication protocol",
                "machine learning model training inference",
                "data processing pipeline transformation",
            ]
            self.preprocessor.build_vocabulary(default_docs)
        self._is_initialized = True

    def embed(self, text: str) -> List[float]:
        """Generate embedding vector for text."""
        if not self._is_initialized:
            self.initialize()

        if self.model == "tfidf":
            return self._tfidf_embed(text)
        elif self.model == "bow":
            return self._bow_embed(text)
        elif self.model == "hash":
            return self._hash_embed(text)
        else:
            raise ValueError(f"Unknown embedding model: {self.model}")

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for multiple texts."""
        return [self.embed(text) for text in texts]

    def _tfidf_embed(self, text: str) -> List[float]:
        """Generate TF-IDF based embedding vector."""
        vocab = self.preprocessor.get_vocabulary()
        if not vocab:
            return [0.0] * self.vector_dim

        tfidf = self.preprocessor.text_to_tfidf(text)
        vocab_size = len(vocab)

        # Map TF-IDF scores to fixed-dimension vector
        vector = [0.0] * self.vector_dim
        for term, score in tfidf.items():
            if term in vocab:
                idx = vocab[term]
                # Use modulo to map to fixed dimension
                pos = idx % self.vector_dim
                vector[pos] += score

        if self.normalize:
            vector = self._normalize_vector(vector)

        return vector

    def _bow_embed(self, text: str) -> List[float]:
        """Generate Bag-of-Words based embedding vector."""
        vocab = self.preprocessor.get_vocabulary()
        if not vocab:
            return [0.0] * self.vector_dim

        bow = self.preprocessor.text_to_bow(text)
        total = sum(bow.values()) if bow else 1

        vector = [0.0] * self.vector_dim
        for term, count in bow.items():
            if term in vocab:
                idx = vocab[term]
                pos = idx % self.vector_dim
                vector[pos] += count / total

        if self.normalize:
            vector = self._normalize_vector(vector)

        return vector

    def _hash_embed(self, text: str) -> List[float]:
        """Generate hash-based embedding vector (no vocabulary needed)."""
        tokens = self.preprocessor.tokenize(text)
        ngrams = self.preprocessor.generate_ngrams(tokens)

        vector = [0.0] * self.vector_dim
        for ng in ngrams:
            # Use hash to deterministically map to vector positions
            h = hash(ng)
            pos = abs(h) % self.vector_dim
            sign = 1.0 if h >= 0 else -1.0
            vector[pos] += sign

        if self.normalize:
            vector = self._normalize_vector(vector)

        return vector

    @staticmethod
    def _normalize_vector(vector: List[float]) -> List[float]:
        """L2-normalize a vector."""
        magnitude = math.sqrt(sum(x * x for x in vector))
        if magnitude > 0:
            return [x / magnitude for x in vector]
        return vector

    @staticmethod
    def cosine_similarity(a: List[float], b: List[float]) -> float:
        """Compute cosine similarity between two vectors."""
        if len(a) != len(b) or not a:
            return 0.0
        dot = sum(x * y for x, y in zip(a, b))
        mag_a = math.sqrt(sum(x * x for x in a))
        mag_b = math.sqrt(sum(x * x for x in b))
        if mag_a == 0 or mag_b == 0:
            return 0.0
        return dot / (mag_a * mag_b)

    @staticmethod
    def euclidean_distance(a: List[float], b: List[float]) -> float:
        """Compute Euclidean distance between two vectors."""
        if len(a) != len(b):
            return float('inf')
        return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))

    @staticmethod
    def vector_to_bytes(vector: List[float]) -> bytes:
        """Serialize a vector to bytes for storage."""
        return struct.pack(f'{len(vector)}f', *vector)

    @staticmethod
    def bytes_to_vector(data: bytes) -> List[float]:
        """Deserialize bytes back to a vector."""
        count = len(data) // 4
        return list(struct.unpack(f'{count}f', data))
