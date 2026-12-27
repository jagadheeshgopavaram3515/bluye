import 'dart:convert';

import 'package:http/http.dart' as http;

class WeatherSnapshot {
  const WeatherSnapshot({
    required this.temperatureC,
    required this.weatherCode,
    required this.summary,
  });

  final double temperatureC;
  final int weatherCode;
  final String summary;
}

/// Fetches real current weather/temperature from Open-Meteo for the device's
/// actual GPS coordinates (cached for 15 minutes; never hardcoded).
class WeatherService {
  WeatherService({http.Client? httpClient})
      : _http = httpClient ?? http.Client();

  final http.Client _http;
  WeatherSnapshot? _cached;
  DateTime? _cachedAt;

  Future<WeatherSnapshot?> fetchCurrent({
    required double latitude,
    required double longitude,
    bool force = false,
  }) async {
    if (!force &&
        _cached != null &&
        _cachedAt != null &&
        DateTime.now().difference(_cachedAt!) < const Duration(minutes: 15)) {
      return _cached;
    }

    try {
      final uri = Uri.parse(
        'https://api.open-meteo.com/v1/forecast'
        '?latitude=${latitude.toStringAsFixed(4)}'
        '&longitude=${longitude.toStringAsFixed(4)}'
        '&current=temperature_2m,weather_code',
      );
      final resp = await _http.get(uri).timeout(const Duration(seconds: 6));
      if (resp.statusCode != 200) return _cached;
      final decoded = jsonDecode(resp.body);
      if (decoded is! Map) return _cached;
      final cur = decoded['current'];
      if (cur is! Map) return _cached;
      final temp = (cur['temperature_2m'] as num?)?.toDouble();
      final code = (cur['weather_code'] as num?)?.toInt() ?? 0;
      if (temp == null) return _cached;
      final snap = WeatherSnapshot(
        temperatureC: temp,
        weatherCode: code,
        summary: _describeCode(code),
      );
      _cached = snap;
      _cachedAt = DateTime.now();
      return snap;
    } catch (_) {
      return _cached;
    }
  }

  static String _describeCode(int code) {
    if (code == 0) return 'Clear';
    if (code <= 3) return 'Partly cloudy';
    if (code <= 48) return 'Foggy';
    if (code <= 67) return 'Rain';
    if (code <= 77) return 'Snow';
    if (code <= 82) return 'Showers';
    return 'Thunderstorm';
  }
}
