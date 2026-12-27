import 'dart:convert';

import 'package:bluye_android/models/navigation_models.dart';
import 'package:bluye_android/services/bluye_assistant_controller.dart';
import 'package:bluye_android/services/credential_store.dart';
import 'package:bluye_android/services/device_status_service.dart';
import 'package:bluye_android/services/edge_tts_client.dart';
import 'package:bluye_android/services/gemini_client.dart';
import 'package:bluye_android/services/memory_store.dart';
import 'package:bluye_android/services/navigation_service.dart';
import 'package:bluye_android/services/nominatim_geocoder.dart';
import 'package:bluye_android/services/ors_client.dart';
import 'package:bluye_android/services/personal_places_store.dart';
import 'package:bluye_android/services/weather_service.dart';
import 'package:bluye_android/ui/bluye_cockpit_screen.dart';
import 'package:bluye_android/ui/bluye_theme.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';

import 'navigation_logic_test.dart';
import 'voice_and_gemini_test.dart';

void main() {
  ({
    NavigationService nav,
    BluyeAssistantController assistant,
    CredentialStore creds,
    GeminiClient gemini,
    DeviceStatusService deviceStatus,
  }) buildHarness({required FakeLocationSource fakeGps}) {
    final client = MockClient((req) async {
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
              'display_name': 'Charminar, Hyderabad, Telangana, India',
              'lat': '17.3616',
              'lon': '78.4747',
              'importance': 0.92,
              'address': {'city': 'Hyderabad', 'country_code': 'in'},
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
                  [78.4100, 17.4000],
                  [78.4747, 17.3616],
                ]
              },
              'properties': {
                'summary': {'distance': 14200.0, 'duration': 1500.0},
                'segments': [
                  {
                    'steps': [
                      {
                        'instruction': 'Turn right onto Jubilee Hills Rd',
                        'distance': 14200.0,
                        'duration': 1500.0,
                        'name': 'Jubilee Hills Rd',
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
      debugDefineOrsKey: 'test-ors-key',
      skipNativeChannel: true,
    );
    final nav = NavigationService(
      locationSource: fakeGps,
      geocoder: NominatimGeocoder(httpClient: client),
      orsClient: OrsClient(httpClient: client),
      placesStore: PersonalPlacesStore(inMemoryOnly: true),
      credentialStore: creds,
    );
    final gemini = GeminiClient(credentialStore: creds, httpClient: client);
    final deviceStatus = DeviceStatusService(
      navigationService: nav,
      weatherService: WeatherService(httpClient: client),
    );
    final assistant = BluyeAssistantController(
      navigationService: nav,
      audioCapture: FakeAudioCaptureSource(),
      geminiClient: gemini,
      ttsClient: EdgeTtsClient(
        enableAudioPlayback: false,
        skipNetworkSynthesis: true,
      ),
      memoryStore: MemoryStore(inMemoryOnly: true),
      credentialStore: creds,
    );
    return (
      nav: nav,
      assistant: assistant,
      creds: creds,
      gemini: gemini,
      deviceStatus: deviceStatus,
    );
  }

  testWidgets('renders 20:9 Realme X7 landscape cockpit with avatar, speedometer, voice banner & larger controls',
      (tester) async {
    tester.view.physicalSize = const Size(2400, 1080);
    tester.view.devicePixelRatio = 3.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    final h = buildHarness(fakeGps: FakeLocationSource());
    await h.nav.initialize(requestPermissionOnStart: false);
    await h.assistant.initialize();

    await tester.pumpWidget(
      MaterialApp(
        theme: BluyeTheme.buildTheme(),
        home: BluyeCockpitScreen(
          service: h.nav,
          assistant: h.assistant,
          credentialStore: h.creds,
          geminiClient: h.gemini,
          deviceStatusService: h.deviceStatus,
          useNetworkTiles: false,
          enableAvatarMedia: false,
        ),
      ),
    );

    expect(find.text("Hey, I'm here. Where are we headed?"), findsOneWidget);
    expect(find.text('km/h'), findsOneWidget);
    expect(find.text('ROAD'), findsOneWidget);
    expect(find.byKey(const Key('nav_overlay_panel')), findsNothing);

    await tester.tap(find.byKey(const Key('bluye_mic_button')));
    await tester.pump();
    expect(h.assistant.state, 'listening');

    await tester.tap(find.byKey(const Key('bluye_controls_button')));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 250));

    await tester.tap(find.text('Laugh'));
    await tester.pump();
    expect(h.assistant.emotion, 'laughing');
    expect(h.assistant.state, 'speaking');

    await tester.tap(find.text('Beast'));
    await tester.pump();
    expect(h.assistant.mode, 'beast');

    h.assistant.dispose();
    h.nav.dispose();
  });

  testWidgets('opens integrated navigation overlay from prompt and closes cleanly',
      (tester) async {
    tester.view.physicalSize = const Size(2400, 1080);
    tester.view.devicePixelRatio = 3.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    final h = buildHarness(fakeGps: FakeLocationSource());
    await h.nav.initialize(requestPermissionOnStart: false);
    await h.assistant.initialize();

    await tester.pumpWidget(
      MaterialApp(
        theme: BluyeTheme.buildTheme(),
        home: BluyeCockpitScreen(
          service: h.nav,
          assistant: h.assistant,
          credentialStore: h.creds,
          geminiClient: h.gemini,
          deviceStatusService: h.deviceStatus,
          useNetworkTiles: false,
          enableAvatarMedia: false,
        ),
      ),
    );

    await tester.tap(find.byKey(const Key('bluye_controls_button')));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 250));

    await tester.enterText(
      find.byKey(const Key('bluye_prompt_input')),
      'Navigate to Charminar',
    );
    await tester.tap(find.byKey(const Key('bluye_prompt_send')));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 300));

    expect(find.byKey(const Key('nav_overlay_panel')), findsOneWidget);
    expect(find.byKey(const Key('active_route_hud')), findsOneWidget);
    expect(find.textContaining('Turn right onto Jubilee Hills Rd'), findsOneWidget);

    await tester.tap(find.byKey(const Key('close_nav_overlay_button')));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 100));

    expect(find.byKey(const Key('nav_overlay_panel')), findsNothing);
    expect(h.nav.snapshot.phase, RoutePhase.idle);

    h.assistant.dispose();
    h.nav.dispose();
  });
}
