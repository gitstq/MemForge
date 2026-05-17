"""
Example: Basic MemForge Usage
Demonstrates the core API for storing and recalling memories.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from memforge.engine import MemForge
from memforge.core.config import MemForgeConfig

# Create engine with default config
config = MemForgeConfig()
config.storage.db_path = "~/.memforge/example.db"
mf = MemForge(config).initialize()

# Create a session for a coding project
session_id = mf.create_session(agent_id="claude-code", title="My Web Project")

# Store project context memories
mf.remember(
    "Project uses FastAPI for REST API with async support and Pydantic models",
    memory_type="fact", importance=3, session_id=session_id, tags=["backend", "framework"]
)

mf.remember(
    "JWT authentication implemented with python-jose, chosen over jsonwebtoken for Edge compatibility",
    memory_type="decision", importance=4, session_id=session_id, tags=["auth", "security"]
)

mf.remember(
    "Developer prefers dark theme, Vim keybindings, and 4-space indentation",
    memory_type="preference", importance=2, session_id=session_id, tags=["editor", "preference"]
)

mf.remember(
    "Fixed WebSocket memory leak: connections weren't being closed on client disconnect",
    memory_type="error", importance=3, session_id=session_id, tags=["bugfix", "websocket"]
)

# Recall memories using semantic search
print("=== Search: 'authentication' ===")
results = mf.recall("authentication", limit=3, session_id=session_id)
for r in results:
    print(f"  [{r.score:.4f}] {r.memory.content[:80]}")

print("\n=== Search: 'websocket bug' ===")
results = mf.recall("websocket connection bug fix", limit=3, session_id=session_id)
for r in results:
    print(f"  [{r.score:.4f}] {r.memory.content[:80]}")

# Extract insights
print("\n=== Key Insights ===")
insights = mf.extract_insights(session_id=session_id, top_k=3)
for i, insight in enumerate(insights, 1):
    print(f"  [{i}] {insight}")

# Show stats
print("\n=== Statistics ===")
stats = mf.stats()
print(f"  Total memories: {stats['total_memories']}")
print(f"  Graph nodes: {stats['total_graph_nodes']}")
print(f"  Storage: {stats['storage_size_bytes'] / 1024:.1f} KB")

mf.close()
print("\n✅ Example completed!")
