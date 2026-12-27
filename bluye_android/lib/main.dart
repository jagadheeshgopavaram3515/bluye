import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'services/audio_capture_bridge.dart';
import 'services/bluye_assistant_controller.dart';
import 'services/credential_store.dart';
import 'services/device_status_service.dart';
import 'services/edge_tts_client.dart';
import 'services/gemini_client.dart';
import 'services/location_bridge.dart';
import 'services/memory_store.dart';
import 'services/navigation_service.dart';
import 'services/nominatim_geocoder.dart';
import 'services/ors_client.dart';
import 'services/personal_places_store.dart';
import 'services/realtime_search_service.dart';
import 'services/weather_service.dart';
import 'ui/bluye_cockpit_screen.dart';
import 'ui/bluye_theme.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await SystemChrome.setPreferredOrientations([
    DeviceOrientation.landscapeLeft,
    DeviceOrientation.landscapeRight,
  ]);
  await SystemChrome.setEnabledSystemUIMode(SystemUiMode.immersiveSticky);
  runApp(const BluyeApp());
}

class BluyeApp extends StatefulWidget {
  const BluyeApp({super.key});

  @override
  State<BluyeApp> createState() => _BluyeAppState();
}

class _BluyeAppState extends State<BluyeApp> {
  late final CredentialStore _credentialStore;
  late final PersonalPlacesStore _placesStore;
  late final MemoryStore _memoryStore;
  late final GeminiClient _geminiClient;
  late final WeatherService _weatherService;
  late final NavigationService _navigationService;
  late final DeviceStatusService _deviceStatusService;
  late final BluyeAssistantController _assistantController;

  @override
  void initState() {
    super.initState();
    _credentialStore = CredentialStore();
    _placesStore = PersonalPlacesStore();
    _memoryStore = MemoryStore();
    _geminiClient = GeminiClient(credentialStore: _credentialStore);
    _weatherService = WeatherService();
    _navigationService = NavigationService(
      locationSource: NativeLocationBridge(),
      geocoder: NominatimGeocoder(visitLookup: _placesStore.getVisits),
      orsClient: OrsClient(),
      placesStore: _placesStore,
      credentialStore: _credentialStore,
      onAnnouncement: (msg) => _assistantController.onNavigationAnnouncement(msg),
    );
    _deviceStatusService = DeviceStatusService(
      navigationService: _navigationService,
      weatherService: _weatherService,
    );
    _assistantController = BluyeAssistantController(
      navigationService: _navigationService,
      audioCapture: NativeAudioCaptureBridge(),
      geminiClient: _geminiClient,
      ttsClient: EdgeTtsClient(),
      memoryStore: _memoryStore,
      credentialStore: _credentialStore,
      realtimeSearch: RealtimeSearchService(
        credentialStore: _credentialStore,
        weatherService: _weatherService,
      ),
    );
    _navigationService.initialize();
    _deviceStatusService.startPolling();
    _assistantController.initialize();
  }

  @override
  void dispose() {
    _deviceStatusService.dispose();
    _assistantController.dispose();
    _navigationService.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Bluye',
      debugShowCheckedModeBanner: false,
      theme: BluyeTheme.buildTheme(),
      home: BluyeCockpitScreen(
        service: _navigationService,
        assistant: _assistantController,
        credentialStore: _credentialStore,
        geminiClient: _geminiClient,
        deviceStatusService: _deviceStatusService,
      ),
    );
  }
}
