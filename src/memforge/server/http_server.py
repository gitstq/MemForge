"""
HTTP API server for MemForge.
Provides REST API for memory operations.
"""

import json
import time
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from typing import Optional, Dict, Any
from urllib.parse import urlparse, parse_qs

from ..core.config import ServerConfig
from ..storage.engine import StorageEngine
from ..embedding.engine import EmbeddingEngine
from ..graph.engine import KnowledgeGraph
from ..compress.engine import CompressEngine
from ..core.models import Memory, MemoryType, ImportanceLevel, Session


class MemForgeAPIHandler(BaseHTTPRequestHandler):
    """HTTP request handler for MemForge API."""

    storage: StorageEngine = None  # type: ignore
    embedding: EmbeddingEngine = None  # type: ignore
    graph: KnowledgeGraph = None  # type: ignore
    compress: CompressEngine = None  # type: ignore
    api_key: Optional[str] = None

    def log_message(self, format, *args):
        """Override to suppress default logging."""
        pass

    def _send_json(self, data: Any, status: int = 200):
        """Send a JSON response."""
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization, X-API-Key')
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False, default=str).encode('utf-8'))

    def _read_body(self) -> Dict:
        """Read and parse JSON request body."""
        content_length = int(self.headers.get('Content-Length', 0))
        if content_length == 0:
            return {}
        body = self.rfile.read(content_length)
        return json.loads(body.decode('utf-8'))

    def _check_auth(self) -> bool:
        """Check API key authentication."""
        if self.api_key is None:
            return True
        auth = self.headers.get('X-API-Key') or self.headers.get('Authorization', '').replace('Bearer ', '')
        return auth == self.api_key

    def do_OPTIONS(self):
        """Handle CORS preflight requests."""
        self._send_json({}, 204)

    def do_GET(self):
        """Handle GET requests."""
        if not self._check_auth():
            self._send_json({"error": "Unauthorized"}, 401)
            return

        parsed = urlparse(self.path)
        path = parsed.path.rstrip('/')
        params = parse_qs(parsed.query)

        try:
            if path == '/api/health':
                self._send_json({"status": "ok", "timestamp": time.time()})
            elif path == '/api/stats':
                self._send_json(self.storage.get_stats())
            elif path == '/api/memories':
                session_id = params.get('session_id', [None])[0]
                memory_type = params.get('type', [None])[0]
                limit = int(params.get('limit', ['50'])[0])
                offset = int(params.get('offset', ['0'])[0])
                memories = self.storage.list_memories(
                    session_id=session_id, memory_type=memory_type,
                    limit=limit, offset=offset
                )
                self._send_json({"memories": [m.to_dict() for m in memories],
                                 "count": len(memories)})
            elif path.startswith('/api/memories/'):
                memory_id = path.split('/')[-1]
                memory = self.storage.get_memory(memory_id)
                if memory:
                    self._send_json(memory.to_dict())
                else:
                    self._send_json({"error": "Memory not found"}, 404)
            elif path == '/api/sessions':
                agent_id = params.get('agent_id', [None])[0]
                active_only = params.get('active', ['false'])[0].lower() == 'true'
                sessions = self.storage.list_sessions(
                    agent_id=agent_id, active_only=active_only
                )
                self._send_json({"sessions": [s.to_dict() for s in sessions]})
            elif path == '/api/graph/stats':
                self._send_json(self.graph.get_stats())
            elif path == '/api/search':
                query = params.get('q', [''])[0]
                if not query:
                    self._send_json({"error": "Missing query parameter 'q'"}, 400)
                    return
                limit = int(params.get('limit', ['10'])[0])
                results = self.storage.fulltext_search(query, limit=limit)
                self._send_json({
                    "results": [{"memory": m.to_dict(), "score": s} for m, s in results],
                    "query": query
                })
            else:
                self._send_json({"error": "Not found"}, 404)
        except Exception as e:
            self._send_json({"error": str(e)}, 500)

    def do_POST(self):
        """Handle POST requests."""
        if not self._check_auth():
            self._send_json({"error": "Unauthorized"}, 401)
            return

        parsed = urlparse(self.path)
        path = parsed.path.rstrip('/')

        try:
            body = self._read_body()

            if path == '/api/memories':
                memory = Memory(
                    content=body.get('content', ''),
                    summary=body.get('summary', ''),
                    memory_type=MemoryType(body.get('type', 'context')),
                    importance=ImportanceLevel(body.get('importance', 2)),
                    session_id=body.get('session_id', ''),
                    agent_id=body.get('agent_id', ''),
                    tags=body.get('tags', []),
                    metadata=body.get('metadata', {}),
                )
                embedding = self.embedding.embed(memory.content)
                memory_id = self.storage.store_memory(memory, embedding)

                # Process with knowledge graph
                if body.get('graph', True):
                    self.graph.process_memory(memory.content, memory_id)

                self._send_json({"id": memory_id, "status": "created"}, 201)

            elif path == '/api/memories/search':
                query = body.get('query', '')
                limit = body.get('limit', 10)
                session_id = body.get('session_id')
                memory_type = body.get('type')

                query_embedding = self.embedding.embed(query)
                results = self.storage.search_memories(
                    query_embedding, limit=limit,
                    session_id=session_id, memory_type=memory_type
                )
                self._send_json({
                    "results": [{"memory": m.to_dict(), "score": round(s, 4)} for m, s in results],
                    "query": query
                })

            elif path == '/api/sessions':
                session = Session(
                    agent_id=body.get('agent_id', ''),
                    title=body.get('title', ''),
                    metadata=body.get('metadata', {}),
                )
                session_id = self.storage.create_session(session)
                self._send_json({"id": session_id, "status": "created"}, 201)

            elif path == '/api/compress':
                session_id = body.get('session_id', '')
                if not session_id:
                    self._send_json({"error": "Missing session_id"}, 400)
                    return
                stats = self.compress.auto_compress_session(session_id)
                self._send_json(stats)

            elif path == '/api/graph/entities':
                label = body.get('label', '')
                if not label:
                    self._send_json({"error": "Missing label"}, 400)
                    return
                node_id = self.graph.add_entity(
                    label=label,
                    node_type=body.get('type', 'entity'),
                    properties=body.get('properties'),
                )
                self._send_json({"id": node_id})

            elif path == '/api/graph/links':
                source = body.get('source', '')
                target = body.get('target', '')
                if not source or not target:
                    self._send_json({"error": "Missing source or target"}, 400)
                    return
                edge_id = self.graph.link_entities(
                    source_label=source, target_label=target,
                    relation=body.get('relation', 'related_to'),
                    weight=body.get('weight', 1.0),
                )
                self._send_json({"id": edge_id})

            elif path == '/api/graph/related':
                label = body.get('label', '')
                depth = body.get('depth', 1)
                if not label:
                    self._send_json({"error": "Missing label"}, 400)
                    return
                related = self.graph.get_related(label, depth=depth)
                self._send_json({"related": related})

            else:
                self._send_json({"error": "Not found"}, 404)

        except Exception as e:
            self._send_json({"error": str(e)}, 500)

    def do_DELETE(self):
        """Handle DELETE requests."""
        if not self._check_auth():
            self._send_json({"error": "Unauthorized"}, 401)
            return

        parsed = urlparse(self.path)
        path = parsed.path.rstrip('/')

        try:
            if path.startswith('/api/memories/'):
                memory_id = path.split('/')[-1]
                soft = parsed.query.lower().find('hard=true') == -1
                success = self.storage.delete_memory(memory_id, soft_delete=soft)
                if success:
                    self._send_json({"status": "deleted"})
                else:
                    self._send_json({"error": "Memory not found"}, 404)
            else:
                self._send_json({"error": "Not found"}, 404)
        except Exception as e:
            self._send_json({"error": str(e)}, 500)


class MemForgeServer:
    """HTTP server for MemForge API."""

    def __init__(self, storage: StorageEngine, embedding: EmbeddingEngine,
                 graph: KnowledgeGraph, compress: CompressEngine,
                 config: ServerConfig):
        self.storage = storage
        self.embedding = embedding
        self.graph = graph
        self.compress = compress
        self.config = config
        self._server: Optional[HTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    def start(self, blocking: bool = True) -> None:
        """Start the HTTP server."""
        MemForgeAPIHandler.storage = self.storage
        MemForgeAPIHandler.embedding = self.embedding
        MemForgeAPIHandler.graph = self.graph
        MemForgeAPIHandler.compress = self.compress
        MemForgeAPIHandler.api_key = self.config.api_key

        self._server = HTTPServer((self.config.host, self.config.port), MemForgeAPIHandler)

        if blocking:
            print(f"🚀 MemForge server running at http://{self.config.host}:{self.config.port}")
            print(f"   API docs: http://{self.config.host}:{self.config.port}/api/health")
            try:
                self._server.serve_forever()
            except KeyboardInterrupt:
                self.stop()
        else:
            self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
            self._thread.start()
            print(f"🚀 MemForge server running at http://{self.config.host}:{self.config.port}")

    def stop(self) -> None:
        """Stop the HTTP server."""
        if self._server:
            self._server.shutdown()
            print("🛑 MemForge server stopped.")
