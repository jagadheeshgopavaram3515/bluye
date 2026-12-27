import 'dart:convert';

import 'package:path/path.dart' as p;
import 'package:sqflite/sqflite.dart';

import '../models/navigation_models.dart';

/// Persistent SQLite storage for Bluye Personal Places (`home`, `office`, `gym`,
/// `favourite_cafe`) and destination visit history (used for search ranking).
///
/// Mirrors `backend/navigation/personal_places.py` slot detection & aliases.
class PersonalPlacesStore {
  PersonalPlacesStore({this._inMemoryOnly = false});

  static const List<String> slots = [
    'home',
    'office',
    'gym',
    'favourite_cafe',
  ];

  static final RegExp _fillerRegex =
      RegExp(r'^\s*(?:to\s+|my\s+|the\s+)+', caseSensitive: false);

  static final Map<String, RegExp> _slotPatterns = {
    'home': RegExp(r'\bhome\b', caseSensitive: false),
    'office': RegExp(r'\b(?:office|workplace|work)\b', caseSensitive: false),
    'gym': RegExp(r'\b(?:gym|fitness\s+cent(?:re|er))\b', caseSensitive: false),
    'favourite_cafe': RegExp(
      r'\b(?:my\s+cafe|fav(?:ou?rite)?\s+cafe|usual\s+cafe|regular\s+cafe)\b',
      caseSensitive: false,
    ),
  };

  final bool _inMemoryOnly;
  Database? _db;
  final Map<String, PersonalPlace> _memPlaces = {};
  final Map<String, int> _memVisits = {};

  static String normaliseSlot(String rawSlot) {
    final s = rawSlot.trim().toLowerCase().replaceAll(' ', '_').replaceAll('-', '_');
    if (s == 'cafe' ||
        s == 'favorite_cafe' ||
        s == 'fav_cafe' ||
        s == 'favourite_café') {
      return 'favourite_cafe';
    }
    if (s == 'work') return 'office';
    return s;
  }

  static String? detectSlot(String destinationText) {
    final text = destinationText.trim().replaceFirst(_fillerRegex, '');
    if (text.isEmpty) return null;
    for (final entry in _slotPatterns.entries) {
      if (entry.value.hasMatch(text)) {
        return entry.key;
      }
    }
    return null;
  }

  Future<void> init() async {
    if (_inMemoryOnly || _db != null) return;
    final dbRoot = await getDatabasesPath();
    final dbPath = p.join(dbRoot, 'bluye_navigation.db');
    _db = await openDatabase(
      dbPath,
      version: 1,
      onCreate: (db, version) async {
        await db.execute('''
          CREATE TABLE personal_places (
            slot TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            aliases_json TEXT NOT NULL DEFAULT '[]',
            source TEXT NOT NULL DEFAULT 'user',
            created_at_ms INTEGER NOT NULL,
            updated_at_ms INTEGER NOT NULL
          )
        ''');
        await db.execute('''
          CREATE TABLE destination_visits (
            place_key TEXT PRIMARY KEY,
            display_name TEXT NOT NULL,
            visits INTEGER NOT NULL DEFAULT 1,
            last_visited_ms INTEGER NOT NULL
          )
        ''');
      },
    );
  }

  Future<Map<String, PersonalPlace>> getAll() async {
    if (_inMemoryOnly) {
      return Map<String, PersonalPlace>.from(_memPlaces);
    }
    await init();
    final rows = await _db!.query('personal_places');
    final out = <String, PersonalPlace>{};
    for (final r in rows) {
      final aliasesRaw = r['aliases_json'] as String? ?? '[]';
      final decoded = jsonDecode(aliasesRaw);
      final aliases = decoded is List ? decoded.map((e) => e.toString()).toList() : <String>[];
      final place = PersonalPlace(
        slot: r['slot'] as String,
        name: r['name'] as String,
        latitude: (r['latitude'] as num).toDouble(),
        longitude: (r['longitude'] as num).toDouble(),
        aliases: aliases,
        source: (r['source'] as String?) ?? 'user',
        createdAtMs: (r['created_at_ms'] as num?)?.toInt() ?? 0,
        updatedAtMs: (r['updated_at_ms'] as num?)?.toInt() ?? 0,
      );
      out[place.slot] = place;
    }
    return out;
  }

  Future<PersonalPlace?> get(String rawSlot) async {
    final slot = normaliseSlot(rawSlot);
    final all = await getAll();
    return all[slot];
  }

  Future<PersonalPlace> setPlace({
    required String slot,
    required String name,
    required double latitude,
    required double longitude,
    List<String>? aliases,
    String source = 'user',
  }) async {
    final key = normaliseSlot(slot);
    if (!slots.contains(key)) {
      throw ArgumentError('Unknown personal-place slot: $slot');
    }
    final now = DateTime.now().millisecondsSinceEpoch;
    final existing = await get(key);
    final place = PersonalPlace(
      slot: key,
      name: name.trim().isNotEmpty
          ? name.trim()
          : key.replaceAll('_', ' '),
      latitude: latitude,
      longitude: longitude,
      aliases: aliases ?? existing?.aliases ?? const [],
      source: source,
      createdAtMs: existing?.createdAtMs ?? now,
      updatedAtMs: now,
    );

    if (_inMemoryOnly) {
      _memPlaces[key] = place;
      return place;
    }
    await init();
    await _db!.insert(
      'personal_places',
      {
        'slot': place.slot,
        'name': place.name,
        'latitude': place.latitude,
        'longitude': place.longitude,
        'aliases_json': jsonEncode(place.aliases),
        'source': place.source,
        'created_at_ms': place.createdAtMs,
        'updated_at_ms': place.updatedAtMs,
      },
      conflictAlgorithm: ConflictAlgorithm.replace,
    );
    return place;
  }

  Future<bool> delete(String rawSlot) async {
    final key = normaliseSlot(rawSlot);
    if (_inMemoryOnly) {
      return _memPlaces.remove(key) != null;
    }
    await init();
    final count = await _db!.delete(
      'personal_places',
      where: 'slot = ?',
      whereArgs: [key],
    );
    return count > 0;
  }

  Future<GeocodedPlace?> matchText(String destinationText) async {
    final slot = detectSlot(destinationText);
    if (slot == null) return null;
    final place = await get(slot);
    if (place == null) return null;
    return place.toGeocoded();
  }

  Future<void> recordVisit(String displayName) async {
    final key = displayName.trim().toLowerCase();
    if (key.isEmpty) return;
    final now = DateTime.now().millisecondsSinceEpoch;
    if (_inMemoryOnly) {
      _memVisits[key] = (_memVisits[key] ?? 0) + 1;
      return;
    }
    await init();
    final existing = await _db!.query(
      'destination_visits',
      columns: ['visits'],
      where: 'place_key = ?',
      whereArgs: [key],
    );
    final nextVisits = existing.isEmpty
        ? 1
        : ((existing.first['visits'] as num?)?.toInt() ?? 0) + 1;
    await _db!.insert(
      'destination_visits',
      {
        'place_key': key,
        'display_name': displayName,
        'visits': nextVisits,
        'last_visited_ms': now,
      },
      conflictAlgorithm: ConflictAlgorithm.replace,
    );
  }

  Future<int> getVisits(String displayName) async {
    final key = displayName.trim().toLowerCase();
    if (key.isEmpty) return 0;
    if (_inMemoryOnly) return _memVisits[key] ?? 0;
    await init();
    final rows = await _db!.query(
      'destination_visits',
      columns: ['visits'],
      where: 'place_key = ?',
      whereArgs: [key],
    );
    if (rows.isEmpty) return 0;
    return (rows.first['visits'] as num?)?.toInt() ?? 0;
  }

  Future<void> close() async {
    await _db?.close();
    _db = null;
  }
}
