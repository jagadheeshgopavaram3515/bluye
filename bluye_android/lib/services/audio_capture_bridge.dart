import 'dart:async';

import 'package:flutter/services.dart';

enum AudioEventType {
  listeningStarted,
  speechStart,
  utteranceReady,
  noSpeech,
  error,
}

class AudioCaptureEvent {
  const AudioCaptureEvent({
    required this.type,
    this.wavBytes,
    this.durationMs = 0,
    this.peakRms = 0.0,
    this.message,
  });

  final AudioEventType type;
  final Uint8List? wavBytes;
  final int durationMs;
  final double peakRms;
  final String? message;
}

abstract class AudioCaptureSource {
  Stream<AudioCaptureEvent> get events;
  Future<bool> hasPermission();
  Future<bool> requestPermission();
  Future<void> startListening();
  Future<void> stopListening();
  void dispose();
}

/// Dart wrapper over Kotlin `AudioCaptureBridge` (`bluye/audio_capture` +
/// `bluye/audio_events`).
class NativeAudioCaptureBridge implements AudioCaptureSource {
  NativeAudioCaptureBridge({
    MethodChannel? methodChannel,
    EventChannel? eventChannel,
  })  : _method = methodChannel ?? const MethodChannel(_methodChannelName),
        _event = eventChannel ?? const EventChannel(_eventChannelName);

  static const String _methodChannelName = 'bluye/audio_capture';
  static const String _eventChannelName = 'bluye/audio_events';

  final MethodChannel _method;
  final EventChannel _event;
  final StreamController<AudioCaptureEvent> _controller =
      StreamController<AudioCaptureEvent>.broadcast();
  StreamSubscription<dynamic>? _sub;

  @override
  Stream<AudioCaptureEvent> get events {
    _ensureSubscribed();
    return _controller.stream;
  }

  void _ensureSubscribed() {
    if (_sub != null) return;
    _sub = _event.receiveBroadcastStream().listen(
      (dynamic raw) {
        if (raw is! Map) return;
        final typeStr = (raw['type'] ?? '').toString();
        final event = switch (typeStr) {
          'listening_started' =>
            const AudioCaptureEvent(type: AudioEventType.listeningStarted),
          'speech_start' => AudioCaptureEvent(
              type: AudioEventType.speechStart,
              peakRms: (raw['rms'] as num?)?.toDouble() ?? 0.0,
            ),
          'utterance_ready' => AudioCaptureEvent(
              type: AudioEventType.utteranceReady,
              wavBytes: raw['wav'] as Uint8List?,
              durationMs: (raw['durationMs'] as num?)?.toInt() ?? 0,
              peakRms: (raw['peakRms'] as num?)?.toDouble() ?? 0.0,
            ),
          'no_speech' =>
            const AudioCaptureEvent(type: AudioEventType.noSpeech),
          _ => AudioCaptureEvent(
              type: AudioEventType.error,
              message: raw['message']?.toString() ?? 'Audio capture error',
            ),
        };
        if (!_controller.isClosed) _controller.add(event);
      },
      onError: (Object err) {
        if (!_controller.isClosed) {
          _controller.add(
            AudioCaptureEvent(
              type: AudioEventType.error,
              message: err.toString(),
            ),
          );
        }
      },
    );
  }

  @override
  Future<bool> hasPermission() async {
    try {
      return await _method.invokeMethod<bool>('hasPermission') == true;
    } on MissingPluginException {
      return false;
    }
  }

  @override
  Future<bool> requestPermission() async {
    try {
      return await _method.invokeMethod<bool>('requestPermission') == true;
    } on MissingPluginException {
      return false;
    }
  }

  @override
  Future<void> startListening() async {
    _ensureSubscribed();
    await _method.invokeMethod<void>('startListening');
  }

  @override
  Future<void> stopListening() async {
    try {
      await _method.invokeMethod<void>('stopListening');
    } on MissingPluginException {
      // Ignore in tests.
    }
  }

  @override
  void dispose() {
    _sub?.cancel();
    _sub = null;
    _controller.close();
  }
}
