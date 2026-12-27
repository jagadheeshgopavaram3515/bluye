import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:bluye_android/services/audio_capture_bridge.dart';
import 'package:bluye_android/services/bluye_assistant_controller.dart';
import 'package:bluye_android/services/credential_store.dart';
import 'package:bluye_android/services/edge_tts_client.dart';
import 'package:bluye_android/services/edge_tts_drm.dart';
import 'package:bluye_android/services/gemini_client.dart';
import 'package:bluye_android/services/memory_store.dart';
import 'package:bluye_android/services/navigation_intent_parser.dart';
import 'package:bluye_android/services/navigation_service.dart';
import 'package:bluye_android/services/nominatim_geocoder.dart';
import 'package:bluye_android/services/ors_client.dart';
import 'package:bluye_android/services/personal_places_store.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'navigation_logic_test.dart';

class FakeAudioCaptureSource implements AudioCaptureSource {
  final StreamController<AudioCaptureEvent> _controller =
      StreamController<AudioCaptureEvent>.broadcast();

  @override
  Stream<AudioCaptureEvent> get events => _controller.stream;

  @override
  Future<bool> hasPermission() async => true;

  @override
  Future<bool> requestPermission() async => true;

  @override
  Future<void> startListening() async {
    _controller.add(const AudioCaptureEvent(type: AudioEventType.listeningStarted));
  }

  @override
  Future<void> stopListening() async {}

  void emitUtterance(Uint8List wav) {
    _controller.add(
      AudioCaptureEvent(
        type: AudioEventType.utteranceReady,
        wavBytes: wav,
        durationMs: 1200,
        peakRms: 0.15,
      ),
    );
  }

  @override
  void dispose() {
    _controller.close();
  }
}

void main() {
  group('NavigationIntentParser', () {
    test('recognises all 9 required voice navigation & Q&A commands', () {
      final p1 = NavigationIntentParser.parse('Navigate to Kurnool.');
      expect(p1.kind, NavIntentKind.startDestination);
      expect(p1.destination, 'Kurnool');

      final p2 = NavigationIntentParser.parse('Take me to the airport.');
      expect(p2.kind, NavIntentKind.startDestination);
      expect(p2.destination, 'the airport');

      final p3 = NavigationIntentParser.parse('Navigate to Charminar');
      expect(p3.kind, NavIntentKind.startDestination);
      expect(p3.destination, 'Charminar');

      expect(
        NavigationIntentParser.parse('Start navigation.').kind,
        NavIntentKind.startBare,
      );
      expect(
        NavigationIntentParser.parse('Cancel navigation.').kind,
        NavIntentKind.stop,
      );
      expect(
        NavigationIntentParser.parse('Stop navigation.').kind,
        NavIntentKind.stop,
      );
      expect(
        NavigationIntentParser.parse('Where should I turn?').kind,
        NavIntentKind.whereToTurn,
      );
      expect(
        NavigationIntentParser.parse('Repeat the last navigation instruction.')
            .kind,
        NavIntentKind.repeatInstruction,
      );
      expect(
        NavigationIntentParser.parse('How far is my destination?').kind,
        NavIntentKind.howFar,
      );
    });
  });

  group('EdgeTtsClient voice detection & DRM v2', () {
    test('generates exact Sec-MS-GEC v2 token matching edge-tts 7.4.2', () {
      expect(
        EdgeTtsDrm.generateSecMsGecV2(unixTimestampSeconds: 1700000000),
        '2CD23A2CA0B2595A-F3C846C370E05F9CC83ACC5F995C5F5D87A4D0F14CE8936A0F902E64099E38A2',
      );
    });

    test('selects original Bluye voices by script', () {
      expect(EdgeTtsClient.detectVoice('Hey, where are we headed?'),
          EdgeTtsClient.voiceEn);
      expect(EdgeTtsClient.detectVoice('कहाँ जाना है?'), EdgeTtsClient.voiceHi);
      expect(EdgeTtsClient.detectVoice('ఎక్కడికి వెళ్దాం?'), EdgeTtsClient.voiceTe);
    });

    test('synthesizes live non-empty MP3 bytes from Microsoft Edge-TTS', () async {
      final tts = EdgeTtsClient(enableAudioPlayback: false);
      final mp3 = await tts.synthesizeMp3("Hey, I'm here.");
      expect(mp3, isNotNull, reason: tts.lastError ?? 'No error');
      expect(mp3!.length, greaterThan(1000));
      tts.dispose();
    });
  });

  group('GeminiClient 7-key sticky failover & STT', () {
    test('fails over from 429 key 1 to healthy key 2 and parses reaction tag',
        () async {
      final hitKeys = <String>[];
      final mockHttp = MockClient((req) async {
        if (req.url.path.endsWith('/models')) {
          return http.Response(
            jsonEncode({
              'models': [
                {
                  'name': 'models/gemini-2.5-flash-lite',
                  'supportedGenerationMethods': ['generateContent'],
                }
              ]
            }),
            200,
          );
        }
        final key = req.url.queryParameters['key'] ?? '';
        hitKeys.add(key);
        if (key == 'key-1') {
          return http.Response('{"error":{"code":429}}', 429);
        }
        return http.Response(
          jsonEncode({
            'candidates': [
              {
                'content': {
                  'parts': [
                    {'text': '[REACTION:LAUGH] Watch me fly past you.'}
                  ]
                }
              }
            ]
          }),
          200,
        );
      });

      final creds = CredentialStore(
        skipNativeChannel: true,
        debugDefineGeminiKeys: const ['key-1', 'key-2'],
      );
      final client = GeminiClient(credentialStore: creds, httpClient: mockHttp);
      final res = await client.generateReply(
        userText: 'Hey Bluye, how are you?',
        history: const [],
        memories: const [],
      );

      expect(res.isSuccess, isTrue);
      expect(res.keySlotUsed, 2);
      expect(res.emotion, 'laughing');
      expect(res.text, 'Watch me fly past you.');
      expect(hitKeys, containsAll(['key-1', 'key-2']));
    });
  });

  group('Voice-controlled navigation Q&A end-to-end', () {
    test('answers turn, repeat, distance, and cancel over voice pipeline',
        () async {
      final mockHttp = MockClient((req) async {
        if (req.url.host.contains('nominatim') &&
            req.url.path.contains('reverse')) {
          return http.Response(
            jsonEncode({
              'address': {
                'city': 'Hyderabad',
                'state': 'Telangana',
                'country_code': 'in',
              }
            }),
            200,
          );
        }
        if (req.url.host.contains('nominatim')) {
          return http.Response(
            jsonEncode([
              {
                'display_name': 'Kurnool, Andhra Pradesh, India',
                'lat': '15.8281',
                'lon': '78.0373',
                'importance': 0.9,
                'address': {'city': 'Kurnool', 'country_code': 'in'},
              }
            ]),
            200,
          );
        }
        return http.Response(
          jsonEncode({
            'features': [
              {
                'geometry': {
                  'coordinates': [
                    [78.3489, 17.4401],
                    [78.2000, 16.5000],
                    [78.0373, 15.8281],
                  ]
                },
                'properties': {
                  'summary': {'distance': 210000.0, 'duration': 14400.0},
                  'segments': [
                    {
                      'steps': [
                        {
                          'instruction': 'Turn left onto NH 44',
                          'distance': 210000.0,
                          'duration': 14400.0,
                          'name': 'NH 44',
                          'way_points': [0, 2],
                        }
                      ]
                    }
                  ],
                },
              }
            ]
          }),
          200,
        );
      });

      final creds = CredentialStore(
        skipNativeChannel: true,
        debugDefineOrsKey: 'ors-test-key',
      );
      final nav = NavigationService(
        locationSource: FakeLocationSource(),
        geocoder: NominatimGeocoder(httpClient: mockHttp),
        orsClient: OrsClient(httpClient: mockHttp),
        placesStore: PersonalPlacesStore(inMemoryOnly: true),
        credentialStore: creds,
      );
      final assistant = BluyeAssistantController(
        navigationService: nav,
        audioCapture: FakeAudioCaptureSource(),
        geminiClient: GeminiClient(credentialStore: creds, httpClient: mockHttp),
        ttsClient: EdgeTtsClient(
          enableAudioPlayback: false,
          skipNetworkSynthesis: true,
        ),
        memoryStore: MemoryStore(inMemoryOnly: true),
        credentialStore: creds,
      );
      await nav.initialize(requestPermissionOnStart: false);
      await assistant.initialize();

      await assistant.handleUserPrompt('Navigate to Kurnool.');
      expect(nav.snapshot.active, isTrue);

      await assistant.handleUserPrompt('Where should I turn?');
      expect(assistant.reply, contains('Turn left onto NH 44'));

      await assistant.handleUserPrompt('Repeat the last navigation instruction.');
      expect(assistant.reply, contains('Turn left onto NH 44'));

      await assistant.handleUserPrompt('How far is my destination?');
      expect(assistant.reply, contains('Kurnool'));
      expect(assistant.reply, contains('km away'));

      await assistant.handleUserPrompt('Stop navigation.');
      expect(nav.snapshot.active, isFalse);

      assistant.dispose();
      nav.dispose();
    });
  });
}
