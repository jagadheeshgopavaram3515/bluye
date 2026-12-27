import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import '../config/navigation_config.dart';
import '../models/navigation_models.dart';
import 'navigation_math.dart';

enum OrsFailureReason {
  missingApiKey,
  unauthorized,
  rateLimited,
  noRoute,
  timeout,
  networkError,
  httpError,
  invalidResponse,
}

class OrsRouteResult {
  const OrsRouteResult({
    this.route,
    this.failureReason,
    this.errorMessage,
    this.httpStatus,
  });

  final NavRoute? route;
  final OrsFailureReason? failureReason;
  final String? errorMessage;
  final int? httpStatus;

  bool get isSuccess => route != null;
}

/// OpenRouteService directions + optional map-matching client ported from
/// `backend/navigation/route_engine.py` and `backend/navigation/map_matcher.py`.
class OrsClient {
  OrsClient({http.Client? httpClient}) : _http = httpClient ?? http.Client();

  final http.Client _http;

  Future<OrsRouteResult> calculateRoute({
    required double startLat,
    required double startLon,
    required GeocodedPlace destination,
    required String? apiKey,
    String? destinationLabel,
  }) async {
    final key = apiKey?.trim() ?? '';
    if (key.isEmpty) {
      return const OrsRouteResult(
        failureReason: OrsFailureReason.missingApiKey,
        errorMessage:
            'OpenRouteService API key is not configured. Add it in Bluye Settings.',
      );
    }

    try {
      final resp = await _http
          .post(
            Uri.parse(NavigationConfig.orsDirectionsUrl),
            headers: {
              'Authorization': key,
              'Content-Type': 'application/json',
              'Accept': 'application/json, application/geo+json',
            },
            body: jsonEncode({
              'coordinates': [
                [startLon, startLat],
                [destination.longitude, destination.latitude],
              ],
              'instructions': true,
            }),
          )
          .timeout(NavigationConfig.orsTimeout);

      if (resp.statusCode == 401 || resp.statusCode == 403) {
        return OrsRouteResult(
          failureReason: OrsFailureReason.unauthorized,
          httpStatus: resp.statusCode,
          errorMessage: 'OpenRouteService rejected the API key (HTTP ${resp.statusCode}).',
        );
      }
      if (resp.statusCode == 429) {
        return OrsRouteResult(
          failureReason: OrsFailureReason.rateLimited,
          httpStatus: resp.statusCode,
          errorMessage: 'OpenRouteService rate limit exceeded (HTTP 429).',
        );
      }
      if (resp.statusCode < 200 || resp.statusCode >= 300) {
        return OrsRouteResult(
          failureReason: OrsFailureReason.httpError,
          httpStatus: resp.statusCode,
          errorMessage: 'OpenRouteService request failed (HTTP ${resp.statusCode}).',
        );
      }

      final decoded = jsonDecode(resp.body);
      if (decoded is! Map<String, dynamic>) {
        return const OrsRouteResult(
          failureReason: OrsFailureReason.invalidResponse,
          errorMessage: 'Unexpected OpenRouteService JSON structure.',
        );
      }

      final features = decoded['features'];
      if (features is! List || features.isEmpty) {
        return const OrsRouteResult(
          failureReason: OrsFailureReason.noRoute,
          errorMessage: 'No driving route found between origin and destination.',
        );
      }

      final feature = features.first as Map;
      final geometry = (feature['geometry'] as Map?) ?? {};
      final rawCoords = geometry['coordinates'];
      if (rawCoords is! List || rawCoords.isEmpty) {
        return const OrsRouteResult(
          failureReason: OrsFailureReason.noRoute,
          errorMessage: 'ORS returned an empty route geometry.',
        );
      }

      final polyline = <GeoPointCoord>[];
      for (final pt in rawCoords) {
        if (pt is List && pt.length >= 2) {
          final lon = (pt[0] as num).toDouble();
          final lat = (pt[1] as num).toDouble();
          polyline.add(GeoPointCoord(lat, lon));
        }
      }
      if (polyline.isEmpty) {
        return const OrsRouteResult(
          failureReason: OrsFailureReason.noRoute,
          errorMessage: 'ORS returned zero valid route coordinates.',
        );
      }

      final props = (feature['properties'] as Map?) ?? {};
      final summary = (props['summary'] as Map?) ?? {};
      final segments = (props['segments'] as List?) ?? const [];

      final cum = NavigationMath.cumulativeDistances(polyline);
      final distance = (summary['distance'] as num?)?.toDouble() ??
          (cum.isNotEmpty ? cum.last : 0.0);
      final duration = (summary['duration'] as num?)?.toDouble() ?? 0.0;

      final steps = <RouteStep>[];
      for (final seg in segments) {
        if (seg is! Map) continue;
        final rawSteps = (seg['steps'] as List?) ?? const [];
        for (final s in rawSteps) {
          if (s is! Map) continue;
          final wps = (s['way_points'] as List?) ?? const [0, 0];
          final wpStart = wps.isNotEmpty ? (wps[0] as num).toInt() : 0;
          final wpEnd = wps.length > 1 ? (wps[1] as num).toInt() : wpStart;
          steps.add(
            RouteStep(
              instruction: (s['instruction'] ?? '').toString(),
              distance: (s['distance'] as num?)?.toDouble() ?? 0.0,
              duration: (s['duration'] as num?)?.toDouble() ?? 0.0,
              name: (s['name'] ?? '').toString(),
              wpStart: wpStart.clamp(0, polyline.length - 1),
              wpEnd: wpEnd.clamp(0, polyline.length - 1),
            ),
          );
        }
      }

      return OrsRouteResult(
        route: NavRoute(
          destination: destinationLabel?.trim().isNotEmpty == true
              ? destinationLabel!.trim()
              : destination.displayName,
          distance: distance,
          duration: duration,
          polyline: polyline,
          steps: steps,
          cumDistances: cum,
        ),
      );
    } on TimeoutException {
      return const OrsRouteResult(
        failureReason: OrsFailureReason.timeout,
        errorMessage: 'OpenRouteService route request timed out.',
      );
    } on FormatException {
      return const OrsRouteResult(
        failureReason: OrsFailureReason.invalidResponse,
        errorMessage: 'Failed to parse OpenRouteService response.',
      );
    } catch (exc) {
      return OrsRouteResult(
        failureReason: OrsFailureReason.networkError,
        errorMessage: 'OpenRouteService network failure: $exc',
      );
    }
  }

  /// Optional ORS `/snap` road-matching (disabled by default via
  /// [NavigationConfig.mapMatchEnabledDefault], matching `map_matcher.py`).
  Future<({GeoPointCoord point, bool snapped, double snapDistanceM})> snapToRoad({
    required double rawLat,
    required double rawLon,
    required String? apiKey,
    bool enabled = NavigationConfig.mapMatchEnabledDefault,
  }) async {
    final raw = GeoPointCoord(rawLat, rawLon);
    final key = apiKey?.trim() ?? '';
    if (!enabled || key.isEmpty) {
      return (point: raw, snapped: false, snapDistanceM: 0.0);
    }

    try {
      final resp = await _http
          .post(
            Uri.parse(NavigationConfig.orsSnapUrl),
            headers: {
              'Authorization': key,
              'Content-Type': 'application/json',
            },
            body: jsonEncode({
              'locations': [
                [rawLon, rawLat]
              ],
              'radius': NavigationConfig.mapMatchRadiusM.round(),
            }),
          )
          .timeout(NavigationConfig.orsSnapTimeout);
      if (resp.statusCode != 200) {
        return (point: raw, snapped: false, snapDistanceM: 0.0);
      }
      final decoded = jsonDecode(resp.body);
      if (decoded is! Map) {
        return (point: raw, snapped: false, snapDistanceM: 0.0);
      }
      final locs = decoded['locations'];
      if (locs is! List || locs.isEmpty || locs.first is! Map) {
        return (point: raw, snapped: false, snapDistanceM: 0.0);
      }
      final first = locs.first as Map;
      final coords = first['location'];
      if (coords is! List || coords.length < 2) {
        return (point: raw, snapped: false, snapDistanceM: 0.0);
      }
      final snappedLon = (coords[0] as num).toDouble();
      final snappedLat = (coords[1] as num).toDouble();
      final snapDist = NavigationMath.haversineMeters(
        rawLat,
        rawLon,
        snappedLat,
        snappedLon,
      );
      if (snapDist > NavigationConfig.mapMatchMaxSnapM) {
        return (point: raw, snapped: false, snapDistanceM: snapDist);
      }
      return (
        point: GeoPointCoord(snappedLat, snappedLon),
        snapped: true,
        snapDistanceM: snapDist,
      );
    } catch (_) {
      return (point: raw, snapped: false, snapDistanceM: 0.0);
    }
  }
}
