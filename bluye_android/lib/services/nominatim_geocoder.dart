import 'dart:convert';
import 'dart:math' as math;

import 'package:http/http.dart' as http;

import '../config/navigation_config.dart';
import '../models/navigation_models.dart';
import 'navigation_math.dart';

class SearchResolutionResult {
  const SearchResolutionResult({
    this.selected,
    this.clarificationOptions = const [],
    this.error,
  });

  final GeocodedPlace? selected;
  final List<ClarificationOption> clarificationOptions;
  final String? error;
}

/// Nominatim geocoder & place search ported faithfully from
/// `backend/navigation/geocoder.py` and `backend/navigation/place_search.py`.
class NominatimGeocoder {
  NominatimGeocoder({
    http.Client? httpClient,
    this._visitLookup,
  }) : _http = httpClient ?? http.Client();

  final http.Client _http;
  final Future<int> Function(String displayName)? _visitLookup;

  static const Map<String, String> _destinationAliases = {
    'golconda': 'Golconda Fort, Hyderabad, Telangana, India',
    'golconda fort': 'Golconda Fort, Hyderabad, Telangana, India',
    'charminar': 'Charminar, Hyderabad, Telangana, India',
    'hussain sagar': 'Hussain Sagar, Hyderabad, Telangana, India',
    'tank bund': 'Tank Bund Road, Hyderabad, Telangana, India',
    'hitech city': 'HITEC City, Hyderabad, Telangana, India',
    'hi tech city': 'HITEC City, Hyderabad, Telangana, India',
    'hi-tech city': 'HITEC City, Hyderabad, Telangana, India',
    'hitec city': 'HITEC City, Hyderabad, Telangana, India',
    'airport': 'Rajiv Gandhi International Airport, Shamshabad, Hyderabad',
    'rgia': 'Rajiv Gandhi International Airport, Shamshabad, Hyderabad',
    'rajiv gandhi airport':
        'Rajiv Gandhi International Airport, Shamshabad, Hyderabad',
    'shamshabad airport':
        'Rajiv Gandhi International Airport, Shamshabad, Hyderabad',
  };

  static const Map<String, List<String>> _categoryKeywords = {
    'cafe': ['cafe', 'coffee', 'bakery', 'tea'],
    'coffee': ['cafe', 'coffee'],
    'restaurant': ['restaurant', 'hotel', 'dhaba', 'biryani', 'food', 'fast_food'],
    'hotel': ['hotel', 'restaurant', 'guest_house', 'hostel'],
    'hospital': ['hospital', 'clinic', 'medical', 'pharmacy'],
    'pharmacy': ['pharmacy', 'chemist', 'medical'],
    'petrol': ['fuel', 'petrol', 'gas'],
    'fuel': ['fuel', 'petrol', 'gas'],
    'atm': ['atm', 'bank'],
    'bank': ['bank', 'atm'],
    'mall': ['mall', 'shopping', 'department_store', 'supermarket'],
    'metro': ['station', 'subway', 'metro', 'railway'],
    'airport': ['aerodrome', 'airport', 'terminal'],
    'park': ['park', 'garden', 'lake'],
    'temple': ['place_of_worship', 'temple'],
    'mosque': ['place_of_worship', 'mosque'],
    'church': ['place_of_worship', 'church'],
  };

  static const int _cacheMax = 64;
  final Map<String, GeocodedPlace> _geocodeCache = {};
  final Map<String, GeocodedPlace> _searchCache = {};

  double? _cachedContextLat;
  double? _cachedContextLon;
  ({String city, String state, String countryCode})? _cachedContext;

  static String resolveAlias(String rawQuery) {
    final normalized = rawQuery.trim().toLowerCase().replaceAll(RegExp(r'\s+'), ' ');
    return _destinationAliases[normalized] ?? rawQuery.trim();
  }

  Map<String, String> get _headers => const {
        'User-Agent': NavigationConfig.nominatimUserAgent,
        'Accept-Language': 'en',
        'Accept': 'application/json',
      };

  Future<({String city, String state, String countryCode})> reverseLocationContext(
    double lat,
    double lon,
  ) async {
    if (_cachedContext != null &&
        _cachedContextLat != null &&
        _cachedContextLon != null) {
      final moved = NavigationMath.haversineMeters(
        _cachedContextLat!,
        _cachedContextLon!,
        lat,
        lon,
      );
      if (moved <= NavigationConfig.locationContextCacheM) {
        return _cachedContext!;
      }
    }

    try {
      final uri = Uri.parse(NavigationConfig.nominatimReverseUrl).replace(
        queryParameters: {
          'lat': lat.toStringAsFixed(6),
          'lon': lon.toStringAsFixed(6),
          'format': 'jsonv2',
          'addressdetails': '1',
        },
      );
      final resp = await _http
          .get(uri, headers: _headers)
          .timeout(NavigationConfig.nominatimTimeout);
      if (resp.statusCode == 200) {
        final decoded = jsonDecode(resp.body);
        if (decoded is Map<String, dynamic>) {
          final addr = (decoded['address'] as Map?)?.cast<String, dynamic>() ?? {};
          final city = (addr['city'] ??
                  addr['town'] ??
                  addr['village'] ??
                  addr['suburb'] ??
                  addr['state_district'] ??
                  '')
              .toString()
              .trim();
          final state = (addr['state'] ?? '').toString().trim();
          final cc = (addr['country_code'] ?? '').toString().trim().toLowerCase();
          final ctx = (city: city, state: state, countryCode: cc);
          _cachedContextLat = lat;
          _cachedContextLon = lon;
          _cachedContext = ctx;
          return ctx;
        }
      }
    } catch (_) {
      // Non-fatal fallback below.
    }
    return const (city: '', state: '', countryCode: 'in');
  }

  Future<GeocodedPlace?> geocode(String query) async {
    final resolved = resolveAlias(query);
    if (resolved.isEmpty) return null;
    final cacheKey = resolved.toLowerCase();
    final cached = _geocodeCache[cacheKey];
    if (cached != null) return cached;

    try {
      final uri = Uri.parse(NavigationConfig.nominatimSearchUrl).replace(
        queryParameters: {
          'q': resolved,
          'format': 'jsonv2',
          'limit': '1',
          'addressdetails': '1',
        },
      );
      final resp = await _http
          .get(uri, headers: _headers)
          .timeout(NavigationConfig.nominatimTimeout);
      if (resp.statusCode != 200) return null;
      final list = jsonDecode(resp.body);
      if (list is! List || list.isEmpty) return null;
      final top = list.first;
      if (top is! Map) return null;
      final lat = double.tryParse(top['lat']?.toString() ?? '');
      final lon = double.tryParse(top['lon']?.toString() ?? '');
      if (lat == null || lon == null) return null;
      final geo = GeocodedPlace(
        latitude: lat,
        longitude: lon,
        displayName: (top['display_name'] ?? resolved).toString(),
      );
      _putCache(_geocodeCache, cacheKey, geo);
      return geo;
    } catch (_) {
      return null;
    }
  }

  Future<SearchResolutionResult> searchAndSelect(
    String rawQuery, {
    double? riderLat,
    double? riderLon,
  }) async {
    final raw = rawQuery.trim();
    if (raw.isEmpty) {
      return const SearchResolutionResult(error: 'Destination query is empty.');
    }
    final resolved = resolveAlias(raw);

    String riderCity = '';
    String riderState = '';
    String countryCode = 'in';
    if (riderLat != null && riderLon != null) {
      final ctx = await reverseLocationContext(riderLat, riderLon);
      riderCity = ctx.city;
      riderState = ctx.state;
      if (ctx.countryCode.isNotEmpty) {
        countryCode = ctx.countryCode;
      }
    }

    final cacheKey =
        '${resolved.toLowerCase()}|${riderCity.toLowerCase()}|${riderLat != null ? riderLat.toStringAsFixed(2) : 'x'}';
    final cached = _searchCache[cacheKey];
    if (cached != null) {
      return SearchResolutionResult(selected: cached);
    }

    List<PlaceCandidate> candidates = [];

    // Step 1: Bounded viewbox searches around rider (5km -> 10km -> 25km).
    if (riderLat != null && riderLon != null) {
      for (final radiusKm in NavigationConfig.placeSearchRadiiKm) {
        final found = await _queryNominatim(
          resolved,
          viewbox: _viewboxAround(riderLat, riderLon, radiusKm),
          bounded: true,
        );
        candidates = _mergeCandidates(candidates, found);
        if (candidates.length >= NavigationConfig.placeSearchLimit) break;
      }
    }

    // Step 2: City / State / Country / Global expansion when still sparse.
    if (candidates.isEmpty && riderCity.isNotEmpty) {
      candidates = _mergeCandidates(
        candidates,
        await _queryNominatim('$resolved, $riderCity'),
      );
    }
    if (candidates.isEmpty && riderState.isNotEmpty) {
      candidates = _mergeCandidates(
        candidates,
        await _queryNominatim('$resolved, $riderState'),
      );
    }
    if (candidates.isEmpty && countryCode.isNotEmpty) {
      candidates = _mergeCandidates(
        candidates,
        await _queryNominatim(resolved, countryCodes: countryCode),
      );
    }
    if (candidates.isEmpty) {
      candidates = _mergeCandidates(candidates, await _queryNominatim(resolved));
    }

    // If place search returned nothing, fall back to best-effort geocoder.
    if (candidates.isEmpty) {
      final fallback = await _bestEffortGeocode(raw, resolved, riderCity);
      if (fallback == null) {
        return SearchResolutionResult(
          error: 'No suitable destination found for "$raw".',
        );
      }
      return SearchResolutionResult(selected: fallback);
    }

    final ranked = await _rankAndGuardCandidates(
      candidates,
      riderLat: riderLat,
      riderLon: riderLon,
      riderCity: riderCity,
      rawQuery: raw,
    );

    final best = ranked.first;
    final bestConfidence = math.min(99, (best.score * 100).round());
    final ambiguousMargin = ranked.length > 1 &&
        NavigationConfig.placeSearchClarifyMargin > 0 &&
        best.visits <= 0 &&
        (best.score - ranked[1].score) < NavigationConfig.placeSearchClarifyMargin;

    List<ClarificationOption> clarifications = const [];
    if (bestConfidence < (NavigationConfig.placeSearchConfidenceThreshold * 100).round() ||
        ambiguousMargin) {
      clarifications = [
        for (var i = 0; i < math.min(3, ranked.length); i++)
          ClarificationOption(
            index: i + 1,
            label: ranked[i].displayName,
            latitude: ranked[i].latitude,
            longitude: ranked[i].longitude,
            confidence: math.min(99, (ranked[i].score * 100).round()),
            distanceKm: ranked[i].distanceKm == null
                ? null
                : double.parse(ranked[i].distanceKm!.toStringAsFixed(2)),
          ),
      ];

      // Near candidate in rider region wins over faraway geocoder namesake.
      if (best.distanceKm == null || best.distanceKm! > NavigationConfig.placeSearchFarKm) {
        final fallback = await _bestEffortGeocode(raw, resolved, riderCity);
        if (fallback != null) {
          final fbKm = (riderLat != null && riderLon != null)
              ? NavigationMath.haversineMeters(
                    riderLat,
                    riderLon,
                    fallback.latitude,
                    fallback.longitude,
                  ) /
                  1000.0
              : null;
          if (fbKm == null || fbKm <= NavigationConfig.placeSearchFarKm) {
            return SearchResolutionResult(
              selected: fallback,
              clarificationOptions: clarifications,
            );
          }
        }
      }
    }

    if (best.score < NavigationConfig.placeSearchMinScore) {
      final fallback = await geocode(raw);
      if (fallback != null) {
        return SearchResolutionResult(
          selected: fallback,
          clarificationOptions: clarifications,
        );
      }
    }

    final chosen = GeocodedPlace(
      latitude: best.latitude,
      longitude: best.longitude,
      displayName: best.displayName,
    );
    _putCache(_searchCache, cacheKey, chosen);
    return SearchResolutionResult(
      selected: chosen,
      clarificationOptions: clarifications,
    );
  }

  Future<List<PlaceCandidate>> _queryNominatim(
    String query, {
    ({double west, double south, double east, double north})? viewbox,
    bool bounded = false,
    String? countryCodes,
  }) async {
    try {
      final params = <String, String>{
        'q': query,
        'format': 'jsonv2',
        'limit': '${NavigationConfig.placeSearchLimit}',
        'addressdetails': '1',
      };
      if (viewbox != null) {
        params['viewbox'] =
            '${viewbox.west.toStringAsFixed(5)},${viewbox.north.toStringAsFixed(5)},'
            '${viewbox.east.toStringAsFixed(5)},${viewbox.south.toStringAsFixed(5)}';
        if (bounded) params['bounded'] = '1';
      }
      if (countryCodes != null && countryCodes.isNotEmpty) {
        params['countrycodes'] = countryCodes;
      }

      final uri = Uri.parse(NavigationConfig.nominatimSearchUrl).replace(
        queryParameters: params,
      );
      final resp = await _http
          .get(uri, headers: _headers)
          .timeout(NavigationConfig.nominatimTimeout);
      if (resp.statusCode != 200) return const [];
      final decoded = jsonDecode(resp.body);
      if (decoded is! List) return const [];

      final out = <PlaceCandidate>[];
      for (final item in decoded) {
        if (item is! Map) continue;
        final lat = double.tryParse(item['lat']?.toString() ?? '');
        final lon = double.tryParse(item['lon']?.toString() ?? '');
        if (lat == null || lon == null) continue;
        final addr = (item['address'] as Map?)?.cast<String, dynamic>() ?? {};
        final city = (addr['city'] ??
                addr['town'] ??
                addr['village'] ??
                addr['suburb'] ??
                addr['state_district'] ??
                '')
            .toString()
            .trim();
        out.add(
          PlaceCandidate(
            displayName: (item['display_name'] ?? query).toString(),
            latitude: lat,
            longitude: lon,
            importance: (item['importance'] as num?)?.toDouble() ?? 0.0,
            category: (item['category'] ?? '').toString().toLowerCase(),
            type: (item['type'] ?? '').toString().toLowerCase(),
            city: city,
            state: (addr['state'] ?? '').toString().trim(),
            country: (addr['country_code'] ?? '').toString().toLowerCase(),
          ),
        );
      }
      return out;
    } catch (_) {
      return const [];
    }
  }

  Future<List<PlaceCandidate>> _rankAndGuardCandidates(
    List<PlaceCandidate> candidates, {
    required double? riderLat,
    required double? riderLon,
    required String riderCity,
    required String rawQuery,
  }) async {
    final cityNorm = riderCity.trim().toLowerCase();
    final queryTokens = _tokenize(rawQuery);
    final queryCategoryHints = _detectCategoryHints(queryTokens);

    final scored = <PlaceCandidate>[];
    for (final c in candidates) {
      double? distKm;
      if (riderLat != null && riderLon != null) {
        distKm = NavigationMath.haversineMeters(
              riderLat,
              riderLon,
              c.latitude,
              c.longitude,
            ) /
            1000.0;
      }

      final cityMatch = (cityNorm.isNotEmpty &&
              (c.city.toLowerCase() == cityNorm ||
                  c.displayName.toLowerCase().contains(cityNorm)))
          ? 1.0
          : 0.0;

      final distanceScore = distKm == null
          ? 0.0
          : math.exp(-distKm / NavigationConfig.placeSearchDistScaleKm);

      final importanceScore = c.importance.clamp(0.0, 1.0);

      double categoryScore = 0.0;
      if (queryCategoryHints.isNotEmpty &&
          (queryCategoryHints.contains(c.category) ||
              queryCategoryHints.contains(c.type))) {
        categoryScore = 1.0;
      }

      final nameTokens = _tokenize(c.displayName);
      final overlap = queryTokens.isEmpty
          ? 0.0
          : queryTokens.where(nameTokens.contains).length / queryTokens.length;

      final visits = _visitLookup == null ? 0 : await _visitLookup(c.displayName);
      final historyScore = visits <= 0 ? 0.0 : math.min(1.0, math.log(visits + 1) / math.log(6));

      final score = NavigationConfig.placeSearchWeightCity * cityMatch +
          NavigationConfig.placeSearchWeightDistance * distanceScore +
          NavigationConfig.placeSearchWeightImportance * importanceScore +
          NavigationConfig.placeSearchWeightCategory * categoryScore +
          NavigationConfig.placeSearchWeightName * overlap +
          NavigationConfig.placeSearchWeightHistory * historyScore;

      scored.add(
        c.copyWith(
          distanceKm: distKm,
          visits: visits,
          score: score,
        ),
      );
    }

    // Proximity guard: never pick a faraway namesake if a near candidate exists.
    final near = scored
        .where((c) => c.distanceKm != null && c.distanceKm! <= NavigationConfig.placeSearchNearKm)
        .toList();
    if (near.isNotEmpty) {
      final far = scored
          .where((c) => c.distanceKm == null || c.distanceKm! > NavigationConfig.placeSearchNearKm)
          .toList();
      near.sort((a, b) => b.score.compareTo(a.score));
      far.sort((a, b) => b.score.compareTo(a.score));
      return [...near, ...far];
    }

    scored.sort((a, b) => b.score.compareTo(a.score));
    return scored;
  }

  Future<GeocodedPlace?> _bestEffortGeocode(
    String raw,
    String resolved,
    String riderCity,
  ) async {
    final direct = await geocode(resolved);
    if (direct != null) return direct;
    if (riderCity.isNotEmpty && !resolved.toLowerCase().contains(riderCity.toLowerCase())) {
      final withCity = await geocode('$resolved, $riderCity');
      if (withCity != null) return withCity;
    }
    if (!resolved.toLowerCase().contains('hyderabad') &&
        !resolved.toLowerCase().contains('india')) {
      return geocode('$raw, ${NavigationConfig.regionHint}');
    }
    return null;
  }

  static List<PlaceCandidate> _mergeCandidates(
    List<PlaceCandidate> base,
    List<PlaceCandidate> incoming,
  ) {
    final result = List<PlaceCandidate>.from(base);
    for (final cand in incoming) {
      final dup = result.any(
        (existing) =>
            (existing.latitude - cand.latitude).abs() < 0.0005 &&
            (existing.longitude - cand.longitude).abs() < 0.0005,
      );
      if (!dup) result.add(cand);
    }
    return result;
  }

  static ({double west, double south, double east, double north}) _viewboxAround(
    double lat,
    double lon,
    double radiusKm,
  ) {
    final dLat = radiusKm / 111.0;
    final cosLat = math.max(0.2, math.cos(lat * math.pi / 180.0));
    final dLon = radiusKm / (111.0 * cosLat);
    return (
      west: lon - dLon,
      south: lat - dLat,
      east: lon + dLon,
      north: lat + dLat,
    );
  }

  static Set<String> _tokenize(String text) {
    return text
        .toLowerCase()
        .split(RegExp(r'[^a-z0-9]+'))
        .where((w) => w.length >= 2)
        .toSet();
  }

  static Set<String> _detectCategoryHints(Set<String> tokens) {
    final hints = <String>{};
    for (final token in tokens) {
      final cat = _categoryKeywords[token];
      if (cat != null) hints.addAll(cat);
    }
    return hints;
  }

  static void _putCache(
    Map<String, GeocodedPlace> cache,
    String key,
    GeocodedPlace value,
  ) {
    if (cache.length >= _cacheMax && !cache.containsKey(key)) {
      cache.remove(cache.keys.first);
    }
    cache[key] = value;
  }
}
