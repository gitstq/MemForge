"""
Memory data models for MemForge.
Defines the core data structures for memories, sessions, and graph entities.
"""

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, List, Dict, Any


class MemoryType(Enum):
    """Types of memories that can be stored."""
    FACT = "fact"           # Factual knowledge
    PREFERENCE = "preference"  # User preferences
    CONTEXT = "context"     # Contextual information
    DECISION = "decision"   # Decisions made
    ERROR = "error"         # Error patterns and solutions
    SKILL = "skill"         # Learned skills and patterns
    SUMMARY = "summary"     # Compressed summaries


class MemoryStatus(Enum):
    """Status of a memory entry."""
    ACTIVE = "active"
    ARCHIVED = "archived"
    EXPIRED = "expired"
    MERGED = "merged"


class ImportanceLevel(Enum):
    """Importance level of a memory."""
    LOW = 1
    MEDIUM = 2
    HIGH = 3
    CRITICAL = 4


@dataclass
class Memory:
    """Core memory data structure."""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    content: str = ""
    summary: str = ""
    memory_type: MemoryType = MemoryType.CONTEXT
    importance: ImportanceLevel = ImportanceLevel.MEDIUM
    status: MemoryStatus = MemoryStatus.ACTIVE
    session_id: str = ""
    agent_id: str = ""
    tags: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    embedding: Optional[List[float]] = None
    access_count: int = 0
    confidence: float = 1.0
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    last_accessed_at: float = field(default_factory=time.time)
    expires_at: Optional[float] = None
    parent_id: Optional[str] = None
    children_ids: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "id": self.id,
            "content": self.content,
            "summary": self.summary,
            "memory_type": self.memory_type.value,
            "importance": self.importance.value,
            "status": self.status.value,
            "session_id": self.session_id,
            "agent_id": self.agent_id,
            "tags": self.tags,
            "metadata": self.metadata,
            "access_count": self.access_count,
            "confidence": self.confidence,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "last_accessed_at": self.last_accessed_at,
            "expires_at": self.expires_at,
            "parent_id": self.parent_id,
            "children_ids": self.children_ids,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> 'Memory':
        """Create from dictionary."""
        memory = cls()
        for key, value in d.items():
            if key == "memory_type" and isinstance(value, str):
                setattr(memory, key, MemoryType(value))
            elif key == "importance" and isinstance(value, int):
                setattr(memory, key, ImportanceLevel(value))
            elif key == "status" and isinstance(value, str):
                setattr(memory, key, MemoryStatus(value))
            else:
                setattr(memory, key, value)
        return memory

    def touch(self) -> None:
        """Update access timestamp and count."""
        self.access_count += 1
        self.last_accessed_at = time.time()
        self.updated_at = time.time()

    def is_expired(self) -> bool:
        """Check if memory has expired."""
        if self.expires_at is None:
            return False
        return time.time() > self.expires_at


@dataclass
class Session:
    """Represents an agent session."""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    agent_id: str = ""
    title: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)
    memory_count: int = 0
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    is_active: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "agent_id": self.agent_id,
            "title": self.title,
            "metadata": self.metadata,
            "memory_count": self.memory_count,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "is_active": self.is_active,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> 'Session':
        session = cls()
        for key, value in d.items():
            setattr(session, key, value)
        return session


@dataclass
class GraphNode:
    """A node in the knowledge graph."""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    label: str = ""
    node_type: str = "entity"
    properties: Dict[str, Any] = field(default_factory=dict)
    memory_ids: List[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "node_type": self.node_type,
            "properties": self.properties,
            "memory_ids": self.memory_ids,
            "created_at": self.created_at,
        }


@dataclass
class GraphEdge:
    """An edge in the knowledge graph."""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    source_id: str = ""
    target_id: str = ""
    relation: str = "related_to"
    weight: float = 1.0
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "source_id": self.source_id,
            "target_id": self.target_id,
            "relation": self.relation,
            "weight": self.weight,
            "metadata": self.metadata,
            "created_at": self.created_at,
        }


@dataclass
class SearchResult:
    """A search result containing a memory and its relevance score."""
    memory: Memory = field(default_factory=Memory)
    score: float = 0.0
    highlights: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "memory": self.memory.to_dict(),
            "score": self.score,
            "highlights": self.highlights,
        }


@dataclass
class MemoryStats:
    """Statistics about the memory store."""
    total_memories: int = 0
    active_memories: int = 0
    archived_memories: int = 0
    total_sessions: int = 0
    total_graph_nodes: int = 0
    total_graph_edges: int = 0
    avg_confidence: float = 0.0
    storage_size_bytes: int = 0
    oldest_memory_at: float = 0.0
    newest_memory_at: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_memories": self.total_memories,
            "active_memories": self.active_memories,
            "archived_memories": self.archived_memories,
            "total_sessions": self.total_sessions,
            "total_graph_nodes": self.total_graph_nodes,
            "total_graph_edges": self.total_graph_edges,
            "avg_confidence": round(self.avg_confidence, 4),
            "storage_size_bytes": self.storage_size_bytes,
            "oldest_memory_at": self.oldest_memory_at,
            "newest_memory_at": self.newest_memory_at,
        }
