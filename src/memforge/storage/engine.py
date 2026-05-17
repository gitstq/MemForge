"""
SQLite-based storage engine for MemForge.
Provides persistent storage for memories, sessions, and graph data.
"""

import os
import json
import time
import sqlite3
from pathlib import Path
from typing import List, Optional, Dict, Any, Tuple

from ..core.models import Memory, MemoryType, MemoryStatus, ImportanceLevel, Session
from ..core.config import StorageConfig
from ..embedding.engine import EmbeddingEngine


class StorageEngine:
    """SQLite-based persistent storage for memories and graph data."""

    def __init__(self, config: StorageConfig):
        self.config = config
        self.db_path = os.path.expanduser(config.db_path)
        self._conn: Optional[sqlite3.Connection] = None

    def initialize(self) -> None:
        """Initialize the database and create tables."""
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row

        # Apply performance settings
        if self.config.wal_mode:
            self._conn.execute(f"PRAGMA journal_mode={self.config.journal_mode}")
        self._conn.execute(f"PRAGMA synchronous={self.config.synchronous}")
        self._conn.execute(f"PRAGMA cache_size={self.config.cache_size}")

        self._create_tables()
        self._create_indexes()

    def _create_tables(self) -> None:
        """Create all database tables."""
        cursor = self._conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS memories (
                id TEXT PRIMARY KEY,
                content TEXT NOT NULL,
                summary TEXT DEFAULT '',
                memory_type TEXT DEFAULT 'context',
                importance INTEGER DEFAULT 2,
                status TEXT DEFAULT 'active',
                session_id TEXT DEFAULT '',
                agent_id TEXT DEFAULT '',
                tags TEXT DEFAULT '[]',
                metadata TEXT DEFAULT '{}',
                embedding BLOB,
                access_count INTEGER DEFAULT 0,
                confidence REAL DEFAULT 1.0,
                created_at REAL,
                updated_at REAL,
                last_accessed_at REAL,
                expires_at REAL,
                parent_id TEXT,
                children_ids TEXT DEFAULT '[]',
                content_hash TEXT
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                agent_id TEXT DEFAULT '',
                title TEXT DEFAULT '',
                metadata TEXT DEFAULT '{}',
                memory_count INTEGER DEFAULT 0,
                created_at REAL,
                updated_at REAL,
                is_active INTEGER DEFAULT 1
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS graph_nodes (
                id TEXT PRIMARY KEY,
                label TEXT NOT NULL,
                node_type TEXT DEFAULT 'entity',
                properties TEXT DEFAULT '{}',
                memory_ids TEXT DEFAULT '[]',
                created_at REAL
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS graph_edges (
                id TEXT PRIMARY KEY,
                source_id TEXT NOT NULL,
                target_id TEXT NOT NULL,
                relation TEXT DEFAULT 'related_to',
                weight REAL DEFAULT 1.0,
                metadata TEXT DEFAULT '{}',
                created_at REAL,
                FOREIGN KEY (source_id) REFERENCES graph_nodes(id),
                FOREIGN KEY (target_id) REFERENCES graph_nodes(id)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS config (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at REAL
            )
        """)

        self._conn.commit()

    def _create_indexes(self) -> None:
        """Create database indexes for query performance."""
        cursor = self._conn.cursor()
        indexes = [
            "CREATE INDEX IF NOT EXISTS idx_memories_session ON memories(session_id)",
            "CREATE INDEX IF NOT EXISTS idx_memories_agent ON memories(agent_id)",
            "CREATE INDEX IF NOT EXISTS idx_memories_type ON memories(memory_type)",
            "CREATE INDEX IF NOT EXISTS idx_memories_status ON memories(status)",
            "CREATE INDEX IF NOT EXISTS idx_memories_importance ON memories(importance)",
            "CREATE INDEX IF NOT EXISTS idx_memories_created ON memories(created_at)",
            "CREATE INDEX IF NOT EXISTS idx_memories_hash ON memories(content_hash)",
            "CREATE INDEX IF NOT EXISTS idx_memories_accessed ON memories(last_accessed_at)",
            "CREATE INDEX IF NOT EXISTS idx_sessions_agent ON sessions(agent_id)",
            "CREATE INDEX IF NOT EXISTS idx_graph_nodes_label ON graph_nodes(label)",
            "CREATE INDEX IF NOT EXISTS idx_graph_edges_source ON graph_edges(source_id)",
            "CREATE INDEX IF NOT EXISTS idx_graph_edges_target ON graph_edges(target_id)",
            "CREATE INDEX IF NOT EXISTS idx_graph_edges_relation ON graph_edges(relation)",
        ]
        for idx_sql in indexes:
            cursor.execute(idx_sql)
        self._conn.commit()

    # ==================== Memory Operations ====================

    def store_memory(self, memory: Memory, embedding: Optional[List[float]] = None) -> str:
        """Store a memory with optional embedding."""
        from ..core.preprocessor import TextPreprocessor
        content_hash = TextPreprocessor.compute_hash(memory.content)

        # Check for duplicate
        existing = self._conn.execute(
            "SELECT id FROM memories WHERE content_hash = ? AND status != 'merged'",
            (content_hash,)
        ).fetchone()
        if existing:
            return existing['id']

        emb_bytes = None
        if embedding:
            emb_bytes = EmbeddingEngine.vector_to_bytes(embedding)

        now = time.time()
        self._conn.execute("""
            INSERT OR REPLACE INTO memories
            (id, content, summary, memory_type, importance, status, session_id,
             agent_id, tags, metadata, embedding, access_count, confidence,
             created_at, updated_at, last_accessed_at, expires_at, parent_id,
             children_ids, content_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            memory.id, memory.content, memory.summary,
            memory.memory_type.value, memory.importance.value,
            memory.status.value, memory.session_id, memory.agent_id,
            json.dumps(memory.tags), json.dumps(memory.metadata),
            emb_bytes, memory.access_count, memory.confidence,
            memory.created_at, now, now,
            memory.expires_at, memory.parent_id,
            json.dumps(memory.children_ids), content_hash
        ))

        # Update session memory count
        if memory.session_id:
            self._conn.execute("""
                UPDATE sessions SET memory_count = memory_count + 1,
                updated_at = ? WHERE id = ?
            """, (now, memory.session_id))

        self._conn.commit()
        return memory.id

    def get_memory(self, memory_id: str) -> Optional[Memory]:
        """Retrieve a memory by ID."""
        row = self._conn.execute(
            "SELECT * FROM memories WHERE id = ?", (memory_id,)
        ).fetchone()
        if not row:
            return None
        return self._row_to_memory(row)

    def search_memories(self, query_embedding: List[float],
                        limit: int = 10, session_id: Optional[str] = None,
                        memory_type: Optional[str] = None,
                        min_importance: int = 0) -> List[Tuple[Memory, float]]:
        """Search memories by embedding similarity."""
        # Fetch candidate memories
        conditions = ["status = 'active'"]
        params: list = []

        if session_id:
            conditions.append("session_id = ?")
            params.append(session_id)
        if memory_type:
            conditions.append("memory_type = ?")
            params.append(memory_type)
        if min_importance > 0:
            conditions.append("importance >= ?")
            params.append(min_importance)

        where = " AND ".join(conditions)
        rows = self._conn.execute(
            f"SELECT * FROM memories WHERE {where} ORDER BY importance DESC, last_accessed_at DESC",
            params
        ).fetchall()

        # Compute similarities
        results = []
        for row in rows:
            memory = self._row_to_memory(row)
            if row['embedding']:
                stored_emb = EmbeddingEngine.bytes_to_vector(row['embedding'])
                score = EmbeddingEngine.cosine_similarity(query_embedding, stored_emb)
            else:
                score = 0.0
            results.append((memory, score))

        # Sort by score descending
        results.sort(key=lambda x: x[1], reverse=True)
        return results[:limit]

    def fulltext_search(self, query: str, limit: int = 10) -> List[Tuple[Memory, float]]:
        """Full-text search using SQLite FTS-like matching."""
        query_lower = query.lower()
        rows = self._conn.execute("""
            SELECT * FROM memories WHERE status = 'active'
            AND (LOWER(content) LIKE ? OR LOWER(summary) LIKE ? OR LOWER(tags) LIKE ?)
            ORDER BY importance DESC, last_accessed_at DESC
            LIMIT ?
        """, (f"%{query_lower}%", f"%{query_lower}%", f"%{query_lower}%", limit)).fetchall()

        results = []
        for row in rows:
            memory = self._row_to_memory(row)
            # Simple relevance scoring based on match position and count
            content_lower = memory.content.lower()
            score = 0.0
            for term in query_lower.split():
                count = content_lower.count(term)
                pos = content_lower.find(term)
                if count > 0:
                    score += count * (1.0 / (1.0 + pos / max(len(content_lower), 1)))
            results.append((memory, score))

        results.sort(key=lambda x: x[1], reverse=True)
        return results

    def update_memory(self, memory_id: str, updates: Dict[str, Any]) -> bool:
        """Update specific fields of a memory."""
        allowed = {'content', 'summary', 'memory_type', 'importance', 'status',
                   'tags', 'metadata', 'confidence', 'expires_at', 'parent_id',
                   'children_ids'}
        set_clauses = []
        params = []
        for key, value in updates.items():
            if key in allowed:
                if key in ('tags', 'metadata', 'children_ids'):
                    value = json.dumps(value)
                elif key == 'memory_type' and isinstance(value, MemoryType):
                    value = value.value
                elif key == 'importance' and isinstance(value, ImportanceLevel):
                    value = value.value
                elif key == 'status' and isinstance(value, MemoryStatus):
                    value = value.value
                set_clauses.append(f"{key} = ?")
                params.append(value)

        if not set_clauses:
            return False

        set_clauses.append("updated_at = ?")
        params.append(time.time())
        params.append(memory_id)

        cursor = self._conn.execute(
            f"UPDATE memories SET {', '.join(set_clauses)} WHERE id = ?",
            params
        )
        self._conn.commit()
        return cursor.rowcount > 0

    def delete_memory(self, memory_id: str, soft_delete: bool = True) -> bool:
        """Delete a memory (soft or hard)."""
        if soft_delete:
            cursor = self._conn.execute(
                "UPDATE memories SET status = 'archived', updated_at = ? WHERE id = ?",
                (time.time(), memory_id)
            )
        else:
            cursor = self._conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
        self._conn.commit()
        return cursor.rowcount > 0

    def list_memories(self, session_id: Optional[str] = None,
                      memory_type: Optional[str] = None,
                      status: str = "active",
                      limit: int = 50, offset: int = 0) -> List[Memory]:
        """List memories with optional filters."""
        conditions = []
        params = []

        if session_id:
            conditions.append("session_id = ?")
            params.append(session_id)
        if memory_type:
            conditions.append("memory_type = ?")
            params.append(memory_type)
        if status:
            conditions.append("status = ?")
            params.append(status)

        where = " AND ".join(conditions) if conditions else "1=1"
        params.extend([limit, offset])

        rows = self._conn.execute(
            f"SELECT * FROM memories WHERE {where} ORDER BY created_at DESC LIMIT ? OFFSET ?",
            params
        ).fetchall()

        return [self._row_to_memory(row) for row in rows]

    def get_memory_count(self, session_id: Optional[str] = None,
                         status: str = "active") -> int:
        """Get count of memories."""
        conditions = ["status = ?"]
        params = [status]
        if session_id:
            conditions.append("session_id = ?")
            params.append(session_id)
        where = " AND ".join(conditions)
        row = self._conn.execute(f"SELECT COUNT(*) as cnt FROM memories WHERE {where}", params).fetchone()
        return row['cnt']

    # ==================== Session Operations ====================

    def create_session(self, session: Session) -> str:
        """Create a new session."""
        self._conn.execute("""
            INSERT OR REPLACE INTO sessions
            (id, agent_id, title, metadata, memory_count, created_at, updated_at, is_active)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            session.id, session.agent_id, session.title,
            json.dumps(session.metadata), session.memory_count,
            session.created_at, session.updated_at, int(session.is_active)
        ))
        self._conn.commit()
        return session.id

    def get_session(self, session_id: str) -> Optional[Session]:
        """Retrieve a session by ID."""
        row = self._conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if not row:
            return None
        return Session(
            id=row['id'], agent_id=row['agent_id'], title=row['title'],
            metadata=json.loads(row['metadata']), memory_count=row['memory_count'],
            created_at=row['created_at'], updated_at=row['updated_at'],
            is_active=bool(row['is_active'])
        )

    def list_sessions(self, agent_id: Optional[str] = None,
                      active_only: bool = False, limit: int = 50) -> List[Session]:
        """List sessions."""
        conditions = []
        params = []
        if agent_id:
            conditions.append("agent_id = ?")
            params.append(agent_id)
        if active_only:
            conditions.append("is_active = 1")
        where = " AND ".join(conditions) if conditions else "1=1"
        params.append(limit)
        rows = self._conn.execute(
            f"SELECT * FROM sessions WHERE {where} ORDER BY updated_at DESC LIMIT ?",
            params
        ).fetchall()
        return [
            Session(
                id=r['id'], agent_id=r['agent_id'], title=r['title'],
                metadata=json.loads(r['metadata']), memory_count=r['memory_count'],
                created_at=r['created_at'], updated_at=r['updated_at'],
                is_active=bool(r['is_active'])
            ) for r in rows
        ]

    # ==================== Graph Operations ====================

    def add_graph_node(self, node_id: str, label: str, node_type: str = "entity",
                       properties: Optional[Dict] = None,
                       memory_ids: Optional[List[str]] = None) -> str:
        """Add a node to the knowledge graph."""
        now = time.time()
        self._conn.execute("""
            INSERT OR REPLACE INTO graph_nodes (id, label, node_type, properties, memory_ids, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (node_id, label, node_type, json.dumps(properties or {}),
              json.dumps(memory_ids or []), now))
        self._conn.commit()
        return node_id

    def add_graph_edge(self, source_id: str, target_id: str,
                       relation: str = "related_to", weight: float = 1.0,
                       metadata: Optional[Dict] = None) -> str:
        """Add an edge to the knowledge graph."""
        from ..core.models import GraphEdge
        edge_id = GraphEdge().id
        now = time.time()
        self._conn.execute("""
            INSERT OR REPLACE INTO graph_edges
            (id, source_id, target_id, relation, weight, metadata, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (edge_id, source_id, target_id, relation, weight,
              json.dumps(metadata or {}), now))
        self._conn.commit()
        return edge_id

    def get_related_nodes(self, node_id: str, depth: int = 1) -> List[Dict]:
        """Get nodes related to a given node up to specified depth."""
        results = []
        visited = {node_id}
        current_level = [node_id]

        for _ in range(depth):
            next_level = []
            placeholders = ','.join(['?'] * len(current_level))
            edges = self._conn.execute(f"""
                SELECT ge.*, gn.label as target_label, gn.node_type as target_type
                FROM graph_edges ge
                JOIN graph_nodes gn ON ge.target_id = gn.id
                WHERE ge.source_id IN ({placeholders})
            """, current_level).fetchall()

            for edge in edges:
                if edge['target_id'] not in visited:
                    visited.add(edge['target_id'])
                    next_level.append(edge['target_id'])
                    results.append({
                        "node_id": edge['target_id'],
                        "label": edge['target_label'],
                        "node_type": edge['target_type'],
                        "relation": edge['relation'],
                        "weight": edge['weight'],
                    })
            current_level = next_level

        return results

    def get_graph_stats(self) -> Dict[str, int]:
        """Get knowledge graph statistics."""
        nodes = self._conn.execute("SELECT COUNT(*) as cnt FROM graph_nodes").fetchone()
        edges = self._conn.execute("SELECT COUNT(*) as cnt FROM graph_edges").fetchone()
        return {"nodes": nodes['cnt'], "edges": edges['cnt']}

    # ==================== Utility Operations ====================

    def get_stats(self) -> Dict[str, Any]:
        """Get overall storage statistics."""
        total = self._conn.execute("SELECT COUNT(*) as cnt FROM memories").fetchone()
        active = self._conn.execute("SELECT COUNT(*) as cnt FROM memories WHERE status = 'active'").fetchone()
        archived = self._conn.execute("SELECT COUNT(*) as cnt FROM memories WHERE status = 'archived'").fetchone()
        sessions = self._conn.execute("SELECT COUNT(*) as cnt FROM sessions").fetchone()
        graph = self.get_graph_stats()
        avg_conf = self._conn.execute(
            "SELECT AVG(confidence) as avg FROM memories WHERE status = 'active'"
        ).fetchone()
        oldest = self._conn.execute(
            "SELECT MIN(created_at) as val FROM memories"
        ).fetchone()
        newest = self._conn.execute(
            "SELECT MAX(created_at) as val FROM memories"
        ).fetchone()

        db_size = os.path.getsize(self.db_path) if os.path.exists(self.db_path) else 0

        return {
            "total_memories": total['cnt'],
            "active_memories": active['cnt'],
            "archived_memories": archived['cnt'],
            "total_sessions": sessions['cnt'],
            "total_graph_nodes": graph['nodes'],
            "total_graph_edges": graph['edges'],
            "avg_confidence": round(avg_conf['avg'] or 0, 4),
            "storage_size_bytes": db_size,
            "oldest_memory_at": oldest['val'] or 0,
            "newest_memory_at": newest['val'] or 0,
        }

    def vacuum(self) -> None:
        """Vacuum the database to reclaim space."""
        self._conn.execute("VACUUM")

    def close(self) -> None:
        """Close the database connection."""
        if self._conn:
            if self.config.auto_vacuum:
                self._conn.execute("PRAGMA incremental_vacuum")
            self._conn.close()
            self._conn = None

    def _row_to_memory(self, row: sqlite3.Row) -> Memory:
        """Convert a database row to a Memory object."""
        return Memory(
            id=row['id'],
            content=row['content'],
            summary=row['summary'],
            memory_type=MemoryType(row['memory_type']),
            importance=ImportanceLevel(row['importance']),
            status=MemoryStatus(row['status']),
            session_id=row['session_id'],
            agent_id=row['agent_id'],
            tags=json.loads(row['tags']),
            metadata=json.loads(row['metadata']),
            access_count=row['access_count'],
            confidence=row['confidence'],
            created_at=row['created_at'],
            updated_at=row['updated_at'],
            last_accessed_at=row['last_accessed_at'],
            expires_at=row['expires_at'],
            parent_id=row['parent_id'],
            children_ids=json.loads(row['children_ids']),
        )
