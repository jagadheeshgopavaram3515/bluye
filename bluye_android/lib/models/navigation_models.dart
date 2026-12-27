import '../config/navigation_config.dart';

enum GpsPermissionStatus {
  enabled,
  disabled,
  denied,
  unknown,
}

class GeoPointCoord {
  const GeoPointCoord(this.latitude, this.longitude);

  final double latitude;
  final double longitude;

  @override
  bool operator ==(Object other) =>
      other is GeoPointCoord &&
      other.latitude == latitude &&
      other.longitude == longitude;

  @override
  int get hashCode => Object.hash(latitude, longitude);
}

class LocationFix {
  const LocationFix({
    required this.connected,
    required this.status,
    this.permissionGranted = false,
    this.fineGranted = false,
    this.locationEnabled = false,
    this.latitude,
    this.longitude,
    this.accuracy,
    this.speed,
    this.heading,
    this.provider,
    this.timestampMs,
    this.error,
  });

  factory LocationFix.initial() => const LocationFix(
        connected: false,
        status: GpsPermissionStatus.unknown,
      );

  factory LocationFix.fromMap(Map<dynamic, dynamic> map) {
    final statusRaw = (map['status'] as String?) ?? 'unknown';
    final status = switch (statusRaw) {
      'enabled' => GpsPermissionStatus.enabled,
      'disabled' => GpsPermissionStatus.disabled,
      'denied' => GpsPermissionStatus.denied,
      _ => GpsPermissionStatus.unknown,
    };
    return LocationFix(
      connected: map['connected'] == true,
      status: status,
      permissionGranted: map['permissionGranted'] == true,
      fineGranted: map['fineGranted'] == true,
      locationEnabled: map['locationEnabled'] == true,
      latitude: (map['latitude'] as num?)?.toDouble(),
      longitude: (map['longitude'] as num?)?.toDouble(),
      accuracy: (map['accuracy'] as num?)?.toDouble(),
      speed: (map['speed'] as num?)?.toDouble(),
      heading: (map['heading'] as num?)?.toDouble(),
      provider: map['provider'] as String?,
      timestampMs: (map['timestampMs'] as num?)?.toInt(),
      error: map['error'] as String?,
    );
  }

  final bool connected;
  final GpsPermissionStatus status;
  final bool permissionGranted;
  final bool fineGranted;
  final bool locationEnabled;
  final double? latitude;
  final double? longitude;
  final double? accuracy;
  final double? speed;
  final double? heading;
  final String? provider;
  final int? timestampMs;
  final String? error;

  bool get hasCoordinate => latitude != null && longitude != null;

  bool get isWeak =>
      accuracy != null &&
      accuracy! > NavigationConfig.gpsWeakAccuracyThresholdM;

  LocationFix copyWith({
    bool? connected,
    GpsPermissionStatus? status,
    bool? permissionGranted,
    bool? fineGranted,
    bool? locationEnabled,
    double? latitude,
    double? longitude,
    double? accuracy,
    double? speed,
    double? heading,
    String? provider,
    int? timestampMs,
    String? error,
  }) {
    return LocationFix(
      connected: connected ?? this.connected,
      status: status ?? this.status,
      permissionGranted: permissionGranted ?? this.permissionGranted,
      fineGranted: fineGranted ?? this.fineGranted,
      locationEnabled: locationEnabled ?? this.locationEnabled,
      latitude: latitude ?? this.latitude,
      longitude: longitude ?? this.longitude,
      accuracy: accuracy ?? this.accuracy,
      speed: speed ?? this.speed,
      heading: heading ?? this.heading,
      provider: provider ?? this.provider,
      timestampMs: timestampMs ?? this.timestampMs,
      error: error,
    );
  }
}

class GeocodedPlace {
  const GeocodedPlace({
    required this.latitude,
    required this.longitude,
    required this.displayName,
  });

  final double latitude;
  final double longitude;
  final String displayName;
}

class PlaceCandidate {
  const PlaceCandidate({
    required this.displayName,
    required this.latitude,
    required this.longitude,
    this.importance = 0.0,
    this.category = '',
    this.type = '',
    this.city = '',
    this.state = '',
    this.country = '',
    this.distanceKm,
    this.visits = 0,
    this.score = 0.0,
  });

  final String displayName;
  final double latitude;
  final double longitude;
  final double importance;
  final String category;
  final String type;
  final String city;
  final String state;
  final String country;
  final double? distanceKm;
  final int visits;
  final double score;

  PlaceCandidate copyWith({
    double? distanceKm,
    int? visits,
    double? score,
  }) {
    return PlaceCandidate(
      displayName: displayName,
      latitude: latitude,
      longitude: longitude,
      importance: importance,
      category: category,
      type: type,
      city: city,
      state: state,
      country: country,
      distanceKm: distanceKm ?? this.distanceKm,
      visits: visits ?? this.visits,
      score: score ?? this.score,
    );
  }
}

class ClarificationOption {
  const ClarificationOption({
    required this.index,
    required this.label,
    required this.latitude,
    required this.longitude,
    required this.confidence,
    this.distanceKm,
  });

  final int index;
  final String label;
  final double latitude;
  final double longitude;
  final int confidence;
  final double? distanceKm;

  String get primaryTitle {
    final idx = label.indexOf(',');
    return idx == -1 ? label.trim() : label.substring(0, idx).trim();
  }

  String get secondarySubtitle {
    final idx = label.indexOf(',');
    return idx == -1 ? '' : label.substring(idx + 1).trim();
  }

  GeocodedPlace toGeocoded() => GeocodedPlace(
        latitude: latitude,
        longitude: longitude,
        displayName: label,
      );
}

class ClarificationState {
  const ClarificationState({
    required this.pending,
    this.query = '',
    this.options = const [],
  });

  static const empty = ClarificationState(pending: false);

  final bool pending;
  final String query;
  final List<ClarificationOption> options;
}

class PersonalPlace {
  const PersonalPlace({
    required this.slot,
    required this.name,
    required this.latitude,
    required this.longitude,
    this.aliases = const [],
    this.source = 'user',
    this.createdAtMs = 0,
    this.updatedAtMs = 0,
  });

  final String slot;
  final String name;
  final double latitude;
  final double longitude;
  final List<String> aliases;
  final String source;
  final int createdAtMs;
  final int updatedAtMs;

  GeocodedPlace toGeocoded() => GeocodedPlace(
        latitude: latitude,
        longitude: longitude,
        displayName: name,
      );
}

class RouteStep {
  const RouteStep({
    required this.instruction,
    required this.distance,
    required this.duration,
    this.name = '',
    required this.wpStart,
    required this.wpEnd,
  });

  final String instruction;
  final double distance;
  final double duration;
  final String name;
  final int wpStart;
  final int wpEnd;
}

class NavRoute {
  const NavRoute({
    required this.destination,
    required this.distance,
    required this.duration,
    required this.polyline,
    required this.steps,
    required this.cumDistances,
    this.originRaw,
    this.originSnapped,
  });

  final String destination;
  final double distance;
  final double duration;
  final List<GeoPointCoord> polyline;
  final List<RouteStep> steps;
  final List<double> cumDistances;
  final GeoPointCoord? originRaw;
  final GeoPointCoord? originSnapped;

  NavRoute copyWithOrigins({
    GeoPointCoord? originRaw,
    GeoPointCoord? originSnapped,
  }) {
    return NavRoute(
      destination: destination,
      distance: distance,
      duration: duration,
      polyline: polyline,
      steps: steps,
      cumDistances: cumDistances,
      originRaw: originRaw ?? this.originRaw,
      originSnapped: originSnapped ?? this.originSnapped,
    );
  }
}

enum RoutePhase {
  idle,
  searching,
  routing,
  active,
  arrived,
  error,
}

class NavigationSnapshot {
  const NavigationSnapshot({
    required this.active,
    required this.phase,
    this.destination = '',
    this.distanceM = 0.0,
    this.distanceText = '--',
    this.remainingM = 0.0,
    this.remainingText = '--',
    this.durationS = 0.0,
    this.remainingS = 0.0,
    this.etaText = '--',
    this.etaClock = '--',
    this.progress = 0.0,
    this.nextStepText = '',
    this.nextStepDistanceText = '--',
    this.nextStepStreet = '',
    this.currentStepIndex = 0,
    this.steps = const [],
    this.polyline = const [],
    this.completedIndex = 0,
    this.offRoute = false,
    this.routeDeviationM,
    this.arrived = false,
    this.destinationDistanceM,
    this.originRaw,
    this.originSnapped,
    this.routeStatus = 'IDLE',
    this.errorMessage,
    this.speedKmh = 0.0,
  });

  static const idle = NavigationSnapshot(
    active: false,
    phase: RoutePhase.idle,
    routeStatus: 'IDLE',
  );

  final bool active;
  final RoutePhase phase;
  final String destination;
  final double distanceM;
  final String distanceText;
  final double remainingM;
  final String remainingText;
  final double durationS;
  final double remainingS;
  final String etaText;
  final String etaClock;
  final double progress;
  final String nextStepText;
  final String nextStepDistanceText;
  final String nextStepStreet;
  final int currentStepIndex;
  final List<RouteStep> steps;
  final List<GeoPointCoord> polyline;
  final int completedIndex;
  final bool offRoute;
  final double? routeDeviationM;
  final bool arrived;
  final double? destinationDistanceM;
  final GeoPointCoord? originRaw;
  final GeoPointCoord? originSnapped;
  final String routeStatus;
  final String? errorMessage;
  final double speedKmh;
}
