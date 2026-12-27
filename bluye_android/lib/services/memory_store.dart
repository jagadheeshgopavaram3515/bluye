import 'package:path/path.dart' as p;
import 'package:sqflite/sqflite.dart';

class ConversationTurn {
  const ConversationTurn({
    required this.role,
    required this.text,
    required this.timestampMs,
  });

  final String role; // 'user' | 'assistant'
  final String text;
  final int timestampMs;
}

/// Persistent SQLite conversation history & extracted memory store for Bluye.
class MemoryStore {
  MemoryStore({this._inMemoryOnly = false});

  final bool _inMemoryOnly;
  Database? _db;
  final List<ConversationTurn> _memTurns = [];
  final List<String> _memFacts = [];

  Future<void> init() async {
    if (_inMemoryOnly || _db != null) return;
    final root = await getDatabasesPath();
    final path = p.join(root, 'bluye_memory.db');
    _db = await openDatabase(
      path,
      version: 1,
      onCreate: (db, version) async {
        await db.execute('''
          CREATE TABLE conversation_turns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            role TEXT NOT NULL,
            text TEXT NOT NULL,
            timestamp_ms INTEGER NOT NULL
          )
        ''');
        await db.execute('''
          CREATE TABLE memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fact TEXT NOT NULL UNIQUE,
            updated_at_ms INTEGER NOT NULL
          )
        ''');
      },
    );
  }

  Future<void> appendTurn(String role, String text) async {
    final clean = text.trim();
    if (clean.isEmpty) return;
    final now = DateTime.now().millisecondsSinceEpoch;
    if (_inMemoryOnly) {
      _memTurns.add(ConversationTurn(role: role, text: clean, timestampMs: now));
      if (_memTurns.length > 40) {
        _memTurns.removeAt(0);
      }
      return;
    }
    await init();
    await _db!.insert('conversation_turns', {
      'role': role,
      'text': clean,
      'timestamp_ms': now,
    });
  }

  Future<List<ConversationTurn>> recentTurns({int limit = 12}) async {
    if (_inMemoryOnly) {
      final start = _memTurns.length > limit ? _memTurns.length - limit : 0;
      return _memTurns.sublist(start);
    }
    await init();
    final rows = await _db!.query(
      'conversation_turns',
      orderBy: 'id DESC',
      limit: limit,
    );
    return rows.reversed
        .map(
          (r) => ConversationTurn(
            role: (r['role'] as String?) ?? 'user',
            text: (r['text'] as String?) ?? '',
            timestampMs: (r['timestamp_ms'] as num?)?.toInt() ?? 0,
          ),
        )
        .toList();
  }

  Future<void> saveMemoryFact(String fact) async {
    final clean = fact.trim();
    if (clean.isEmpty) return;
    final now = DateTime.now().millisecondsSinceEpoch;
    if (_inMemoryOnly) {
      if (!_memFacts.contains(clean)) _memFacts.add(clean);
      return;
    }
    await init();
    await _db!.insert(
      'memories',
      {'fact': clean, 'updated_at_ms': now},
      conflictAlgorithm: ConflictAlgorithm.replace,
    );
  }

  Future<List<String>> recentMemories({int limit = 10}) async {
    if (_inMemoryOnly) {
      final start = _memFacts.length > limit ? _memFacts.length - limit : 0;
      return _memFacts.sublist(start);
    }
    await init();
    final rows = await _db!.query(
      'memories',
      orderBy: 'updated_at_ms DESC',
      limit: limit,
    );
    return rows.map((r) => (r['fact'] as String?) ?? '').where((s) => s.isNotEmpty).toList();
  }

  Future<void> close() async {
    await _db?.close();
    _db = null;
  }
}
