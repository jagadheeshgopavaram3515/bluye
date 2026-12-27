import 'dart:convert';

import 'package:http/http.dart' as http;

import 'credential_store.dart';
import 'weather_service.dart';

class RealtimeSearchResultItem {
  const RealtimeSearchResultItem({
    required this.title,
    required this.url,
    required this.snippet,
    required this.source,
  });

  final String title;
  final String url;
  final String snippet;
  final String source;
}

class RealtimeSearchOutcome {
  const RealtimeSearchOutcome({
    required this.handled,
    required this.provider,
    this.items = const [],
    this.summaryContext = '',
    this.error,
  });

  final bool handled;
  final String provider;
  final List<RealtimeSearchResultItem> items;
  final String summaryContext;
  final String? error;
}

/// Port of `backend/assistant/realtime/query.py` and `providers.py`:
/// - Detects live/current information requests (news, weather, prices, scores,
///   latest updates, "what happened today", "search ...")
/// - Routes Weather to Open-Meteo for real GPS coordinates
/// - Routes general/news/reviews/prices to SerpAPI (`SERPAPI_KEY` from
///   Keystore) with DuckDuckGo Instant Answer fallback
class RealtimeSearchService {
  RealtimeSearchService({
    required CredentialStore credentialStore,
    required WeatherService weatherService,
    http.Client? httpClient,
  })  : _credentials = credentialStore,
        _weather = weatherService,
        _http = httpClient ?? http.Client();

  static const String serpApiKeyName = 'serpapi_key';

  final CredentialStore _credentials;
  final WeatherService _weather;
  final http.Client _http;

  static final RegExp _weatherRe = RegExp(
    r'\b(?:weather|temperature|forecast|rain)\b|వాతావరణ|వర్షం|ఉష్ణోగ్రత|मौसम|तापमान',
    caseSensitive: false,
  );
  static final RegExp _realtimeRe = RegExp(
    r'\b(?:latest|current|recent(?:ly)?|trending|today(?:\x27s)?|news|headlines?|'
    r'happened|breaking|updates?|score|won|winner|price|rate|cost|reviews?|'
    r'search(?:\s+for)?|find\s+information\s+about|look\s+up)\b|'
    r'తాజా|వార్త|న్యూస్|ఈరోజు|ఇప్పుడు|समाचार|खबर|आज|ताज़ा',
    caseSensitive: false,
  );

  static bool isWeatherQuery(String text) => _weatherRe.hasMatch(text);
  static bool requiresRealtime(String text) =>
      _weatherRe.hasMatch(text) || _realtimeRe.hasMatch(text);

  Future<RealtimeSearchOutcome> searchIfApplicable(
    String userText, {
    double? latitude,
    double? longitude,
  }) async {
    final q = userText.trim();
    if (q.isEmpty || !requiresRealtime(q)) {
      return const RealtimeSearchOutcome(handled: false, provider: 'none');
    }

    if (isWeatherQuery(q) && latitude != null && longitude != null) {
      final w = await _weather.fetchCurrent(
        latitude: latitude,
        longitude: longitude,
        force: true,
      );
      if (w != null) {
        final ctx =
            'Live GPS weather right now: ${w.temperatureC.toStringAsFixed(1)}°C, ${w.summary}.';
        return RealtimeSearchOutcome(
          handled: true,
          provider: 'open-meteo',
          items: [
            RealtimeSearchResultItem(
              title: 'Current Weather',
              url: 'https://open-meteo.com',
              snippet: ctx,
              source: 'open-meteo',
            ),
          ],
          summaryContext: ctx,
        );
      }
    }

    final cleanedQuery = q
        .replaceFirst(
          RegExp(
            r'^(?:hey\s+bluye[,\s]+)?(?:search(?:\s+for)?|find\s+information\s+about|look\s+up)\s+',
            caseSensitive: false,
          ),
          '',
        )
        .trim();

    final serpKey = await _credentials.getSecret(serpApiKeyName);
    if (serpKey != null && serpKey.isNotEmpty) {
      final serp = await _searchSerpApi(cleanedQuery, serpKey);
      if (serp.items.isNotEmpty || serp.error == null) return serp;
    }

    return _searchDuckDuckGo(cleanedQuery);
  }

  Future<RealtimeSearchOutcome> _searchSerpApi(
    String query,
    String apiKey,
  ) async {
    try {
      final uri = Uri.parse('https://serpapi.com/search.json').replace(
        queryParameters: {
          'engine': 'google',
          'q': query,
          'api_key': apiKey,
          'num': '5',
        },
      );
      final resp = await _http.get(uri).timeout(const Duration(seconds: 7));
      if (resp.statusCode != 200) {
        return RealtimeSearchOutcome(
          handled: true,
          provider: 'serpapi',
          error: 'SerpAPI HTTP ${resp.statusCode}',
        );
      }
      final decoded = jsonDecode(resp.body);
      if (decoded is! Map) {
        return const RealtimeSearchOutcome(
          handled: true,
          provider: 'serpapi',
          error: 'Invalid SerpAPI payload',
        );
      }

      final items = <RealtimeSearchResultItem>[];
      final organic = decoded['organic_results'];
      if (organic is List) {
        for (final r in organic.take(4)) {
          if (r is! Map) continue;
          final title = (r['title'] ?? '').toString().trim();
          final link = (r['link'] ?? '').toString().trim();
          final snippet = (r['snippet'] ?? '').toString().trim();
          if (title.isEmpty && snippet.isEmpty) continue;
          items.add(
            RealtimeSearchResultItem(
              title: title,
              url: link,
              snippet: snippet,
              source: Uri.tryParse(link)?.host.replaceFirst('www.', '') ?? 'web',
            ),
          );
        }
      }
      final ctx = items.map((e) => '${e.title}: ${e.snippet}').join('\n');
      return RealtimeSearchOutcome(
        handled: true,
        provider: 'serpapi',
        items: items,
        summaryContext: ctx,
      );
    } catch (exc) {
      return RealtimeSearchOutcome(
        handled: true,
        provider: 'serpapi',
        error: 'SerpAPI error: $exc',
      );
    }
  }

  Future<RealtimeSearchOutcome> _searchDuckDuckGo(String query) async {
    try {
      final uri = Uri.parse('https://api.duckduckgo.com/').replace(
        queryParameters: {
          'q': query,
          'format': 'json',
          'no_html': '1',
          'skip_disambig': '1',
        },
      );
      final resp = await _http.get(uri).timeout(const Duration(seconds: 7));
      if (resp.statusCode != 200) {
        return RealtimeSearchOutcome(
          handled: true,
          provider: 'duckduckgo',
          error: 'Realtime search HTTP ${resp.statusCode}',
        );
      }
      final decoded = jsonDecode(resp.body);
      if (decoded is! Map) {
        return const RealtimeSearchOutcome(
          handled: true,
          provider: 'duckduckgo',
          error: 'No realtime results available.',
        );
      }
      final items = <RealtimeSearchResultItem>[];
      final abs = (decoded['AbstractText'] ?? '').toString().trim();
      final heading = (decoded['Heading'] ?? query).toString().trim();
      final url = (decoded['AbstractURL'] ?? '').toString().trim();
      if (abs.isNotEmpty) {
        items.add(
          RealtimeSearchResultItem(
            title: heading,
            url: url,
            snippet: abs,
            source: 'duckduckgo',
          ),
        );
      }
      final related = decoded['RelatedTopics'];
      if (related is List) {
        for (final t in related.take(3)) {
          if (t is Map && t['Text'] != null) {
            items.add(
              RealtimeSearchResultItem(
                title: heading,
                url: (t['FirstURL'] ?? '').toString(),
                snippet: t['Text'].toString(),
                source: 'duckduckgo',
              ),
            );
          }
        }
      }
      if (items.isEmpty) {
        return const RealtimeSearchOutcome(
          handled: true,
          provider: 'duckduckgo',
          error:
              'No live results returned (add SERPAPI_KEY in Settings for full Google news/search).',
        );
      }
      return RealtimeSearchOutcome(
        handled: true,
        provider: 'duckduckgo',
        items: items,
        summaryContext: items.map((e) => '${e.title}: ${e.snippet}').join('\n'),
      );
    } catch (exc) {
      return RealtimeSearchOutcome(
        handled: true,
        provider: 'duckduckgo',
        error: 'Realtime search network failure: $exc',
      );
    }
  }
}
