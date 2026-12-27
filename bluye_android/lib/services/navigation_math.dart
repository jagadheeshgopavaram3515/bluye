import 'dart:math' as math;

import '../models/navigation_models.dart';

/// Pure navigation math utilities ported faithfully from
/// `backend/navigation/navigation_state.py`.
class NavigationMath {
  NavigationMath._();

  static const double _earthRadiusM = 6371000.0;

  static double _degToRad(double deg) => deg * (math.pi / 180.0);

  /// Great-circle distance between two coordinates in meters.
  static double haversineMeters(
    double lat1,
    double lon1,
    double lat2,
    double lon2,
  ) {
    final p1 = _degToRad(lat1);
    final p2 = _degToRad(lat2);
    final dp = _degToRad(lat2 - lat1);
    final dl = _degToRad(lon2 - lon1);
    final a = math.sin(dp / 2) * math.sin(dp / 2) +
        math.cos(p1) * math.cos(p2) * math.sin(dl / 2) * math.sin(dl / 2);
    final clampedA = a.clamp(0.0, 1.0);
    return 2.0 * _earthRadiusM * math.atan2(math.sqrt(clampedA), math.sqrt(1.0 - clampedA));
  }

  /// Cumulative distance along [polyline] at each vertex index in meters.
  static List<double> cumulativeDistances(List<GeoPointCoord> polyline) {
    if (polyline.isEmpty) return const [];
    final out = <double>[0.0];
    for (var i = 1; i < polyline.length; i++) {
      final prev = polyline[i - 1];
      final cur = polyline[i];
      out.add(
        out.last +
            haversineMeters(prev.latitude, prev.longitude, cur.latitude, cur.longitude),
      );
    }
    return out;
  }

  /// Closest vertex index and deviation distance in meters from [polyline].
  static ({int index, double deviationM, double remainingM}) snapProgress(
    double lat,
    double lon,
    List<GeoPointCoord> polyline,
    List<double> cumDistances,
    double totalDistanceM,
  ) {
    if (polyline.isEmpty) {
      return (index: 0, deviationM: 0.0, remainingM: totalDistanceM);
    }
    var bestIndex = 0;
    var bestDist = double.infinity;
    for (var i = 0; i < polyline.length; i++) {
      final p = polyline[i];
      final d = haversineMeters(lat, lon, p.latitude, p.longitude);
      if (d < bestDist) {
        bestDist = d;
        bestIndex = i;
      }
    }

    // Also compute perpendicular distance to adjacent segments for tighter off-route detection.
    var minSegDist = bestDist;
    if (bestIndex > 0) {
      minSegDist = math.min(
        minSegDist,
        pointToSegmentMeters(lat, lon, polyline[bestIndex - 1], polyline[bestIndex]),
      );
    }
    if (bestIndex + 1 < polyline.length) {
      minSegDist = math.min(
        minSegDist,
        pointToSegmentMeters(lat, lon, polyline[bestIndex], polyline[bestIndex + 1]),
      );
    }

    final traveled = bestIndex < cumDistances.length ? cumDistances[bestIndex] : 0.0;
    final total = cumDistances.isNotEmpty && cumDistances.last > 0
        ? cumDistances.last
        : totalDistanceM;
    final remaining = math.max(0.0, total - traveled);
    return (index: bestIndex, deviationM: minSegDist, remainingM: remaining);
  }

  /// Approximate local equirectangular distance in meters from point P to segment AB.
  static double pointToSegmentMeters(
    double lat,
    double lon,
    GeoPointCoord a,
    GeoPointCoord b,
  ) {
    final cosLat = math.cos(_degToRad(lat));
    const metersPerDegLat = 111320.0;
    final metersPerDegLon = 111320.0 * math.max(0.1, cosLat);

    final ax = (a.longitude - lon) * metersPerDegLon;
    final ay = (a.latitude - lat) * metersPerDegLat;
    final bx = (b.longitude - lon) * metersPerDegLon;
    final by = (b.latitude - lat) * metersPerDegLat;

    final dx = bx - ax;
    final dy = by - ay;
    final lenSq = dx * dx + dy * dy;
    if (lenSq <= 1e-6) {
      return math.sqrt(ax * ax + ay * ay);
    }
    final t = (-(ax * dx + ay * dy) / lenSq).clamp(0.0, 1.0);
    final projX = ax + t * dx;
    final projY = ay + t * dy;
    return math.sqrt(projX * projX + projY * projY);
  }

  /// Format distance matching `navigation_state.py::fmt_distance`.
  static String fmtDistance(double? meters) {
    if (meters == null || meters.isNaN || meters < 0) return '--';
    if (meters < 50) return '${meters.round()} m';
    if (meters < 1000) return '${(meters / 10).round() * 10} m';
    return '${(meters / 1000.0).toStringAsFixed(1)} km';
  }

  /// Format duration matching `navigation_state.py::fmt_duration`.
  static String fmtDuration(double? seconds) {
    if (seconds == null || seconds.isNaN || seconds < 0) return '--';
    final totalMin = math.max(1, (seconds / 60.0).round());
    if (totalMin < 60) return '$totalMin min';
    final hrs = totalMin ~/ 60;
    final mins = totalMin % 60;
    if (mins == 0) return '$hrs hr';
    return '$hrs hr $mins min';
  }

  /// Format ETA arrival clock time (`h:mm AM/PM`).
  static String fmtClock(DateTime arrival) {
    final hour12 = arrival.hour % 12 == 0 ? 12 : arrival.hour % 12;
    final minute = arrival.minute.toString().padLeft(2, '0');
    final suffix = arrival.hour >= 12 ? 'PM' : 'AM';
    return '$hour12:$minute $suffix';
  }
}
