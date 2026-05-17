"""
Memory compression engine for MemForge.
Provides memory summarization, merging, and lifecycle management.
"""

import time
import re
from typing import List, Dict, Optional, Tuple
from collections import Counter

from ..core.models import Memory, MemoryType, MemoryStatus, ImportanceLevel
from ..storage.engine import StorageEngine
from ..embedding.engine import EmbeddingEngine
from ..core.preprocessor import TextPreprocessor


class CompressEngine:
    """Memory compression and lifecycle management engine."""

    def __init__(self, storage: StorageEngine, embedding_engine: EmbeddingEngine,
                 max_tokens: int = 500, merge_similarity: float = 0.85,
                 compression_threshold: int = 1000):
        self.storage = storage
        self.embedding_engine = embedding_engine
        self.max_tokens = max_tokens
        self.merge_similarity = merge_similarity
        self.compression_threshold = compression_threshold

    def compress_memory(self, memory: Memory) -> Optional[Memory]:
        """Compress a memory by generating a summary."""
        if len(memory.content) <= self.max_tokens * 4:
            return None  # No compression needed

        summary = self._generate_summary(memory.content)
        if summary and len(summary) < len(memory.content) * 0.5:
            memory.summary = summary
            memory.metadata['compressed'] = True
            memory.metadata['original_length'] = len(memory.content)
            memory.metadata['compressed_length'] = len(summary)
            memory.updated_at = time.time()
            return memory
        return None

    def merge_similar_memories(self, memories: List[Memory]) -> List[Memory]:
        """Merge memories that are highly similar."""
        if len(memories) < 2:
            return memories

        # Compute embeddings for all memories
        embeddings = []
        for m in memories:
            if m.embedding:
                embeddings.append(m.embedding)
            else:
                embeddings.append(self.embedding_engine.embed(m.content))

        # Find similar pairs
        merged_indices: set = set()
        result = []
        merge_groups: List[List[int]] = []

        for i in range(len(memories)):
            if i in merged_indices:
                continue
            group = [i]
            for j in range(i + 1, len(memories)):
                if j in merged_indices:
                    continue
                sim = EmbeddingEngine.cosine_similarity(embeddings[i], embeddings[j])
                if sim >= self.merge_similarity:
                    group.append(j)
                    merged_indices.add(j)
            if len(group) > 1:
                merge_groups.append(group)

        # Process merge groups
        for group in merge_groups:
            group_memories = [memories[i] for i in group]
            merged = self._merge_memory_group(group_memories)
            result.append(merged)
            merged_indices.update(group)

        # Add non-merged memories
        for i, m in enumerate(memories):
            if i not in merged_indices:
                result.append(m)

        return result

    def auto_compress_session(self, session_id: str) -> Dict:
        """Auto-compress all memories in a session."""
        memories = self.storage.list_memories(session_id=session_id, status="active")
        if not memories:
            return {"compressed": 0, "merged": 0, "archived": 0}

        stats = {"compressed": 0, "merged": 0, "archived": 0}

        # Step 1: Compress long memories
        for memory in memories:
            compressed = self.compress_memory(memory)
            if compressed:
                self.storage.update_memory(memory.id, {
                    "summary": compressed.summary,
                    "metadata": compressed.metadata
                })
                stats["compressed"] += 1

        # Step 2: Merge similar memories
        active_memories = self.storage.list_memories(session_id=session_id, status="active")
        merged = self.merge_similar_memories(active_memories)
        if len(merged) < len(active_memories):
            stats["merged"] = len(active_memories) - len(merged)

        # Step 3: Archive low-importance, old memories
        now = time.time()
        for memory in self.storage.list_memories(session_id=session_id, status="active"):
            age_days = (now - memory.created_at) / 86400
            if (memory.importance == ImportanceLevel.LOW and
                    age_days > 30 and memory.access_count < 3):
                self.storage.delete_memory(memory.id, soft_delete=True)
                stats["archived"] += 1

        return stats

    def extract_key_insights(self, memories: List[Memory], top_k: int = 5) -> List[str]:
        """Extract key insights from a set of memories."""
        all_text = " ".join(m.content for m in memories if m.content)
        keywords = TextPreprocessor().extract_keywords(all_text, top_k=top_k * 2)

        insights = []
        for term, score in keywords[:top_k]:
            # Find the most relevant sentence containing this term
            for memory in memories:
                sentences = re.split(r'[.!?]', memory.content)
                for sentence in sentences:
                    if term.lower() in sentence.lower() and len(sentence.strip()) > 20:
                        insights.append(sentence.strip())
                        break
                if len(insights) >= top_k:
                    break
            if len(insights) >= top_k:
                break

        return insights[:top_k]

    def _generate_summary(self, text: str) -> str:
        """Generate a simple extractive summary."""
        sentences = re.split(r'[.!?]', text)
        sentences = [s.strip() for s in sentences if len(s.strip()) > 15]

        if len(sentences) <= 3:
            return text

        # Score sentences by position and keyword density
        preprocessor = TextPreprocessor()
        scored = []
        for i, sentence in enumerate(sentences):
            score = 0.0
            # Position score (first and last sentences are important)
            if i == 0:
                score += 0.3
            elif i == len(sentences) - 1:
                score += 0.2
            # Length score (prefer medium-length sentences)
            word_count = len(sentence.split())
            if 10 <= word_count <= 30:
                score += 0.2
            # Keyword density
            keywords = preprocessor.extract_keywords(sentence, top_k=3)
            score += min(len(keywords) * 0.1, 0.3)
            scored.append((sentence, score))

        # Select top sentences
        scored.sort(key=lambda x: x[1], reverse=True)
        top_sentences = [s for s, _ in scored[:3]]
        top_sentences.sort(key=lambda s: text.index(s) if s in text else 0)

        return ". ".join(top_sentences) + "."

    def _merge_memory_group(self, memories: List[Memory]) -> Memory:
        """Merge a group of similar memories into one."""
        # Keep the most important one as base
        memories.sort(key=lambda m: (m.importance.value, m.access_count), reverse=True)
        base = memories[0]

        # Combine content
        all_content = [m.content for m in memories]
        combined = " | ".join(all_content)
        summary = self._generate_summary(combined)

        # Combine tags
        all_tags = set()
        for m in memories:
            all_tags.update(m.tags)

        # Update base memory
        base.content = summary
        base.summary = summary
        base.tags = list(all_tags)
        base.importance = ImportanceLevel(max(m.importance.value for m in memories))
        base.access_count = sum(m.access_count for m in memories)
        base.confidence = min(m.confidence for m in memories)
        base.metadata['merged_from'] = len(memories)
        base.metadata['merged_ids'] = [m.id for m in memories[1:]]
        base.updated_at = time.time()

        # Archive merged memories
        for m in memories[1:]:
            self.storage.update_memory(m.id, {"status": MemoryStatus.MERGED})
            self.storage.update_memory(base.id, {
                "children_ids": base.children_ids + [m.id]
            })

        return base
