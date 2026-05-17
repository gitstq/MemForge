"""
Knowledge graph engine for MemForge.
Provides entity extraction, relationship management, and graph traversal.
"""

import re
import time
import uuid
from typing import List, Dict, Optional, Set, Tuple
from collections import defaultdict

from ..core.models import GraphNode, GraphEdge
from ..storage.engine import StorageEngine
from ..core.preprocessor import TextPreprocessor


class KnowledgeGraph:
    """Lightweight knowledge graph for semantic memory relationships."""

    # Common relation types
    RELATIONS = {
        "related_to": "General relationship",
        "depends_on": "Dependency relationship",
        "part_of": "Hierarchical containment",
        "similar_to": "Similarity relationship",
        "causes": "Causal relationship",
        "solves": "Problem-solution relationship",
        "used_by": "Usage relationship",
        "implements": "Implementation relationship",
        "extends": "Inheritance/extension",
        "conflicts_with": "Conflict relationship",
    }

    def __init__(self, storage: StorageEngine, similarity_threshold: float = 0.3):
        self.storage = storage
        self.similarity_threshold = similarity_threshold
        self._node_cache: Dict[str, GraphNode] = {}
        self._edge_cache: Dict[str, GraphEdge] = {}

    def extract_entities(self, text: str) -> List[str]:
        """Extract entities from text using pattern matching."""
        return TextPreprocessor.extract_entities(text)

    def add_entity(self, label: str, node_type: str = "entity",
                   properties: Optional[Dict] = None,
                   memory_ids: Optional[List[str]] = None) -> str:
        """Add an entity node to the graph."""
        node_id = self._generate_node_id(label, node_type)
        node = GraphNode(
            id=node_id, label=label, node_type=node_type,
            properties=properties or {}, memory_ids=memory_ids or [],
            created_at=time.time()
        )
        self.storage.add_graph_node(
            node_id=node_id, label=label, node_type=node_type,
            properties=properties, memory_ids=memory_ids
        )
        self._node_cache[node_id] = node
        return node_id

    def link_entities(self, source_label: str, target_label: str,
                      relation: str = "related_to", weight: float = 1.0,
                      source_type: str = "entity", target_type: str = "entity") -> str:
        """Link two entities with a relationship."""
        source_id = self._generate_node_id(source_label, source_type)
        target_id = self._generate_node_id(target_label, target_type)

        # Ensure nodes exist
        if source_id not in self._node_cache:
            self.add_entity(source_label, source_type)
        if target_id not in self._node_cache:
            self.add_entity(target_label, target_type)

        edge_id = self.storage.add_graph_edge(
            source_id=source_id, target_id=target_id,
            relation=relation, weight=weight
        )
        return edge_id

    def process_memory(self, content: str, memory_id: str) -> None:
        """Extract entities from memory content and link them."""
        entities = self.extract_entities(content)
        if not entities:
            return

        # Add entities and link to memory
        node_ids = []
        for entity in entities:
            node_id = self.add_entity(entity, memory_ids=[memory_id])
            node_ids.append(node_id)

        # Create relationships between co-occurring entities
        for i in range(len(node_ids)):
            for j in range(i + 1, len(node_ids)):
                self.storage.add_graph_edge(
                    source_id=node_ids[i], target_id=node_ids[j],
                    relation="co_occurs_with", weight=0.5
                )

    def get_related(self, label: str, depth: int = 1) -> List[Dict]:
        """Get entities related to a given entity."""
        node_id = self._generate_node_id(label)
        return self.storage.get_related_nodes(node_id, depth)

    def find_path(self, source_label: str, target_label: str,
                  max_depth: int = 3) -> List[str]:
        """Find a path between two entities using BFS."""
        source_id = self._generate_node_id(source_label)
        target_id = self._generate_node_id(target_label)

        visited = {source_id}
        queue = [(source_id, [source_id])]

        while queue and len(visited) < 1000:
            current, path = queue.pop(0)
            if len(path) > max_depth:
                continue

            related = self.storage.get_related_nodes(current, depth=1)
            for node in related:
                if node['node_id'] == target_id:
                    return path + [target_id]
                if node['node_id'] not in visited:
                    visited.add(node['node_id'])
                    queue.append((node['node_id'], path + [node['node_id']]))

        return []

    def get_entity_context(self, label: str) -> Dict:
        """Get full context for an entity including related entities and memories."""
        node_id = self._generate_node_id(label)
        related = self.storage.get_related_nodes(node_id, depth=2)

        return {
            "entity": label,
            "direct_relations": [r for r in related if r.get('relation') != 'co_occurs_with'],
            "co_occurrences": [r for r in related if r.get('relation') == 'co_occurs_with'],
            "total_connections": len(related),
        }

    def get_stats(self) -> Dict[str, int]:
        """Get graph statistics."""
        return self.storage.get_graph_stats()

    def _generate_node_id(self, label: str, node_type: str = "entity") -> str:
        """Generate a deterministic node ID from label and type."""
        normalized = re.sub(r'\s+', '_', label.lower().strip())
        normalized = re.sub(r'[^a-z0-9_]', '', normalized)[:64]
        return f"{node_type}:{normalized}"
