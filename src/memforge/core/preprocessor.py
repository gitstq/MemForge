"""
Text preprocessing utilities for MemForge.
Provides tokenization, normalization, and feature extraction.
"""

import re
import math
import hashlib
from collections import Counter
from typing import List, Dict, Tuple, Optional, Set


class TextPreprocessor:
    """Text preprocessing pipeline for embedding generation."""

    def __init__(self, stop_words: Optional[List[str]] = None,
                 ngram_range: Tuple[int, int] = (1, 2),
                 max_features: int = 10000):
        self.stop_words: Set[str] = set(stop_words or [])
        self.ngram_range = ngram_range
        self.max_features = max_features
        self._vocabulary: Dict[str, int] = {}
        self._idf: Dict[str, float] = {}
        self._doc_count = 0

    def tokenize(self, text: str) -> List[str]:
        """Tokenize text into words."""
        # Normalize whitespace and lowercase
        text = text.lower().strip()
        # Split on non-alphanumeric characters, preserve underscores
        tokens = re.findall(r'[a-z0-9_]+', text)
        # Remove stop words and single chars
        tokens = [t for t in tokens if t not in self.stop_words and len(t) > 1]
        return tokens

    def generate_ngrams(self, tokens: List[str]) -> List[str]:
        """Generate n-grams from tokens."""
        ngrams = []
        min_n, max_n = self.ngram_range
        for n in range(min_n, max_n + 1):
            for i in range(len(tokens) - n + 1):
                ngram = '_'.join(tokens[i:i + n])
                ngrams.append(ngram)
        return ngrams

    def build_vocabulary(self, documents: List[str]) -> None:
        """Build vocabulary and compute IDF from documents."""
        self._doc_count = len(documents)
        doc_freq: Counter = Counter()

        for doc in documents:
            tokens = self.tokenize(doc)
            ngrams = self.generate_ngrams(tokens)
            unique_ngrams = set(ngrams)
            for ng in unique_ngrams:
                doc_freq[ng] += 1

        # Select top features by document frequency
        top_features = doc_freq.most_common(self.max_features)
        self._vocabulary = {word: idx for idx, (word, _) in enumerate(top_features)}

        # Compute IDF: log((1 + n) / (1 + df)) + 1 (smooth IDF)
        for word, df in doc_freq.items():
            if word in self._vocabulary:
                self._idf[word] = math.log((1 + self._doc_count) / (1 + df)) + 1

    def get_vocabulary(self) -> Dict[str, int]:
        """Get current vocabulary."""
        return self._vocabulary

    def get_idf(self) -> Dict[str, float]:
        """Get current IDF values."""
        return self._idf

    def update_vocabulary(self, documents: List[str]) -> None:
        """Incrementally update vocabulary with new documents."""
        self._doc_count += len(documents)
        doc_freq: Counter = Counter()

        for doc in documents:
            tokens = self.tokenize(doc)
            ngrams = self.generate_ngrams(tokens)
            unique_ngrams = set(ngrams)
            for ng in unique_ngrams:
                doc_freq[ng] += 1

        # Add new terms to vocabulary
        max_idx = max(self._vocabulary.values(), default=-1) + 1
        for word, df in doc_freq.items():
            if word not in self._vocabulary and len(self._vocabulary) < self.max_features:
                self._vocabulary[word] = max_idx
                max_idx += 1
            # Update IDF
            if word in self._vocabulary:
                current_df = self._idf.get(word, 0)
                self._idf[word] = math.log((1 + self._doc_count) / (1 + current_df + df)) + 1

    def text_to_bow(self, text: str) -> Dict[str, float]:
        """Convert text to bag-of-words representation."""
        tokens = self.tokenize(text)
        ngrams = self.generate_ngrams(tokens)
        counter = Counter(ngrams)
        return dict(counter)

    def text_to_tfidf(self, text: str) -> Dict[str, float]:
        """Convert text to TF-IDF representation."""
        bow = self.text_to_bow(text)
        if not bow:
            return {}

        # TF: term frequency (normalized)
        total = sum(bow.values())
        tfidf = {}
        for term, count in bow.items():
            tf = count / total if total > 0 else 0
            idf = self._idf.get(term, 1.0)
            tfidf[term] = tf * idf
        return tfidf

    def extract_keywords(self, text: str, top_k: int = 10) -> List[Tuple[str, float]]:
        """Extract top keywords from text using TF-IDF."""
        tfidf = self.text_to_tfidf(text)
        sorted_terms = sorted(tfidf.items(), key=lambda x: x[1], reverse=True)
        return sorted_terms[:top_k]

    @staticmethod
    def compute_hash(text: str) -> str:
        """Compute a deterministic hash for text deduplication."""
        normalized = re.sub(r'\s+', ' ', text.lower().strip())
        return hashlib.sha256(normalized.encode('utf-8')).hexdigest()[:16]

    @staticmethod
    def extract_entities(text: str) -> List[str]:
        """Extract simple entity-like patterns from text.
        Identifies: file paths, class/function names, URLs, quoted strings.
        """
        entities = []
        # File paths
        entities.extend(re.findall(r'[\w./\-]+\.\w{1,5}', text))
        # CamelCase/PascalCase identifiers
        entities.extend(re.findall(r'\b[A-Z][a-z]+(?:[A-Z][a-z]*)+\b', text))
        # snake_case identifiers
        entities.extend(re.findall(r'\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b', text))
        # Quoted strings
        entities.extend(re.findall(r'"([^"]+)"', text))
        entities.extend(re.findall(r"'([^']+)'", text))
        # URLs
        entities.extend(re.findall(r'https?://[^\s]+', text))
        # Deduplicate while preserving order
        seen = set()
        unique = []
        for e in entities:
            if e not in seen and len(e) < 200:
                seen.add(e)
                unique.append(e)
        return unique

    @staticmethod
    def count_tokens(text: str) -> int:
        """Estimate token count (rough approximation: ~4 chars per token)."""
        return max(1, len(text) // 4)

    @staticmethod
    def truncate(text: str, max_tokens: int = 500) -> str:
        """Truncate text to approximately max_tokens."""
        max_chars = max_tokens * 4
        if len(text) <= max_chars:
            return text
        return text[:max_chars].rsplit(' ', 1)[0] + "..."
