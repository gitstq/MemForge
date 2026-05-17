"""
CLI interface for MemForge.
Provides command-line access to all MemForge features.
"""

import sys
import argparse
import json
import time
from typing import Optional

from ..engine import MemForge
from ..core.config import MemForgeConfig


def create_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="memforge",
        description="🧠 MemForge - Lightweight AI Agent Semantic Memory Engine",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  memforge serve                    Start the memory server
  memforge remember "Use JWT auth"  Store a new memory
  memforge recall "authentication"  Search memories
  memforge stats                    Show statistics
  memforge list                     List all memories
  memforge compress <session_id>    Compress a session's memories
  memforge insights                 Extract key insights
  memforge demo                     Run interactive demo
        """
    )

    parser.add_argument('-v', '--version', action='version',
                        version=f'MemForge v{MemForge.__module__ and "1.0.0"}')
    parser.add_argument('--db', type=str, default=None,
                        help='Path to the database file')
    parser.add_argument('--host', type=str, default=None,
                        help='Server host (default: 127.0.0.1)')
    parser.add_argument('--port', type=int, default=None,
                        help='Server port (default: 8420)')
    parser.add_argument('--debug', action='store_true',
                        help='Enable debug mode')

    subparsers = parser.add_subparsers(dest='command', help='Available commands')

    # serve
    serve_parser = subparsers.add_parser('serve', help='Start the HTTP API server')
    serve_parser.add_argument('--host', type=str, default=None)
    serve_parser.add_argument('--port', type=int, default=None)
    serve_parser.add_argument('--api-key', type=str, default=None)

    # remember
    remember_parser = subparsers.add_parser('remember', help='Store a new memory')
    remember_parser.add_argument('content', type=str, help='Memory content')
    remember_parser.add_argument('--type', type=str, default='context',
                                 choices=['fact', 'preference', 'context', 'decision',
                                          'error', 'skill', 'summary'])
    remember_parser.add_argument('--importance', type=int, default=2,
                                 choices=[1, 2, 3, 4])
    remember_parser.add_argument('--session', type=str, default=None)
    remember_parser.add_argument('--agent', type=str, default=None)
    remember_parser.add_argument('--tags', type=str, default=None,
                                 help='Comma-separated tags')
    remember_parser.add_argument('--json', action='store_true',
                                 help='Read content from JSON stdin')

    # recall
    recall_parser = subparsers.add_parser('recall', help='Search and recall memories')
    recall_parser.add_argument('query', type=str, help='Search query')
    recall_parser.add_argument('--limit', type=int, default=10)
    recall_parser.add_argument('--session', type=str, default=None)
    recall_parser.add_argument('--mode', type=str, default='semantic',
                               choices=['semantic', 'fulltext'])

    # forget
    forget_parser = subparsers.add_parser('forget', help='Delete a memory')
    forget_parser.add_argument('memory_id', type=str, help='Memory ID to delete')
    forget_parser.add_argument('--hard', action='store_true',
                               help='Hard delete (not just archive)')

    # list
    list_parser = subparsers.add_parser('list', help='List memories')
    list_parser.add_argument('--session', type=str, default=None)
    list_parser.add_argument('--type', type=str, default=None)
    list_parser.add_argument('--limit', type=int, default=50)

    # sessions
    sessions_parser = subparsers.add_parser('sessions', help='List sessions')
    sessions_parser.add_argument('--agent', type=str, default=None)

    # stats
    subparsers.add_parser('stats', help='Show memory statistics')

    # compress
    compress_parser = subparsers.add_parser('compress', help='Compress session memories')
    compress_parser.add_argument('session_id', type=str, nargs='?', default=None,
                                 help='Session ID (omit for all sessions)')

    # insights
    insights_parser = subparsers.add_parser('insights', help='Extract key insights')
    insights_parser.add_argument('--session', type=str, default=None)
    insights_parser.add_argument('--top', type=int, default=5)

    # graph
    graph_parser = subparsers.add_parser('graph', help='Knowledge graph operations')
    graph_parser.add_argument('action', type=str, choices=['stats', 'related', 'context'])
    graph_parser.add_argument('--label', type=str, default=None)
    graph_parser.add_argument('--depth', type=int, default=1)

    # demo
    subparsers.add_parser('demo', help='Run interactive demo')

    # export
    export_parser = subparsers.add_parser('export', help='Export memories to JSON')
    export_parser.add_argument('--output', type=str, default=None,
                               help='Output file path')
    export_parser.add_argument('--session', type=str, default=None)

    return parser


def cmd_serve(args, mf: MemForge) -> None:
    """Start the server."""
    host = args.host or args.port and None
    port = args.port
    if hasattr(args, 'api_key') and args.api_key:
        mf.config.server.api_key = args.api_key
    mf.serve(host=host, port=port, blocking=True)


def cmd_remember(args, mf: MemForge) -> None:
    """Store a memory."""
    content = args.content
    if args.json:
        data = json.load(sys.stdin)
        content = data.get('content', content)
        args.type = data.get('type', args.type)
        args.importance = data.get('importance', args.importance)
        args.tags = data.get('tags', args.tags)
        args.session = data.get('session_id', args.session)

    tags = args.tags.split(',') if args.tags else None
    memory_id = mf.remember(
        content=content,
        memory_type=args.type,
        importance=args.importance,
        session_id=args.session,
        agent_id=args.agent,
        tags=tags,
    )
    print(f"✅ Memory stored: {memory_id}")


def cmd_recall(args, mf: MemForge) -> None:
    """Search memories."""
    results = mf.recall(
        query=args.query,
        limit=args.limit,
        session_id=args.session,
        mode=args.mode,
    )
    if not results:
        print("🔍 No matching memories found.")
        return
    print(f"🔍 Found {len(results)} matching memories:\n")
    for i, r in enumerate(results, 1):
        m = r.memory
        print(f"  [{i}] Score: {r.score:.4f} | Type: {m.memory_type.value} | "
              f"Importance: {m.importance.value}")
        print(f"      Content: {m.content[:120]}{'...' if len(m.content) > 120 else ''}")
        if m.tags:
            print(f"      Tags: {', '.join(m.tags)}")
        print(f"      ID: {m.id}")
        print()


def cmd_forget(args, mf: MemForge) -> None:
    """Delete a memory."""
    success = mf.forget(args.memory_id, soft=not args.hard)
    if success:
        action = "Hard deleted" if args.hard else "Archived"
        print(f"🗑️  Memory {action}: {args.memory_id}")
    else:
        print(f"❌ Memory not found: {args.memory_id}")


def cmd_list(args, mf: MemForge) -> None:
    """List memories."""
    memories = mf.list_memories(
        session_id=args.session,
        memory_type=args.type,
        limit=args.limit,
    )
    if not memories:
        print("📭 No memories found.")
        return
    print(f"📋 {len(memories)} memories:\n")
    for i, m in enumerate(memories, 1):
        print(f"  [{i}] {m.memory_type.value} (imp={m.importance.value}) "
              f"| {m.content[:80]}{'...' if len(m.content) > 80 else ''}")
        print(f"      ID: {m.id} | Access: {m.access_count} | "
              f"Created: {time.strftime('%Y-%m-%d %H:%M', time.localtime(m.created_at))}")
        print()


def cmd_sessions(args, mf: MemForge) -> None:
    """List sessions."""
    sessions = mf.list_sessions(agent_id=args.agent)
    if not sessions:
        print("📭 No sessions found.")
        return
    print(f"📂 {len(sessions)} sessions:\n")
    for i, s in enumerate(sessions, 1):
        print(f"  [{i}] {s.title or '(untitled)'} | Memories: {s.memory_count} | "
              f"Agent: {s.agent_id or '(none)'}")
        print(f"      ID: {s.id} | Active: {s.is_active}")
        print()


def cmd_stats(args, mf: MemForge) -> None:
    """Show statistics."""
    stats = mf.stats()
    print("📊 MemForge Statistics\n")
    print(f"  Total Memories:    {stats['total_memories']}")
    print(f"  Active Memories:   {stats['active_memories']}")
    print(f"  Archived Memories: {stats['archived_memories']}")
    print(f"  Total Sessions:    {stats['total_sessions']}")
    print(f"  Graph Nodes:       {stats['total_graph_nodes']}")
    print(f"  Graph Edges:       {stats['total_graph_edges']}")
    print(f"  Avg Confidence:    {stats['avg_confidence']}")
    size_kb = stats['storage_size_bytes'] / 1024
    print(f"  Storage Size:      {size_kb:.1f} KB")
    if stats['oldest_memory_at']:
        print(f"  Oldest Memory:     {time.strftime('%Y-%m-%d %H:%M', time.localtime(stats['oldest_memory_at']))}")
    if stats['newest_memory_at']:
        print(f"  Newest Memory:     {time.strftime('%Y-%m-%d %H:%M', time.localtime(stats['newest_memory_at']))}")


def cmd_compress(args, mf: MemForge) -> None:
    """Compress memories."""
    if args.session_id:
        stats = mf.compress_session(args.session_id)
        print(f"🗜️  Session {args.session_id} compressed:")
    else:
        sessions = mf.list_sessions()
        total_stats = {"compressed": 0, "merged": 0, "archived": 0}
        for s in sessions:
            stats = mf.compress_session(s.id)
            for k in total_stats:
                total_stats[k] += stats[k]
        stats = total_stats
        print("🗜️  All sessions compressed:")
    print(f"  Compressed: {stats['compressed']}")
    print(f"  Merged:     {stats['merged']}")
    print(f"  Archived:   {stats['archived']}")


def cmd_insights(args, mf: MemForge) -> None:
    """Extract insights."""
    insights = mf.extract_insights(session_id=args.session, top_k=args.top)
    if not insights:
        print("💡 No insights found.")
        return
    print(f"💡 Key Insights:\n")
    for i, insight in enumerate(insights, 1):
        print(f"  [{i}] {insight}")
        print()


def cmd_graph(args, mf: MemForge) -> None:
    """Knowledge graph operations."""
    if args.action == 'stats':
        stats = mf.stats()
        print(f"🕸️  Graph Stats: {stats['total_graph_nodes']} nodes, {stats['total_graph_edges']} edges")
    elif args.action == 'related':
        if not args.label:
            print("❌ --label is required for 'related' action")
            return
        related = mf.get_related_entities(args.label, depth=args.depth)
        if not related:
            print(f"🔍 No entities related to '{args.label}'")
            return
        print(f"🔍 Entities related to '{args.label}':\n")
        for r in related:
            print(f"  → {r['label']} ({r['relation']}, weight={r['weight']})")
    elif args.action == 'context':
        if not args.label:
            print("❌ --label is required for 'context' action")
            return
        ctx = mf.get_entity_context(args.label)
        print(f"📖 Context for '{args.label}':\n")
        print(json.dumps(ctx, indent=2, ensure_ascii=False))


def cmd_demo(args, mf: MemForge) -> None:
    """Run interactive demo."""
    print("🧠 MemForge Interactive Demo\n")
    print("=" * 50)

    # Create a session
    session_id = mf.create_session(agent_id="demo-agent", title="Demo Session")
    print(f"📂 Created session: {session_id}\n")

    # Store some demo memories
    demo_memories = [
        ("The project uses FastAPI for the backend REST API with async support", "context", 3),
        ("JWT authentication is implemented using python-jose library for Edge compatibility", "fact", 3),
        ("User prefers dark theme and Vim keybindings in the editor", "preference", 2),
        ("Database connection pooling with SQLAlchemy, max 20 connections", "fact", 3),
        ("Fixed memory leak in WebSocket handler by properly closing connections on disconnect", "error", 4),
        ("Decision: chose PostgreSQL over MongoDB for relational data integrity requirements", "decision", 3),
        ("Rate limiting middleware: 100 requests/minute per user, using slowapi", "fact", 2),
        ("CI/CD pipeline runs on GitHub Actions with pytest and coverage threshold 80%", "context", 2),
    ]

    print("📝 Storing demo memories...")
    for content, mtype, imp in demo_memories:
        mid = mf.remember(content, memory_type=mtype, importance=imp, session_id=session_id)
        print(f"  ✅ [{mtype}] {content[:60]}...")

    print(f"\n📊 Current stats:")
    cmd_stats(args, mf)

    print(f"\n🔍 Searching for 'authentication':")
    results = mf.recall("authentication", limit=3, session_id=session_id)
    for r in results:
        print(f"  → [{r.score:.4f}] {r.memory.content[:80]}")

    print(f"\n🔍 Searching for 'database':")
    results = mf.recall("database connection pooling", limit=3, session_id=session_id)
    for r in results:
        print(f"  → [{r.score:.4f}] {r.memory.content[:80]}")

    print(f"\n💡 Key insights:")
    insights = mf.extract_insights(session_id=session_id, top_k=3)
    for i, insight in enumerate(insights, 1):
        print(f"  [{i}] {insight}")

    print(f"\n🕸️  Graph stats:")
    graph_stats = mf.stats()
    print(f"  Nodes: {graph_stats['total_graph_nodes']}, Edges: {graph_stats['total_graph_edges']}")

    print(f"\n✅ Demo completed! Session ID: {session_id}")
    print(f"   Try: memforge recall 'your query' --session {session_id}")


def cmd_export(args, mf: MemForge) -> None:
    """Export memories to JSON."""
    memories = mf.list_memories(session_id=args.session, limit=10000)
    export_data = {
        "exported_at": time.time(),
        "count": len(memories),
        "memories": [m.to_dict() for m in memories],
    }
    output = json.dumps(export_data, indent=2, ensure_ascii=False, default=str)

    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(output)
        print(f"📦 Exported {len(memories)} memories to {args.output}")
    else:
        print(output)


def main(argv: Optional[list] = None) -> None:
    """Main CLI entry point."""
    parser = create_parser()
    args = parser.parse_args(argv)

    if not args.command:
        parser.print_help()
        return

    # Build config
    config = MemForgeConfig.from_env()
    if args.db:
        config.storage.db_path = args.db
    if args.debug:
        config.debug = True
        config.log_level = "DEBUG"

    # Initialize engine
    mf = MemForge(config).initialize()

    # Route to command handler
    handlers = {
        'serve': cmd_serve,
        'remember': cmd_remember,
        'recall': cmd_recall,
        'forget': cmd_forget,
        'list': cmd_list,
        'sessions': cmd_sessions,
        'stats': cmd_stats,
        'compress': cmd_compress,
        'insights': cmd_insights,
        'graph': cmd_graph,
        'demo': cmd_demo,
        'export': cmd_export,
    }

    handler = handlers.get(args.command)
    if handler:
        try:
            handler(args, mf)
        except KeyboardInterrupt:
            print("\n👋 Goodbye!")
        except Exception as e:
            print(f"❌ Error: {e}")
            if config.debug:
                import traceback
                traceback.print_exc()
            sys.exit(1)
        finally:
            mf.close()
    else:
        parser.print_help()


if __name__ == '__main__':
    main()
