"""
Example: Using MemForge as a Python library
Demonstrates programmatic usage for AI agent integration.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from memforge.engine import MemForge
from memforge.core.config import MemForgeConfig

# Initialize with custom config
config = MemForgeConfig()
config.storage.db_path = "/tmp/memforge_agent_example.db"
config.embedding.vector_dim = 128
config.graph.enabled = True

mf = MemForge(config).initialize()

# Simulate an AI coding agent workflow
agent_id = "my-coding-agent"
session_id = mf.create_session(agent_id=agent_id, title="API Development Session")

# Agent learns project context
project_context = [
    ("Backend: FastAPI with SQLAlchemy ORM, PostgreSQL database", "fact", 3),
    ("Auth: JWT tokens via python-jose, refresh token rotation enabled", "fact", 3),
    ("Testing: pytest with async support, coverage threshold 80%", "fact", 2),
    ("Deploy: Docker + GitHub Actions CI/CD pipeline", "fact", 2),
]

print("📝 Agent learning project context...")
for content, mtype, imp in project_context:
    mf.remember(content, memory_type=mtype, importance=imp, session_id=session_id)

# Agent encounters and records a decision
mf.remember(
    "Chose Redis for caching instead of Memcached due to pub/sub support needed for real-time features",
    memory_type="decision", importance=3, session_id=session_id, tags=["caching", "redis"]
)

# Agent records a bug fix
mf.remember(
    "Fixed N+1 query in user list endpoint by using SQLAlchemy joinedload for related addresses",
    memory_type="error", importance=3, session_id=session_id, tags=["performance", "sql"]
)

# New session - agent can recall previous context
print("\n🔍 New session - recalling authentication approach...")
results = mf.recall("how is authentication implemented", limit=3)
for r in results:
    print(f"  → [{r.score:.4f}] {r.memory.content}")

print("\n🔍 Recalling caching decision...")
results = mf.recall("caching strategy redis memcached", limit=3)
for r in results:
    print(f"  → [{r.score:.4f}] {r.memory.content}")

print("\n🔍 Recalling database optimization...")
results = mf.recall("N+1 query performance fix", limit=3)
for r in results:
    print(f"  → [{r.score:.4f}] {r.memory.content}")

# Full-text search alternative
print("\n🔍 Full-text search for 'FastAPI'...")
results = mf.recall("FastAPI", limit=3, mode="fulltext")
for r in results:
    print(f"  → [{r.score:.4f}] {r.memory.content}")

# Compress old memories
print("\n🗜️  Compressing session...")
stats = mf.compress_session(session_id)
print(f"  Compressed: {stats['compressed']}, Merged: {stats['merged']}, Archived: {stats['archived']}")

mf.close()
print("\n✅ Agent integration example completed!")
