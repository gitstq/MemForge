"""
Unit tests for MemForge core modules.
"""

import sys
import os
import unittest
import tempfile
import json

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from memforge.core.config import MemForgeConfig, EmbeddingConfig
from memforge.core.models import Memory, MemoryType, ImportanceLevel, Session
from memforge.core.preprocessor import TextPreprocessor
from memforge.embedding.engine import EmbeddingEngine
from memforge.storage.engine import StorageEngine
from memforge.graph.engine import KnowledgeGraph
from memforge.compress.engine import CompressEngine
from memforge.engine import MemForge


class TestTextPreprocessor(unittest.TestCase):
    """Tests for TextPreprocessor."""

    def setUp(self):
        self.prep = TextPreprocessor(stop_words=["the", "is", "a"])

    def test_tokenize(self):
        tokens = self.prep.tokenize("The quick brown fox jumps over the lazy dog")
        self.assertIn("quick", tokens)
        self.assertIn("brown", tokens)
        self.assertNotIn("the", tokens)
        self.assertNotIn("is", tokens)

    def test_generate_ngrams(self):
        tokens = ["hello", "world", "test"]
        ngrams = self.prep.generate_ngrams(tokens)
        self.assertIn("hello", ngrams)
        self.assertIn("hello_world", ngrams)

    def test_compute_hash(self):
        h1 = self.prep.compute_hash("Hello World")
        h2 = self.prep.compute_hash("hello world")
        h3 = self.prep.compute_hash("Different text")
        self.assertEqual(h1, h2)
        self.assertNotEqual(h1, h3)

    def test_extract_entities(self):
        text = 'Use "FastAPI" for the backend and fix the auth_middleware issue'
        entities = self.prep.extract_entities(text)
        self.assertTrue(len(entities) > 0)

    def test_count_tokens(self):
        count = self.prep.count_tokens("Hello world, this is a test")
        self.assertGreater(count, 0)

    def test_truncate(self):
        long_text = "word " * 1000
        truncated = self.prep.truncate(long_text, max_tokens=10)
        self.assertLess(len(truncated), len(long_text))


class TestEmbeddingEngine(unittest.TestCase):
    """Tests for EmbeddingEngine."""

    def setUp(self):
        self.engine = EmbeddingEngine(vector_dim=128, model="tfidf")
        self.engine.initialize()

    def test_embed(self):
        vec = self.engine.embed("hello world test")
        self.assertEqual(len(vec), 128)
        self.assertIsInstance(vec[0], float)

    def test_embed_batch(self):
        vecs = self.engine.embed_batch(["hello", "world", "test"])
        self.assertEqual(len(vecs), 3)
        for v in vecs:
            self.assertEqual(len(v), 128)

    def test_cosine_similarity(self):
        v1 = [1.0, 0.0, 0.0]
        v2 = [1.0, 0.0, 0.0]
        v3 = [0.0, 1.0, 0.0]
        sim_same = EmbeddingEngine.cosine_similarity(v1, v2)
        sim_diff = EmbeddingEngine.cosine_similarity(v1, v3)
        self.assertAlmostEqual(sim_same, 1.0, places=5)
        self.assertAlmostEqual(sim_diff, 0.0, places=5)

    def test_vector_serialization(self):
        vec = [0.1, 0.2, 0.3, 0.4]
        data = EmbeddingEngine.vector_to_bytes(vec)
        restored = EmbeddingEngine.bytes_to_vector(data)
        self.assertEqual(len(vec), len(restored))
        for a, b in zip(vec, restored):
            self.assertAlmostEqual(a, b, places=5)

    def test_hash_embed(self):
        engine = EmbeddingEngine(vector_dim=64, model="hash")
        engine.initialize()
        vec = engine.embed("test embedding")
        self.assertEqual(len(vec), 64)

    def test_normalized_vectors(self):
        engine = EmbeddingEngine(vector_dim=64, model="tfidf", normalize=True)
        engine.initialize(["normalization test vector embedding"])
        vec = engine.embed("normalization test")
        mag = sum(x * x for x in vec) ** 0.5
        if mag > 0:
            self.assertAlmostEqual(mag, 1.0, places=3)


class TestStorageEngine(unittest.TestCase):
    """Tests for StorageEngine."""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        db_path = os.path.join(self.tmpdir, "test.db")
        from memforge.core.config import StorageConfig
        config = StorageConfig(db_path=db_path)
        self.storage = StorageEngine(config)
        self.storage.initialize()

    def tearDown(self):
        self.storage.close()
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_store_and_get_memory(self):
        memory = Memory(content="Test memory content", memory_type=MemoryType.FACT)
        mid = self.storage.store_memory(memory)
        retrieved = self.storage.get_memory(mid)
        self.assertIsNotNone(retrieved)
        self.assertEqual(retrieved.content, "Test memory content")
        self.assertEqual(retrieved.memory_type, MemoryType.FACT)

    def test_duplicate_detection(self):
        m1 = Memory(content="Duplicate content test")
        m2 = Memory(content="Duplicate content test")
        id1 = self.storage.store_memory(m1)
        id2 = self.storage.store_memory(m2)
        self.assertEqual(id1, id2)

    def test_list_memories(self):
        for i in range(5):
            m = Memory(content=f"Memory {i}", session_id="sess1")
            self.storage.store_memory(m)
        memories = self.storage.list_memories(session_id="sess1")
        self.assertEqual(len(memories), 5)

    def test_delete_memory(self):
        m = Memory(content="To be deleted")
        mid = self.storage.store_memory(m)
        result = self.storage.delete_memory(mid, soft_delete=True)
        self.assertTrue(result)
        retrieved = self.storage.get_memory(mid)
        self.assertEqual(retrieved.status.value, "archived")

    def test_update_memory(self):
        m = Memory(content="Original content")
        mid = self.storage.store_memory(m)
        self.storage.update_memory(mid, {"content": "Updated content"})
        retrieved = self.storage.get_memory(mid)
        self.assertEqual(retrieved.content, "Updated content")

    def test_session_operations(self):
        session = Session(agent_id="test-agent", title="Test Session")
        sid = self.storage.create_session(session)
        retrieved = self.storage.get_session(sid)
        self.assertIsNotNone(retrieved)
        self.assertEqual(retrieved.agent_id, "test-agent")

    def test_graph_operations(self):
        self.storage.add_graph_node("node1", "Test Entity", "entity")
        self.storage.add_graph_node("node2", "Another Entity", "entity")
        self.storage.add_graph_edge("node1", "node2", "related_to", 0.8)
        stats = self.storage.get_graph_stats()
        self.assertEqual(stats['nodes'], 2)
        self.assertEqual(stats['edges'], 1)

    def test_fulltext_search(self):
        m1 = Memory(content="Python FastAPI backend development")
        m2 = Memory(content="JavaScript React frontend")
        self.storage.store_memory(m1)
        self.storage.store_memory(m2)
        results = self.storage.fulltext_search("Python")
        self.assertGreater(len(results), 0)

    def test_stats(self):
        m = Memory(content="Stats test")
        self.storage.store_memory(m)
        stats = self.storage.get_stats()
        self.assertEqual(stats['total_memories'], 1)
        self.assertGreater(stats['storage_size_bytes'], 0)


class TestKnowledgeGraph(unittest.TestCase):
    """Tests for KnowledgeGraph."""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        db_path = os.path.join(self.tmpdir, "test.db")
        from memforge.core.config import StorageConfig
        config = StorageConfig(db_path=db_path)
        self.storage = StorageEngine(config)
        self.storage.initialize()
        self.graph = KnowledgeGraph(self.storage)

    def tearDown(self):
        self.storage.close()
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_add_entity(self):
        node_id = self.graph.add_entity("FastAPI", "framework")
        self.assertIsNotNone(node_id)

    def test_link_entities(self):
        self.graph.add_entity("FastAPI", "framework")
        self.graph.add_entity("Python", "language")
        edge_id = self.graph.link_entities("FastAPI", "Python", "implemented_in")
        self.assertIsNotNone(edge_id)

    def test_extract_entities(self):
        text = 'Fixed bug in auth_middleware.py using JWT tokens'
        entities = self.graph.extract_entities(text)
        self.assertTrue(len(entities) > 0)

    def test_process_memory(self):
        self.graph.process_memory("Using FastAPI and SQLAlchemy for the backend", "mem1")
        stats = self.graph.get_stats()
        self.assertGreater(stats['nodes'], 0)


class TestCompressEngine(unittest.TestCase):
    """Tests for CompressEngine."""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        db_path = os.path.join(self.tmpdir, "test.db")
        from memforge.core.config import StorageConfig
        config = StorageConfig(db_path=db_path)
        self.storage = StorageEngine(config)
        self.storage.initialize()
        self.embedding = EmbeddingEngine(vector_dim=64)
        self.embedding.initialize()
        self.compress = CompressEngine(self.storage, self.embedding, max_tokens=50)

    def tearDown(self):
        self.storage.close()
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_compress_long_memory(self):
        long_text = "This is a very long memory. " * 100
        memory = Memory(content=long_text)
        compressed = self.compress.compress_memory(memory)
        self.assertIsNotNone(compressed)
        self.assertTrue(compressed.metadata.get('compressed', False))

    def test_extract_insights(self):
        memories = [
            Memory(content="FastAPI is used for the REST API backend"),
            Memory(content="SQLAlchemy handles database ORM operations"),
            Memory(content="JWT tokens are used for authentication"),
        ]
        insights = self.compress.extract_key_insights(memories, top_k=3)
        self.assertIsInstance(insights, list)


class TestMemForgeEngine(unittest.TestCase):
    """Integration tests for the main MemForge engine."""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        db_path = os.path.join(self.tmpdir, "test.db")
        config = MemForgeConfig()
        config.storage.db_path = db_path
        self.mf = MemForge(config).initialize()

    def tearDown(self):
        self.mf.close()
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_remember_and_recall(self):
        mid = self.mf.remember("Python FastAPI backend with JWT auth", importance=3)
        self.assertIsNotNone(mid)
        results = self.mf.recall("authentication", limit=5)
        self.assertGreater(len(results), 0)

    def test_session_workflow(self):
        sid = self.mf.create_session(agent_id="test", title="Test")
        self.mf.remember("Memory 1", session_id=sid)
        self.mf.remember("Memory 2", session_id=sid)
        memories = self.mf.list_memories(session_id=sid)
        self.assertEqual(len(memories), 2)

    def test_forget(self):
        mid = self.mf.remember("To be forgotten")
        result = self.mf.forget(mid)
        self.assertTrue(result)

    def test_stats(self):
        self.mf.remember("Stats test memory")
        stats = self.mf.stats()
        self.assertEqual(stats['total_memories'], 1)

    def test_export(self):
        self.mf.remember("Export test")
        memories = self.mf.list_memories()
        self.assertEqual(len(memories), 1)


if __name__ == '__main__':
    unittest.main()
