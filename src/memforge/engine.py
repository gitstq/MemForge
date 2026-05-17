"""
MemForge - Main engine class.
Orchestrates all components: storage, embedding, graph, and compression.
"""

import time
import uuid
from typing import List, Dict, Optional, Any, Tuple

from .core.config import MemForgeConfig
from .core.models import (Memory, MemoryType, ImportanceLevel, Session,
                          SearchResult, MemoryStats)
from .storage.engine import StorageEngine
from .embedding.engine import EmbeddingEngine
from .graph.engine import KnowledgeGraph
from .compress.engine import CompressEngine
from .server.http_server import MemForgeServer


class MemForge:
    """Main MemForge engine - Lightweight AI Agent Semantic Memory Engine."""

    def __init__(self, config: Optional[MemForgeConfig] = None):
        self.config = config or MemForgeConfig()
        self.storage = StorageEngine(self.config.storage)
        self.embedding = EmbeddingEngine(
            vector_dim=self.config.embedding.vector_dim,
            model=self.config.embedding.model,
            normalize=self.config.embedding.normalize,
            stop_words=self.config.embedding.stop_words,
            ngram_range=self.config.embedding.ngram_range,
            max_features=self.config.embedding.max_features,
        )
        self.graph = KnowledgeGraph(
            self.storage,
            similarity_threshold=self.config.graph.similarity_threshold
        )
        self.compress = CompressEngine(
            self.storage, self.embedding,
            max_tokens=self.config.compress.max_tokens_per_memory,
            merge_similarity=self.config.compress.merge_similarity,
            compression_threshold=self.config.compress.compression_threshold,
        )
        self._server: Optional[MemForgeServer] = None
        self._initialized = False

    def initialize(self) -> 'MemForge':
        """Initialize all components."""
        self.storage.initialize()
        # Initialize embedding with existing memories
        existing = self.storage.list_memories(limit=100)
        if existing:
            docs = [m.content for m in existing if m.content]
            if docs:
                self.embedding.initialize(docs)
        else:
            self.embedding.initialize()
        self._initialized = True
        return self

    # ==================== Memory Operations ====================

    def remember(self, content: str, memory_type: str = "context",
                 importance: int = 2, session_id: Optional[str] = None,
                 agent_id: Optional[str] = None, tags: Optional[List[str]] = None,
                 metadata: Optional[Dict] = None, use_graph: bool = True) -> str:
        """Store a new memory.

        Args:
            content: The memory content to store.
            memory_type: Type of memory (fact, preference, context, decision, error, skill, summary).
            importance: Importance level (1=low, 2=medium, 3=high, 4=critical).
            session_id: Optional session ID to associate with.
            agent_id: Optional agent ID.
            tags: Optional list of tags.
            metadata: Optional metadata dictionary.
            use_graph: Whether to process with knowledge graph.

        Returns:
            The ID of the stored memory.
        """
        if not self._initialized:
            self.initialize()

        memory = Memory(
            content=content,
            memory_type=MemoryType(memory_type),
            importance=ImportanceLevel(importance),
            session_id=session_id or self.config.session_id or "",
            agent_id=agent_id or "",
            tags=tags or [],
            metadata=metadata or {},
        )

        # Generate embedding
        embedding = self.embedding.embed(content)
        memory.embedding = embedding

        # Store in database
        memory_id = self.storage.store_memory(memory, embedding)

        # Process with knowledge graph
        if use_graph and self.config.graph.enabled:
            self.graph.process_memory(content, memory_id)

        # Auto-compress if enabled and threshold reached
        if self.config.compress.auto_compress:
            count = self.storage.get_memory_count(session_id=session_id)
            if count >= self.config.compress.compression_threshold:
                if session_id:
                    self.compress.auto_compress_session(session_id)

        return memory_id

    def recall(self, query: str, limit: int = 10,
               session_id: Optional[str] = None,
               memory_type: Optional[str] = None,
               min_importance: int = 0,
               mode: str = "semantic") -> List[SearchResult]:
        """Search and recall memories.

        Args:
            query: Search query text.
            limit: Maximum number of results.
            session_id: Optional session filter.
            memory_type: Optional type filter.
            min_importance: Minimum importance level.
            mode: Search mode - "semantic" (embedding-based) or "fulltext".

        Returns:
            List of SearchResult objects with memories and scores.
        """
        if not self._initialized:
            self.initialize()

        if mode == "fulltext":
            raw_results = self.storage.fulltext_search(query, limit=limit)
            return [SearchResult(memory=m, score=s) for m, s in raw_results]
        else:
            query_embedding = self.embedding.embed(query)
            raw_results = self.storage.search_memories(
                query_embedding, limit=limit,
                session_id=session_id, memory_type=memory_type,
                min_importance=min_importance
            )
            return [SearchResult(memory=m, score=round(s, 4)) for m, s in raw_results]

    def forget(self, memory_id: str, soft: bool = True) -> bool:
        """Delete a memory.

        Args:
            memory_id: ID of the memory to delete.
            soft: If True, archive instead of hard delete.

        Returns:
            True if successful.
        """
        return self.storage.delete_memory(memory_id, soft_delete=soft)

    def get_memory(self, memory_id: str) -> Optional[Memory]:
        """Retrieve a specific memory by ID."""
        return self.storage.get_memory(memory_id)

    def update_memory(self, memory_id: str, **kwargs) -> bool:
        """Update a memory's fields."""
        return self.storage.update_memory(memory_id, kwargs)

    def list_memories(self, session_id: Optional[str] = None,
                      memory_type: Optional[str] = None,
                      limit: int = 50, offset: int = 0) -> List[Memory]:
        """List memories with optional filters."""
        return self.storage.list_memories(
            session_id=session_id, memory_type=memory_type,
            limit=limit, offset=offset
        )

    # ==================== Session Operations ====================

    def create_session(self, agent_id: str = "", title: str = "") -> str:
        """Create a new session."""
        session = Session(agent_id=agent_id, title=title)
        return self.storage.create_session(session)

    def get_session(self, session_id: str) -> Optional[Session]:
        """Retrieve a session."""
        return self.storage.get_session(session_id)

    def list_sessions(self, agent_id: Optional[str] = None) -> List[Session]:
        """List sessions."""
        return self.storage.list_sessions(agent_id=agent_id)

    # ==================== Graph Operations ====================

    def get_related_entities(self, label: str, depth: int = 1) -> List[Dict]:
        """Get entities related to a label."""
        return self.graph.get_related(label, depth)

    def get_entity_context(self, label: str) -> Dict:
        """Get full context for an entity."""
        return self.graph.get_entity_context(label)

    # ==================== Compression ====================

    def compress_session(self, session_id: str) -> Dict:
        """Manually trigger compression for a session."""
        return self.compress.auto_compress_session(session_id)

    def extract_insights(self, session_id: Optional[str] = None,
                         top_k: int = 5) -> List[str]:
        """Extract key insights from memories."""
        memories = self.storage.list_memories(session_id=session_id, limit=100)
        return self.compress.extract_key_insights(memories, top_k=top_k)

    # ==================== Server ====================

    def serve(self, host: Optional[str] = None, port: Optional[int] = None,
              blocking: bool = True) -> None:
        """Start the HTTP API server."""
        if not self._initialized:
            self.initialize()

        config = self.config.server
        if host:
            config.host = host
        if port:
            config.port = port

        self._server = MemForgeServer(
            self.storage, self.embedding, self.graph, self.compress, config
        )
        self._server.start(blocking=blocking)

    # ==================== Stats & Utility ====================

    def stats(self) -> Dict[str, Any]:
        """Get memory store statistics."""
        return self.storage.get_stats()

    def vacuum(self) -> None:
        """Vacuum the database."""
        self.storage.vacuum()

    def close(self) -> None:
        """Close all connections."""
        if self._server:
            self._server.stop()
        self.storage.close()
        self._initialized = False
