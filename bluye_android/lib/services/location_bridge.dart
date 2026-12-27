import 'dart:async';

import 'package:flutter/services.dart';

import '../config/navigation_config.dart';
import '../models/navigation_models.dart';

/// Abstraction so [NavigationService] and widget tests can consume location
/// cleanly from either the Kotlin native bridge or a test fake.
abstract class LocationSource {
  Stream<LocationFix> get stream;
  LocationFix get latest;
  Future<LocationFix> getStatus();
  Future<({bool granted, bool fineGranted, bool permanentlyDenied, LocationFix fix})>
      requestPermission();
  Future<LocationFix> getCurrentLocation();
  Future<void> startUpdates({int intervalMs, double distanceM});
  Future<void> stopUpdates();
  Future<void> openLocationSettings();
  Future<void> openAppSettings();
  void dispose();
}

/// Typed Dart bridge over Kotlin `LocationBridge` (`bluye/location` +
/// `bluye/location_stream`).
class NativeLocationBridge implements LocationSource {
  NativeLocationBridge({
    MethodChannel? methodChannel,
    EventChannel? eventChannel,
  })  : _method = methodChannel ?? const MethodChannel(_methodChannelName),
        _event = eventChannel ?? const EventChannel(_eventChannelName);

  static const String _methodChannelName = 'bluye/location';
  static const String _eventChannelName = 'bluye/location_stream';

  final MethodChannel _method;
  final EventChannel _event;
  final StreamController<LocationFix> _controller =
      StreamController<LocationFix>.broadcast();

  StreamSubscription<dynamic>? _nativeSub;
  LocationFix _latest = LocationFix.initial();

  @override
  Stream<LocationFix> get stream {
    _ensureSubscribed();
    return _controller.stream;
  }

  @override
  LocationFix get latest => _latest;

  void _ensureSubscribed() {
    if (_nativeSub != null) return;
    _nativeSub = _event.receiveBroadcastStream().listen(
      (dynamic event) {
        if (event is Map) {
          _latest = LocationFix.fromMap(event);
          if (!_controller.isClosed) {
            _controller.add(_latest);
          }
        }
      },
      onError: (Object err) {
        _latest = _latest.copyWith(
          connected: false,
          error: err.toString(),
        );
        if (!_controller.isClosed) {
          _controller.add(_latest);
        }
      },
    );
  }

  @override
  Future<LocationFix> getStatus() async {
    try {
      final raw = await _method.invokeMapMethod<dynamic, dynamic>('getStatus');
      if (raw != null) {
        final merged = Map<dynamic, dynamic>.from(raw);
        if (_latest.hasCoordinate && merged['locationEnabled'] == true && merged['permissionGranted'] == true) {
          merged['connected'] = _latest.connected;
          merged['latitude'] = _latest.latitude;
          merged['longitude'] = _latest.longitude;
          merged['accuracy'] = _latest.accuracy;
          merged['speed'] = _latest.speed;
          merged['heading'] = _latest.heading;
          merged['timestampMs'] = _latest.timestampMs;
        }
        _latest = LocationFix.fromMap(merged);
      }
    } on MissingPluginException {
      // Widget test fallback.
    }
    return _latest;
  }

  @override
  Future<({bool granted, bool fineGranted, bool permanentlyDenied, LocationFix fix})>
      requestPermission() async {
    try {
      final raw =
          await _method.invokeMapMethod<dynamic, dynamic>('requestPermission');
      if (raw != null) {
        final fix = LocationFix.fromMap(raw);
        _latest = fix;
        return (
          granted: raw['granted'] == true,
          fineGranted: raw['fineGranted'] == true,
          permanentlyDenied: raw['permanentlyDenied'] == true,
          fix: fix,
        );
      }
    } on MissingPluginException {
      // Test environment.
    }
    return (
      granted: false,
      fineGranted: false,
      permanentlyDenied: false,
      fix: _latest,
    );
  }

  @override
  Future<LocationFix> getCurrentLocation() async {
    try {
      final raw =
          await _method.invokeMapMethod<dynamic, dynamic>('getCurrentLocation');
      if (raw != null) {
        final fix = LocationFix.fromMap(raw);
        if (fix.hasCoordinate || !fix.locationEnabled || !fix.permissionGranted) {
          _latest = fix;
        }
        return fix;
      }
    } on MissingPluginException {
      // Test environment.
    }
    return _latest;
  }

  @override
  Future<void> startUpdates({
    int intervalMs = NavigationConfig.gpsIntervalMs,
    double distanceM = NavigationConfig.gpsDistanceFilterM,
  }) async {
    _ensureSubscribed();
    try {
      final raw = await _method.invokeMapMethod<dynamic, dynamic>(
        'startUpdates',
        {
          'intervalMs': intervalMs,
          'distanceM': distanceM,
        },
      );
      if (raw != null) {
        final statusFix = LocationFix.fromMap(raw);
        if (!statusFix.permissionGranted || !statusFix.locationEnabled) {
          _latest = statusFix;
          if (!_controller.isClosed) _controller.add(_latest);
        }
      }
    } on MissingPluginException {
      // Test environment.
    }
  }

  @override
  Future<void> stopUpdates() async {
    try {
      await _method.invokeMethod<void>('stopUpdates');
    } on MissingPluginException {
      // Test environment.
    }
  }

  @override
  Future<void> openLocationSettings() async {
    try {
      await _method.invokeMethod<void>('openLocationSettings');
    } on MissingPluginException {
      // Test environment.
    }
  }

  @override
  Future<void> openAppSettings() async {
    try {
      await _method.invokeMethod<void>('openAppSettings');
    } on MissingPluginException {
      // Test environment.
    }
  }

  @override
  void dispose() {
    _nativeSub?.cancel();
    _nativeSub = null;
    _controller.close();
  }
}
