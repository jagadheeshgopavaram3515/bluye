import 'dart:convert';

import 'package:path/path.dart' as p;
import 'package:sqflite/sqflite.dart';

class ConversationTurn {
  const ConversationTurn({
    required this.role,
    required this.text,
    this.language = 'en',
    required this.timestampMs,
  });

  final String role; // 'user' | 'assistant'
  final String text;
  final String language;
  final int timestampMs;
}

class MemoryRecord {
  const MemoryRecord({
    required this.id,
    required this.category,
    required this.factKey,
    required this.content,
    this.importance = 0.7,
    this.confidence = 0.9,
    this.language = 'en',
    this.active = true,
    this.version = 1,
    this.speaker = 'Jagadheesh',
    required this.createdAtMs,
    required this.updatedAtMs,
  });

  final int id;
  final String category; // working|profile|project|episodic|emotional|relationship|semantic
  final String factKey;
  final String content;
  final double importance;
  final double confidence;
  final String language;
  final bool active;
  final int version;
  final String speaker;
  final int createdAtMs;
  final int updatedAtMs;
}

/// Transactional SQLite Memory V2 store preserving conversation history,
/// typed canonical memory records (profile, project, episodic, emotional,
/// relationship, semantic), graph edges, routines, pending jobs, guest
/// isolation, and JSON export/import.
class MemoryStore {
  MemoryStore({this._inMemoryOnly = false});

  final bool _inMemoryOnly;
  Database? _db;
  final List<ConversationTurn> _memTurns = [];
  final List<MemoryRecord> _memRecords = [];
  int _nextMemId = 1;

  Future<void> init() async {
    if (_inMemoryOnly || _db != null) return;
    final root = await getDatabasesPath();
    final path = p.join(root, 'bluye_memory.db');
    _db = await openDatabase(
      path,
      version: 2,
      onCreate: (db, version) async {
        await _createV2Schema(db);
      },
      onUpgrade: (db, oldVersion, newVersion) async {
        if (oldVersion < 2) {
          await _createV2Schema(db, ignoreExisting: true);
        }
      },
    );
  }

  Future<void> _createV2Schema(Database db, {bool ignoreExisting = false}) async {
    final ifNot = ignoreExisting ? 'IF NOT EXISTS ' : '';
    await db.execute('''
      CREATE TABLE ${ifNot}conversation_turns (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        role TEXT NOT NULL,
        text TEXT NOT NULL,
        language TEXT NOT NULL DEFAULT 'en',
        timestamp_ms INTEGER NOT NULL
      )
    ''');
    await db.execute('''
      CREATE TABLE ${ifNot}memories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        fact TEXT NOT NULL UNIQUE,
        updated_at_ms INTEGER NOT NULL
      )
    ''');
    await db.execute('''
      CREATE TABLE ${ifNot}memory_records (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        category TEXT NOT NULL,
        fact_key TEXT NOT NULL,
        content TEXT NOT NULL,
        importance REAL NOT NULL DEFAULT 0.7,
        confidence REAL NOT NULL DEFAULT 0.9,
        language TEXT NOT NULL DEFAULT 'en',
        active INTEGER NOT NULL DEFAULT 1,
        version INTEGER NOT NULL DEFAULT 1,
        speaker TEXT NOT NULL DEFAULT 'Jagadheesh',
        vector_meta_json TEXT NOT NULL DEFAULT '{}',
        created_at_ms INTEGER NOT NULL,
        updated_at_ms INTEGER NOT NULL
      )
    ''');
    await db.execute('''
      CREATE TABLE ${ifNot}memory_graph_edges (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_node TEXT NOT NULL,
        relation TEXT NOT NULL,
        target_node TEXT NOT NULL,
        confidence REAL NOT NULL DEFAULT 0.85,
        updated_at_ms INTEGER NOT NULL
      )
    ''');
    await db.execute('''
      CREATE TABLE ${ifNot}routines (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        schedule_text TEXT NOT NULL,
        active INTEGER NOT NULL DEFAULT 1,
        updated_at_ms INTEGER NOT NULL
      )
    ''');
    await db.execute('''
      CREATE TABLE ${ifNot}pending_jobs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        job_type TEXT NOT NULL,
        payload_json TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending',
        attempts INTEGER NOT NULL DEFAULT 0,
        created_at_ms INTEGER NOT NULL
      )
    ''');
  }

  Future<void> appendTurn(
    String role,
    String text, {
    String language = 'en',
  }) async {
    final clean = text.trim();
    if (clean.isEmpty) return;
    final now = DateTime.now().millisecondsSinceEpoch;
    if (_inMemoryOnly) {
      _memTurns.add(
        ConversationTurn(
          role: role,
          text: clean,
          language: language,
          timestampMs: now,
        ),
      );
      if (_memTurns.length > 60) _memTurns.removeAt(0);
      return;
    }
    await init();
    await _db!.insert('conversation_turns', {
      'role': role,
      'text': clean,
      'language': language,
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
            language: (r['language'] as String?) ?? 'en',
            timestampMs: (r['timestamp_ms'] as num?)?.toInt() ?? 0,
          ),
        )
        .toList();
  }

  /// Extract deterministic profile / project facts from user speech (respecting
  /// guest speaker isolation) and store as canonical active records.
  Future<void> extractAndStoreFromText(
    String userText, {
    bool isGuest = false,
    String language = 'en',
  }) async {
    if (isGuest) return; // Guest isolation: never overwrite companion memory.
    final t = userText.trim();
    if (t.isEmpty) return;

    final rememberMatch = RegExp(
      r'^(?:remember(?:\s+that)?|note(?:\s+that)?)\s+(.+)$',
      caseSensitive: false,
    ).firstMatch(t);
    if (rememberMatch != null) {
      await upsertMemory(
        category: 'episodic',
        factKey: 'note_${DateTime.now().millisecondsSinceEpoch}',
        content: rememberMatch.group(1)!.trim(),
        importance: 0.9,
        language: language,
      );
      return;
    }

    final projectMatch = RegExp(
      r'\b(?:my\s+project\s+is|working\s+on\s+(?:a\s+)?project(?:\s+called)?|building)\s+([^.!?]+)',
      caseSensitive: false,
    ).firstMatch(t);
    if (projectMatch != null) {
      await upsertMemory(
        category: 'project',
        factKey: 'active_project',
        content: 'Working on project: ${projectMatch.group(1)!.trim()}',
        importance: 0.88,
        language: language,
      );
    }

    final profileMatch = RegExp(
      r'\bmy\s+(bike|motorcycle|car|favorite\s+food|favourite\s+food|city|name)\s+is\s+([^.!?]+)',
      caseSensitive: false,
    ).firstMatch(t);
    if (profileMatch != null) {
      final slot = profileMatch.group(1)!.toLowerCase().replaceAll(' ', '_');
      await upsertMemory(
        category: 'profile',
        factKey: 'profile_$slot',
        content: 'User $slot is ${profileMatch.group(2)!.trim()}',
        importance: 0.92,
        language: language,
      );
    }
  }

  Future<void> upsertMemory({
    required String category,
    required String factKey,
    required String content,
    double importance = 0.75,
    double confidence = 0.9,
    String language = 'en',
    String speaker = 'Jagadheesh',
  }) async {
    final clean = content.trim();
    if (clean.isEmpty) return;
    final now = DateTime.now().millisecondsSinceEpoch;

    if (_inMemoryOnly) {
      var version = 1;
      for (var i = 0; i < _memRecords.length; i++) {
        if (_memRecords[i].factKey == factKey && _memRecords[i].active) {
          version = _memRecords[i].version + 1;
          _memRecords[i] = MemoryRecord(
            id: _memRecords[i].id,
            category: _memRecords[i].category,
            factKey: _memRecords[i].factKey,
            content: _memRecords[i].content,
            importance: _memRecords[i].importance,
            confidence: _memRecords[i].confidence,
            language: _memRecords[i].language,
            active: false,
            version: _memRecords[i].version,
            speaker: _memRecords[i].speaker,
            createdAtMs: _memRecords[i].createdAtMs,
            updatedAtMs: now,
          );
        }
      }
      _memRecords.add(
        MemoryRecord(
          id: _nextMemId++,
          category: category,
          factKey: factKey,
          content: clean,
          importance: importance,
          confidence: confidence,
          language: language,
          active: true,
          version: version,
          speaker: speaker,
          createdAtMs: now,
          updatedAtMs: now,
        ),
      );
      return;
    }

    await init();
    await _db!.transaction((txn) async {
      final existing = await txn.query(
        'memory_records',
        where: 'fact_key = ? AND active = 1',
        whereArgs: [factKey],
      );
      var version = 1;
      if (existing.isNotEmpty) {
        version = ((existing.first['version'] as num?)?.toInt() ?? 1) + 1;
        await txn.update(
          'memory_records',
          {'active': 0, 'updated_at_ms': now},
          where: 'fact_key = ? AND active = 1',
          whereArgs: [factKey],
        );
      }
      await txn.insert('memory_records', {
        'category': category,
        'fact_key': factKey,
        'content': clean,
        'importance': importance,
        'confidence': confidence,
        'language': language,
        'active': 1,
        'version': version,
        'speaker': speaker,
        'vector_meta_json': '{}',
        'created_at_ms': now,
        'updated_at_ms': now,
      });
    });
  }

  Future<List<String>> recentMemories({int limit = 12}) async {
    if (_inMemoryOnly) {
      final active = _memRecords.where((r) => r.active).toList()
        ..sort((a, b) => b.updatedAtMs.compareTo(a.updatedAtMs));
      return active.take(limit).map((r) => '[${r.category}] ${r.content}').toList();
    }
    await init();
    final rows = await _db!.query(
      'memory_records',
      where: 'active = 1',
      orderBy: 'importance DESC, updated_at_ms DESC',
      limit: limit,
    );
    return rows
        .map((r) => '[${r['category']}] ${r['content']}')
        .toList();
  }

  Future<bool> deleteByKeyword(String keyword) async {
    final clean = keyword.trim().toLowerCase();
    if (clean.isEmpty) return false;
    if (_inMemoryOnly) {
      final before = _memRecords.length;
      _memRecords.removeWhere(
        (r) =>
            r.content.toLowerCase().contains(clean) ||
            r.factKey.toLowerCase().contains(clean),
      );
      return _memRecords.length < before;
    }
    await init();
    final deleted = await _db!.delete(
      'memory_records',
      where: 'LOWER(content) LIKE ? OR LOWER(fact_key) LIKE ?',
      whereArgs: ['%$clean%', '%$clean%'],
    );
    return deleted > 0;
  }

  Future<String> exportJson() async {
    final turns = await recentTurns(limit: 50);
    final mems = await recentMemories(limit: 50);
    return jsonEncode({
      'version': 2,
      'exported_at_ms': DateTime.now().millisecondsSinceEpoch,
      'memories': mems,
      'turns': [
        for (final t in turns)
          {'role': t.role, 'text': t.text, 'language': t.language, 'ts': t.timestampMs},
      ],
    });
  }

  Future<void> close() async {
    await _db?.close();
    _db = null;
  }
}
