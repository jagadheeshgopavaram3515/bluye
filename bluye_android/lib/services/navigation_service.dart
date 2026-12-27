import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/foundation.dart';

import '../config/navigation_config.dart';
import '../models/navigation_models.dart';
import 'credential_store.dart';
import 'location_bridge.dart';
import 'navigation_math.dart';
import 'nominatim_geocoder.dart';
import 'ors_client.dart';
import 'personal_places_store.dart';

/// Single authoritative Bluye navigation state owner ported from
/// `backend/navigation/navigation_state.py` and `route_manager.py`.
///
/// Owns GPS stream state, follow/manual map camera state, personal places,
/// destination resolution, clarification choices, ORS route calculation,
/// off-route/arrival detection, and cancellation (`latest wins`).
class NavigationService extends ChangeNotifier {
  NavigationService({
    required LocationSource locationSource,
    required this._geocoder,
    required OrsClient orsClient,
    required PersonalPlacesStore placesStore,
    required CredentialStore credentialStore,
    this.onAnnouncement,
    DateTime Function()? clock,
  }) : _location = locationSource,
       _ors = orsClient,
       _places = placesStore,
       _credentials = credentialStore,
       _clock = clock ?? DateTime.now;

  final LocationSource _location;
  final NominatimGeocoder _geocoder;
  final OrsClient _ors;
  final PersonalPlacesStore _places;
  final CredentialStore _credentials;
  final void Function(String message)? onAnnouncement;
  final DateTime Function() _clock;

  StreamSubscription<LocationFix>? _locationSub;
  LocationFix _gps = LocationFix.initial();
  NavRoute? _activeRoute;
  NavigationSnapshot _snapshot = NavigationSnapshot.idle;
  ClarificationState _clarification = ClarificationState.empty;
  Map<String, PersonalPlace> _personalPlaces = {};
  bool _hasOrsKey = false;
  bool _followMode = true;
  bool _mapMatchEnabled = NavigationConfig.mapMatchEnabledDefault;
  bool _initialized = false;

  int _routeSeq = 0;
  DateTime? _lastRerouteAt;
  String? _lastAnnouncedStep;
  double _smoothedSpeedKmh = 0.0;

  double get smoothedSpeedKmh {
    if (!_gps.connected || !_gps.hasCoordinate) return 0.0;
    final ts = _gps.timestampMs;
    if (ts != null) {
      final ageMs = DateTime.now().millisecondsSinceEpoch - ts;
      if (ageMs > 12000) return 0.0;
    }
    return _smoothedSpeedKmh;
  }

  LocationFix get gps => _gps;
  NavigationSnapshot get snapshot => _snapshot;
  ClarificationState get clarification => _clarification;
  Map<String, PersonalPlace> get personalPlaces => _personalPlaces;
  bool get hasOrsKey => _hasOrsKey;
  bool get followMode => _followMode;
  bool get mapMatchEnabled => _mapMatchEnabled;
  bool get initialized => _initialized;

  GeoPointCoord get mapCenter {
    if (_gps.hasCoordinate) {
      return GeoPointCoord(_gps.latitude!, _gps.longitude!);
    }
    return const GeoPointCoord(
      NavigationConfig.fallbackCenterLat,
      NavigationConfig.fallbackCenterLon,
    );
  }

  Future<void> initialize({bool requestPermissionOnStart = true}) async {
    await _places.init();
    _personalPlaces = await _places.getAll();
    _hasOrsKey = await _credentials.hasOrsApiKey();

    _locationSub ??= _location.stream.listen(_onLocationFix);
    var status = await _location.getStatus();
    if (!status.permissionGranted && requestPermissionOnStart) {
      final res = await _location.requestPermission();
      status = res.fix;
    }
    _gps = status;

    if (status.permissionGranted && status.locationEnabled) {
      await _location.startUpdates(
        intervalMs: NavigationConfig.gpsIntervalMs,
        distanceM: NavigationConfig.gpsDistanceFilterM,
      );
      final current = await _location.getCurrentLocation();
      if (current.hasCoordinate) {
        _gps = current;
      }
    }

    _initialized = true;
    _recomputeSnapshot();
    notifyListeners();
  }

  void setFollowMode(bool follow) {
    if (_followMode == follow) return;
    _followMode = follow;
    notifyListeners();
  }

  void setMapMatchEnabled(bool enabled) {
    if (_mapMatchEnabled == enabled) return;
    _mapMatchEnabled = enabled;
    notifyListeners();
  }

  Future<void> requestLocationPermission() async {
    final res = await _location.requestPermission();
    _gps = res.fix;
    if (res.granted && _gps.locationEnabled) {
      await _location.startUpdates(
        intervalMs: NavigationConfig.gpsIntervalMs,
        distanceM: NavigationConfig.gpsDistanceFilterM,
      );
      final cur = await _location.getCurrentLocation();
      if (cur.hasCoordinate) _gps = cur;
    }
    _recomputeSnapshot();
    notifyListeners();
  }

  Future<void> refreshGpsStatus() async {
    final status = await _location.getStatus();
    _gps = status;
    if (status.permissionGranted && status.locationEnabled) {
      await _location.startUpdates(
        intervalMs: NavigationConfig.gpsIntervalMs,
        distanceM: NavigationConfig.gpsDistanceFilterM,
      );
    }
    _recomputeSnapshot();
    notifyListeners();
  }

  Future<void> openLocationSettings() => _location.openLocationSettings();

  Future<void> openAppSettings() => _location.openAppSettings();

  Future<void> saveOrsApiKey(String apiKey) async {
    await _credentials.setOrsApiKey(apiKey);
    _hasOrsKey = await _credentials.hasOrsApiKey();
    notifyListeners();
  }

  Future<void> clearOrsApiKey() async {
    await _credentials.clearOrsApiKey();
    _hasOrsKey = await _credentials.hasOrsApiKey();
    notifyListeners();
  }

  Future<PersonalPlace> savePersonalPlace({
    required String slot,
    required String name,
    required double latitude,
    required double longitude,
  }) async {
    final saved = await _places.setPlace(
      slot: slot,
      name: name,
      latitude: latitude,
      longitude: longitude,
    );
    _personalPlaces = await _places.getAll();
    notifyListeners();
    return saved;
  }

  Future<bool> deletePersonalPlace(String slot) async {
    final removed = await _places.delete(slot);
    _personalPlaces = await _places.getAll();
    notifyListeners();
    return removed;
  }

  /// Resolve [rawQuery] using Personal Places -> Nominatim aliases/search ->
  /// clarification candidates -> ORS Directions.
  Future<bool> navigateToQuery(String rawQuery) async {
    final query = rawQuery.trim();
    if (query.isEmpty) return false;

    final seq = ++_routeSeq;
    _activeRoute = null;
    _clarification = ClarificationState.empty;
    _lastAnnouncedStep = null;

    if (!_gps.permissionGranted) {
      _setError('Location permission denied. Grant GPS access to navigate.');
      return false;
    }
    if (!_gps.locationEnabled) {
      _setError('GPS is turned off on this device. Enable Location services.');
      return false;
    }
    if (!_gps.connected || !_gps.hasCoordinate) {
      _setError('Waiting for live GPS fix before starting navigation.');
      return false;
    }

    _snapshot = NavigationSnapshot(
      active: false,
      phase: RoutePhase.searching,
      destination: query,
      routeStatus: 'SEARCHING',
    );
    notifyListeners();

    // Step 1: Personal places shortcut (matches route_manager + personal_places).
    GeocodedPlace? target = await _places.matchText(query);
    if (seq != _routeSeq) return false;

    List<ClarificationOption> clarifyOptions = const [];
    if (target == null) {
      final resolution = await _geocoder.searchAndSelect(
        query,
        riderLat: _gps.latitude,
        riderLon: _gps.longitude,
      );
      if (seq != _routeSeq) return false;
      target = resolution.selected;
      clarifyOptions = resolution.clarificationOptions;
      if (target == null) {
        _setError(resolution.error ?? 'Could not locate "$query".');
        return false;
      }
    }

    if (clarifyOptions.length > 1) {
      _clarification = ClarificationState(
        pending: true,
        query: query,
        options: clarifyOptions,
      );
    }

    return _routeToGeocoded(
      label: target.displayName,
      destination: target,
      seq: seq,
    );
  }

  /// Switch route to one of the recorded [ClarificationOption] choices.
  Future<bool> chooseClarification(int index) async {
    if (!_clarification.pending) return false;
    ClarificationOption? picked;
    for (final opt in _clarification.options) {
      if (opt.index == index) {
        picked = opt;
        break;
      }
    }
    if (picked == null) return false;

    final seq = ++_routeSeq;
    _clarification = ClarificationState.empty;
    return _routeToGeocoded(
      label: picked.primaryTitle,
      destination: picked.toGeocoded(),
      seq: seq,
    );
  }

  void dismissClarification() {
    if (!_clarification.pending) return;
    _clarification = ClarificationState.empty;
    notifyListeners();
  }

  Future<bool> navigateToPersonalSlot(String slot) async {
    final place = _personalPlaces[PersonalPlacesStore.normaliseSlot(slot)];
    if (place == null) {
      _setError('No saved coordinates for "$slot".');
      return false;
    }
    final seq = ++_routeSeq;
    _clarification = ClarificationState.empty;
    return _routeToGeocoded(
      label: place.name,
      destination: place.toGeocoded(),
      seq: seq,
    );
  }

  Future<bool> _routeToGeocoded({
    required String label,
    required GeocodedPlace destination,
    required int seq,
  }) async {
    if (!_gps.connected || !_gps.hasCoordinate) {
      _setError('Waiting for live GPS fix before routing.');
      return false;
    }

    final orsKey = await _credentials.getOrsApiKey();
    _hasOrsKey = orsKey != null && orsKey.isNotEmpty;
    if (seq != _routeSeq) return false;

    _snapshot = NavigationSnapshot(
      active: false,
      phase: RoutePhase.routing,
      destination: label,
      routeStatus: 'ROUTING',
    );
    notifyListeners();

    final rawLat = _gps.latitude!;
    final rawLon = _gps.longitude!;
    final snapped = await _ors.snapToRoad(
      rawLat: rawLat,
      rawLon: rawLon,
      apiKey: orsKey,
      enabled: _mapMatchEnabled,
    );
    if (seq != _routeSeq) return false;

    final res = await _ors.calculateRoute(
      startLat: snapped.point.latitude,
      startLon: snapped.point.longitude,
      destination: destination,
      apiKey: orsKey,
      destinationLabel: label,
    );
    if (seq != _routeSeq) return false;

    if (!res.isSuccess || res.route == null) {
      _setError(res.errorMessage ?? 'Unable to compute route.');
      return false;
    }

    _activeRoute = res.route!.copyWithOrigins(
      originRaw: GeoPointCoord(rawLat, rawLon),
      originSnapped: snapped.point,
    );
    _followMode = true;
    await _places.recordVisit(destination.displayName);
    _recomputeSnapshot();
    _announceRouteStart();
    notifyListeners();
    return true;
  }

  void cancelRoute() {
    ++_routeSeq;
    _activeRoute = null;
    _clarification = ClarificationState.empty;
    _lastAnnouncedStep = null;
    _snapshot = NavigationSnapshot.idle;
    notifyListeners();
  }

  void _onLocationFix(LocationFix fix) {
    _gps = fix;
    final rawMs = fix.speed;
    if (rawMs != null && rawMs > 0) {
      final rawKmh = rawMs * 3.6;
      if (rawKmh < 1.5) {
        _smoothedSpeedKmh = 0.0;
      } else {
        _smoothedSpeedKmh = _smoothedSpeedKmh == 0.0
            ? rawKmh
            : (_smoothedSpeedKmh * 0.65 + rawKmh * 0.35);
      }
    } else {
      _smoothedSpeedKmh = 0.0;
    }
    _recomputeSnapshot();
    _checkMonitorTransitions();
    notifyListeners();
  }

  void _setError(String message) {
    _activeRoute = null;
    _snapshot = NavigationSnapshot(
      active: false,
      phase: RoutePhase.error,
      routeStatus: 'ERROR',
      errorMessage: message,
    );
    notifyListeners();
  }

  void _recomputeSnapshot() {
    final route = _activeRoute;
    if (route == null) {
      if (_snapshot.phase != RoutePhase.searching &&
          _snapshot.phase != RoutePhase.routing &&
          _snapshot.phase != RoutePhase.error &&
          _snapshot.phase != RoutePhase.arrived) {
        _snapshot = NavigationSnapshot.idle;
      }
      return;
    }

    if (!_gps.hasCoordinate) {
      _snapshot = NavigationSnapshot(
        active: true,
        phase: RoutePhase.active,
        destination: route.destination,
        distanceM: route.distance,
        distanceText: NavigationMath.fmtDistance(route.distance),
        remainingM: route.distance,
        remainingText: NavigationMath.fmtDistance(route.distance),
        durationS: route.duration,
        remainingS: route.duration,
        etaText: NavigationMath.fmtDuration(route.duration),
        etaClock: NavigationMath.fmtClock(
          _clock().add(Duration(seconds: route.duration.round())),
        ),
        polyline: route.polyline,
        steps: route.steps,
        originRaw: route.originRaw,
        originSnapped: route.originSnapped,
        routeStatus: 'ACTIVE',
      );
      return;
    }

    final lat = _gps.latitude!;
    final lon = _gps.longitude!;
    final snapped = NavigationMath.snapProgress(
      lat,
      lon,
      route.polyline,
      route.cumDistances,
      route.distance,
    );

    final total = route.distance > 0
        ? route.distance
        : (route.cumDistances.isNotEmpty ? route.cumDistances.last : 1.0);
    final ratio = total > 0 ? (snapped.remainingM / total).clamp(0.0, 1.0) : 0.0;
    final remainingS = route.duration * ratio;
    final progress = (1.0 - ratio).clamp(0.0, 1.0);

    final destPt = route.polyline.last;
    final destDistM = NavigationMath.haversineMeters(
      lat,
      lon,
      destPt.latitude,
      destPt.longitude,
    );

    final arrived = destDistM <= NavigationConfig.arrivalRadiusM;
    final offRoute =
        !arrived && snapped.deviationM > NavigationConfig.offRouteThresholdM;

    var stepIndex = 0;
    if (route.steps.isNotEmpty) {
      for (var i = 0; i < route.steps.length; i++) {
        if (snapped.index <= route.steps[i].wpEnd) {
          stepIndex = i;
          break;
        }
        stepIndex = i;
      }
    }

    final curStep = route.steps.isNotEmpty ? route.steps[stepIndex] : null;
    double? nextStepRemainM;
    if (curStep != null && snapped.index < route.cumDistances.length) {
      final wpEnd = curStep.wpEnd.clamp(0, route.cumDistances.length - 1);
      final delta = route.cumDistances[wpEnd] - route.cumDistances[snapped.index];
      nextStepRemainM = delta > 0 ? delta : curStep.distance;
    }

    final speedKmh = _gps.speed != null && _gps.speed! > 0
        ? _gps.speed! * 3.6
        : 0.0;

    _snapshot = NavigationSnapshot(
      active: !arrived,
      phase: arrived ? RoutePhase.arrived : RoutePhase.active,
      destination: route.destination,
      distanceM: route.distance,
      distanceText: NavigationMath.fmtDistance(route.distance),
      remainingM: snapped.remainingM,
      remainingText: NavigationMath.fmtDistance(snapped.remainingM),
      durationS: route.duration,
      remainingS: remainingS,
      etaText: NavigationMath.fmtDuration(remainingS),
      etaClock: NavigationMath.fmtClock(
        _clock().add(Duration(seconds: math.max(1, remainingS.round()))),
      ),
      progress: arrived ? 1.0 : progress,
      nextStepText: curStep?.instruction ?? '',
      nextStepDistanceText: NavigationMath.fmtDistance(nextStepRemainM),
      nextStepStreet: curStep?.name ?? '',
      currentStepIndex: stepIndex,
      steps: route.steps,
      polyline: route.polyline,
      completedIndex: snapped.index,
      offRoute: offRoute,
      routeDeviationM: snapped.deviationM,
      arrived: arrived,
      destinationDistanceM: destDistM,
      originRaw: route.originRaw,
      originSnapped: route.originSnapped,
      routeStatus: arrived
          ? 'ARRIVED'
          : (offRoute ? 'OFF_ROUTE' : 'ACTIVE'),
      speedKmh: speedKmh,
    );

    if (curStep != null && curStep.instruction.isNotEmpty) {
      final stepKey = '$stepIndex:${curStep.instruction}';
      if (stepKey != _lastAnnouncedStep && !arrived) {
        _lastAnnouncedStep = stepKey;
        final distLabel = NavigationMath.fmtDistance(nextStepRemainM);
        onAnnouncement?.call('In $distLabel, ${curStep.instruction}');
      }
    }
  }

  void _checkMonitorTransitions() {
    final route = _activeRoute;
    if (route == null) return;

    if (_snapshot.arrived) {
      final destName = route.destination;
      _activeRoute = null;
      onAnnouncement?.call('You have arrived at $destName.');
      return;
    }

    final deviation = _snapshot.routeDeviationM;
    if (deviation != null &&
        deviation >= NavigationConfig.rerouteThresholdM &&
        route.polyline.isNotEmpty) {
      final now = _clock();
      final elapsed = _lastRerouteAt == null
          ? double.infinity
          : now.difference(_lastRerouteAt!).inMilliseconds / 1000.0;
      if (elapsed >= NavigationConfig.rerouteCooldownS) {
        _lastRerouteAt = now;
        final destPoint = route.polyline.last;
        final destLabel = route.destination;
        final seq = ++_routeSeq;
        onAnnouncement?.call('Off route. Recalculating route to $destLabel.');
        unawaited(
          _routeToGeocoded(
            label: destLabel,
            destination: GeocodedPlace(
              latitude: destPoint.latitude,
              longitude: destPoint.longitude,
              displayName: destLabel,
            ),
            seq: seq,
          ),
        );
      }
    }
  }

  void _announceRouteStart() {
    if (_activeRoute == null) return;
    onAnnouncement?.call(
      'Starting route to ${_activeRoute!.destination}. '
      '${NavigationMath.fmtDistance(_activeRoute!.distance)}, '
      'about ${NavigationMath.fmtDuration(_activeRoute!.duration)}.',
    );
  }

  @override
  void dispose() {
    _locationSub?.cancel();
    _locationSub = null;
    _location.dispose();
    unawaited(_places.close());
    super.dispose();
  }
}
