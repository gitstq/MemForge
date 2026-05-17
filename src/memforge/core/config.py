"""
Core configuration module for MemForge.
Provides centralized configuration management with environment variable support.
"""

import os
import json
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional, List


@dataclass
class EmbeddingConfig:
    """Configuration for the embedding engine."""
    model: str = "tfidf"  # tfidf | bow | hash
    vector_dim: int = 256
    normalize: bool = True
    stop_words: List[str] = field(default_factory=lambda: [
        "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
        "have", "has", "had", "do", "does", "did", "will", "would", "could",
        "should", "may", "might", "shall", "can", "need", "dare", "ought",
        "used", "to", "of", "in", "for", "on", "with", "at", "by", "from",
        "as", "into", "through", "during", "before", "after", "above", "below",
        "between", "out", "off", "over", "under", "again", "further", "then",
        "once", "here", "there", "when", "where", "why", "how", "all", "both",
        "each", "few", "more", "most", "other", "some", "such", "no", "nor",
        "not", "only", "own", "same", "so", "than", "too", "very", "just",
        "because", "but", "and", "or", "if", "while", "that", "this", "it",
        "its", "i", "me", "my", "we", "our", "you", "your", "he", "him", "his",
        "she", "her", "they", "them", "their", "what", "which", "who", "whom",
    ])
    ngram_range: tuple = (1, 2)
    max_features: int = 10000


@dataclass
class StorageConfig:
    """Configuration for the storage backend."""
    db_path: str = "~/.memforge/memories.db"
    wal_mode: bool = True
    journal_mode: str = "WAL"
    synchronous: str = "NORMAL"
    cache_size: int = -64000  # 64MB
    max_memory_count: int = 100000
    auto_vacuum: bool = True


@dataclass
class GraphConfig:
    """Configuration for the knowledge graph."""
    enabled: bool = True
    max_nodes: int = 50000
    max_edges: int = 200000
    similarity_threshold: float = 0.3
    entity_extraction: bool = True
    auto_link: bool = True


@dataclass
class CompressConfig:
    """Configuration for memory compression."""
    enabled: bool = True
    max_tokens_per_memory: int = 500
    compression_threshold: int = 1000
    merge_similarity: float = 0.85
    auto_compress: bool = True


@dataclass
class ServerConfig:
    """Configuration for the HTTP/MCP server."""
    host: str = "127.0.0.1"
    port: int = 8420
    cors_enabled: bool = True
    api_key: Optional[str] = None
    max_request_size: int = 10 * 1024 * 1024  # 10MB
    request_timeout: int = 30


@dataclass
class MemForgeConfig:
    """Main configuration for MemForge."""
    embedding: EmbeddingConfig = field(default_factory=EmbeddingConfig)
    storage: StorageConfig = field(default_factory=StorageConfig)
    graph: GraphConfig = field(default_factory=GraphConfig)
    compress: CompressConfig = field(default_factory=CompressConfig)
    server: ServerConfig = field(default_factory=ServerConfig)
    debug: bool = False
    log_level: str = "INFO"
    session_id: Optional[str] = None

    def save(self, path: str) -> None:
        """Save configuration to a JSON file."""
        config_dict = asdict(self)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(config_dict, f, indent=2, ensure_ascii=False)

    @classmethod
    def load(cls, path: str) -> 'MemForgeConfig':
        """Load configuration from a JSON file."""
        with open(path, 'r', encoding='utf-8') as f:
            config_dict = json.load(f)
        return cls.from_dict(config_dict)

    @classmethod
    def from_dict(cls, d: dict) -> 'MemForgeConfig':
        """Create configuration from a dictionary."""
        config = cls()
        for key, value in d.items():
            if hasattr(config, key):
                sub_config = getattr(config, key)
                if isinstance(sub_config, (EmbeddingConfig, StorageConfig,
                                           GraphConfig, CompressConfig, ServerConfig)):
                    for sub_key, sub_value in value.items():
                        if hasattr(sub_config, sub_key):
                            setattr(sub_config, sub_key, sub_value)
                else:
                    setattr(config, key, value)
        return config

    @classmethod
    def from_env(cls) -> 'MemForgeConfig':
        """Create configuration from environment variables."""
        config = cls()
        env_mapping = {
            'MEMFORGE_DB_PATH': ('storage', 'db_path'),
            'MEMFORGE_HOST': ('server', 'host'),
            'MEMFORGE_PORT': ('server', 'port'),
            'MEMFORGE_API_KEY': ('server', 'api_key'),
            'MEMFORGE_LOG_LEVEL': ('log_level', None),
            'MEMFORGE_DEBUG': ('debug', None),
            'MEMFORGE_EMBEDDING_MODEL': ('embedding', 'model'),
            'MEMFORGE_VECTOR_DIM': ('embedding', 'vector_dim'),
            'MEMFORGE_GRAPH_ENABLED': ('graph', 'enabled'),
            'MEMFORGE_COMPRESS_ENABLED': ('compress', 'enabled'),
        }
        for env_key, (attr_path, sub_key) in env_mapping.items():
            env_value = os.environ.get(env_key)
            if env_value is not None:
                if sub_key is None:
                    if attr_path == 'debug':
                        setattr(config, attr_path, env_value.lower() in ('true', '1', 'yes'))
                    else:
                        setattr(config, attr_path, env_value)
                else:
                    sub_config = getattr(config, attr_path)
                    current_value = getattr(sub_config, sub_key)
                    if isinstance(current_value, bool):
                        setattr(sub_config, sub_key, env_value.lower() in ('true', '1', 'yes'))
                    elif isinstance(current_value, int):
                        setattr(sub_config, sub_key, int(env_value))
                    else:
                        setattr(sub_config, sub_key, env_value)
        return config
