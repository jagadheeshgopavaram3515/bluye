import 'dart:async';

import 'package:flutter/services.dart';

enum AudioEventType {
  listeningStarted,
  audioLevel,
  speechStart,
  utteranceReady,
  vadState,
  noSpeech,
  error,
}

class AudioCaptureEvent {
  const AudioCaptureEvent({
    required this.type,
    this.wavBytes,
    this.durationMs = 0,
    this.rms = 0.0,
    this.peakRms = 0.0,
    this.noiseFloorRms = 0.0,
    this.capturedSegments = 0,
    this.acceptedSegments = 0,
    this.rejectedSegments = 0,
    this.rejectReason,
    this.vadState,
    this.audioRecordState,
    this.message,
  });

  final AudioEventType type;
  final Uint8List? wavBytes;
  final int durationMs;
  final double rms;
  final double peakRms;
  final double noiseFloorRms;
  final int capturedSegments;
  final int acceptedSegments;
  final int rejectedSegments;
  final String? rejectReason;
  final String? vadState;
  final String? audioRecordState;
  final String? message;
}

abstract class AudioCaptureSource {
  Stream<AudioCaptureEvent> get events;
  Future<bool> hasPermission();
  Future<bool> requestPermission();
  Future<void> startListening();
  Future<void> stopListening();
  Future<void> setPaused(bool paused);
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
        final noiseFloorRms = (raw['noiseFloorRms'] as num?)?.toDouble() ?? 0.0;
        final capturedSegments = (raw['capturedSegments'] as num?)?.toInt() ?? 0;
        final acceptedSegments = (raw['acceptedSegments'] as num?)?.toInt() ?? 0;
        final rejectedSegments = (raw['rejectedSegments'] as num?)?.toInt() ?? 0;
        final event = switch (typeStr) {
          'listening_started' => AudioCaptureEvent(
              type: AudioEventType.listeningStarted,
              audioRecordState: raw['audioRecordState']?.toString(),
              vadState: raw['vadState']?.toString(),
            ),
          'audio_level' => AudioCaptureEvent(
              type: AudioEventType.audioLevel,
              rms: (raw['rms'] as num?)?.toDouble() ?? 0.0,
              peakRms: (raw['peakRms'] as num?)?.toDouble() ?? 0.0,
              noiseFloorRms: noiseFloorRms,
              capturedSegments: capturedSegments,
              acceptedSegments: acceptedSegments,
              rejectedSegments: rejectedSegments,
              vadState: raw['vadState']?.toString(),
            ),
          'speech_start' => AudioCaptureEvent(
              type: AudioEventType.speechStart,
              rms: (raw['rms'] as num?)?.toDouble() ?? 0.0,
              peakRms: (raw['rms'] as num?)?.toDouble() ?? 0.0,
              noiseFloorRms: noiseFloorRms,
              vadState: raw['vadState']?.toString(),
            ),
          'utterance_ready' => AudioCaptureEvent(
              type: AudioEventType.utteranceReady,
              wavBytes: raw['wav'] as Uint8List?,
              durationMs: (raw['durationMs'] as num?)?.toInt() ?? 0,
              peakRms: (raw['peakRms'] as num?)?.toDouble() ?? 0.0,
              noiseFloorRms: noiseFloorRms,
              capturedSegments: capturedSegments,
              acceptedSegments: acceptedSegments,
              rejectedSegments: rejectedSegments,
              vadState: raw['vadState']?.toString(),
            ),
          'vad_state' => AudioCaptureEvent(
              type: AudioEventType.vadState,
              noiseFloorRms: noiseFloorRms,
              capturedSegments: capturedSegments,
              acceptedSegments: acceptedSegments,
              rejectedSegments: rejectedSegments,
              rejectReason: raw['rejectReason']?.toString(),
              vadState: raw['vadState']?.toString(),
              audioRecordState: raw['audioRecordState']?.toString(),
            ),
          'no_speech' =>
            const AudioCaptureEvent(type: AudioEventType.noSpeech),
          _ => AudioCaptureEvent(
              type: AudioEventType.error,
              message: raw['message']?.toString() ?? 'Audio capture error',
              audioRecordState: raw['audioRecordState']?.toString(),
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
  Future<void> setPaused(bool paused) async {
    try {
      await _method.invokeMethod<void>('setPaused', {'paused': paused});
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
