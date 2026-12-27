import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

import 'navigation_service.dart';
import 'weather_service.dart';

class DeviceStatusSnapshot {
  const DeviceStatusSnapshot({
    this.batteryPercent,
    this.charging = false,
    this.networkType = 'UNKNOWN',
    this.online = true,
    this.bluetoothEnabled = false,
    this.weather,
  });

  final int? batteryPercent;
  final bool charging;
  final String networkType;
  final bool online;
  final bool bluetoothEnabled;
  final WeatherSnapshot? weather;
}

/// Polls Kotlin `DeviceStatusBridge` (`bluye/device_status`) and Open-Meteo
/// GPS weather so the top cockpit header displays real battery, network,
/// Bluetooth, and temperature (never hardcoded values).
class DeviceStatusService extends ChangeNotifier {
  DeviceStatusService({
    required NavigationService navigationService,
    required WeatherService weatherService,
    MethodChannel? channel,
  })  : _navigation = navigationService,
        _weather = weatherService,
        _channel = channel ?? const MethodChannel('bluye/device_status');

  final NavigationService _navigation;
  final WeatherService _weather;
  final MethodChannel _channel;

  DeviceStatusSnapshot _snapshot = const DeviceStatusSnapshot();
  Timer? _pollTimer;

  DeviceStatusSnapshot get snapshot => _snapshot;

  void startPolling() {
    refresh();
    _pollTimer?.cancel();
    _pollTimer = Timer.periodic(const Duration(seconds: 15), (_) => refresh());
  }

  Future<void> refresh() async {
    int? battery = _snapshot.batteryPercent;
    bool charging = _snapshot.charging;
    String net = _snapshot.networkType;
    bool online = _snapshot.online;
    bool bt = _snapshot.bluetoothEnabled;

    try {
      final raw =
          await _channel.invokeMapMethod<dynamic, dynamic>('getDeviceStatus');
      if (raw != null) {
        battery = (raw['batteryPercent'] as num?)?.toInt();
        charging = raw['charging'] == true;
        net = (raw['networkType'] as String?) ?? 'UNKNOWN';
        online = raw['online'] == true;
        bt = raw['bluetoothEnabled'] == true;
      }
    } on MissingPluginException {
      // Pure unit/widget test environment.
    }

    var weather = _snapshot.weather;
    final gps = _navigation.gps;
    if (online && gps.hasCoordinate) {
      weather = await _weather.fetchCurrent(
        latitude: gps.latitude!,
        longitude: gps.longitude!,
      );
    }

    _snapshot = DeviceStatusSnapshot(
      batteryPercent: battery,
      charging: charging,
      networkType: net,
      online: online,
      bluetoothEnabled: bt,
      weather: weather,
    );
    notifyListeners();
  }

  @override
  void dispose() {
    _pollTimer?.cancel();
    super.dispose();
  }
}
