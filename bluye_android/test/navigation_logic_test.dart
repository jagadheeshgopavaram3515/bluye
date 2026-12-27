import 'dart:async';
import 'dart:convert';

import 'package:bluye_android/config/navigation_config.dart';
import 'package:bluye_android/models/navigation_models.dart';
import 'package:bluye_android/services/credential_store.dart';
import 'package:bluye_android/services/location_bridge.dart';
import 'package:bluye_android/services/navigation_math.dart';
import 'package:bluye_android/services/navigation_service.dart';
import 'package:bluye_android/services/nominatim_geocoder.dart';
import 'package:bluye_android/services/ors_client.dart';
import 'package:bluye_android/services/personal_places_store.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

class FakeLocationSource implements LocationSource {
  FakeLocationSource([LocationFix? initial])
      : _latest = initial ??
            const LocationFix(
              connected: true,
              status: GpsPermissionStatus.enabled,
              permissionGranted: true,
              fineGranted: true,
              locationEnabled: true,
              latitude: 17.4401,
              longitude: 78.3489,
              accuracy: 10.0,
              speed: 8.0,
              heading: 90.0,
            );

  final StreamController<LocationFix> _controller =
      StreamController<LocationFix>.broadcast();
  LocationFix _latest;

  void emit(LocationFix fix) {
    _latest = fix;
    _controller.add(fix);
  }

  @override
  Stream<LocationFix> get stream => _controller.stream;

  @override
  LocationFix get latest => _latest;

  @override
  Future<LocationFix> getStatus() async => _latest;

  @override
  Future<
      ({
        bool granted,
        bool fineGranted,
        bool permanentlyDenied,
        LocationFix fix,
      })> requestPermission() async {
    return (
      granted: _latest.permissionGranted,
      fineGranted: _latest.fineGranted,
      permanentlyDenied: false,
      fix: _latest,
    );
  }

  @override
  Future<LocationFix> getCurrentLocation() async => _latest;

  @override
  Future<void> startUpdates({int intervalMs = 1000, double distanceM = 2.0}) async {}

  @override
  Future<void> stopUpdates() async {}

  @override
  Future<void> openLocationSettings() async {}

  @override
  Future<void> openAppSettings() async {}

  @override
  void dispose() {
    _controller.close();
  }
}

void main() {
  group('NavigationMath', () {
    test('formats distance and duration matching backend rules', () {
      expect(NavigationMath.fmtDistance(null), '--');
      expect(NavigationMath.fmtDistance(32.4), '32 m');
      expect(NavigationMath.fmtDistance(426), '430 m');
      expect(NavigationMath.fmtDistance(3450), '3.5 km');

      expect(NavigationMath.fmtDuration(40), '1 min');
      expect(NavigationMath.fmtDuration(900), '15 min');
      expect(NavigationMath.fmtDuration(3600), '1 hr');
      expect(NavigationMath.fmtDuration(4500), '1 hr 15 min');
    });

    test('computes snapProgress and segment deviation accurately', () {
      const polyline = [
        GeoPointCoord(17.4400, 78.3400),
        GeoPointCoord(17.4400, 78.3500),
        GeoPointCoord(17.4400, 78.3600),
      ];
      final cum = NavigationMath.cumulativeDistances(polyline);
      final snap = NavigationMath.snapProgress(
        17.4400,
        78.3500,
        polyline,
        cum,
        cum.last,
      );
      expect(snap.index, 1);
      expect(snap.deviationM, lessThan(2.0));
      expect(snap.remainingM, closeTo(cum.last / 2.0, 20.0));
    });
  });

  group('PersonalPlacesStore', () {
    test('detects slots with filler words and friendly aliases', () async {
      expect(PersonalPlacesStore.detectSlot('take me to my home'), 'home');
      expect(PersonalPlacesStore.detectSlot('navigate to office'), 'office');
      expect(PersonalPlacesStore.detectSlot('go to fitness center'), 'gym');
      expect(PersonalPlacesStore.detectSlot('usual cafe'), 'favourite_cafe');
      expect(PersonalPlacesStore.detectSlot('random cafe nearby'), isNull);

      final store = PersonalPlacesStore(inMemoryOnly: true);
      await store.setPlace(
        slot: 'work',
        name: 'Mindspace Office',
        latitude: 17.4435,
        longitude: 78.3772,
      );
      final matched = await store.matchText('to my office');
      expect(matched, isNotNull);
      expect(matched!.displayName, 'Mindspace Office');
      expect(matched.latitude, closeTo(17.4435, 1e-6));
    });
  });

  group('NominatimGeocoder', () {
    test('expands destination aliases matching geocoder.py', () {
      expect(
        NominatimGeocoder.resolveAlias('charminar'),
        'Charminar, Hyderabad, Telangana, India',
      );
      expect(
        NominatimGeocoder.resolveAlias('RGIA'),
        'Rajiv Gandhi International Airport, Shamshabad, Hyderabad',
      );
    });

    test('proximity guard picks Hyderabad candidate and records clarification',
        () async {
      final client = MockClient((req) async {
        if (req.url.path.contains('/reverse')) {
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
          return http.Response(
            jsonEncode([
              {
                'display_name': 'Mehfil Hotel, London, United Kingdom',
                'lat': '51.5074',
                'lon': '-0.1278',
                'importance': 0.95,
                'category': 'amenity',
                'type': 'restaurant',
                'address': {'city': 'London', 'country_code': 'gb'},
              },
              {
                'display_name': 'Mehfil Palace, Banjara Hills, Hyderabad',
                'lat': '17.4156',
                'lon': '78.4347',
                'importance': 0.25,
                'category': 'amenity',
                'type': 'restaurant',
                'address': {'city': 'Hyderabad', 'country_code': 'in'},
              },
              {
                'display_name': 'Mehfil Darbar, Madhapur, Hyderabad',
                'lat': '17.4483',
                'lon': '78.3915',
                'importance': 0.20,
                'category': 'amenity',
                'type': 'restaurant',
                'address': {'city': 'Hyderabad', 'country_code': 'in'},
              },
            ]),
            200,
          );
      });

      final geocoder = NominatimGeocoder(httpClient: client);
      final res = await geocoder.searchAndSelect(
        'Mehfil Spot',
        riderLat: 17.4401,
        riderLon: 78.3489,
      );

      expect(res.selected, isNotNull);
      expect(res.selected!.displayName, contains('Hyderabad'));
      expect(res.clarificationOptions.length, greaterThanOrEqualTo(2));
    });
  });

  group('OrsClient & NavigationService', () {
    test('returns missingApiKey cleanly when key is empty', () async {
      final ors = OrsClient(
        httpClient: MockClient((_) async => http.Response('{}', 200)),
      );
      final res = await ors.calculateRoute(
        startLat: 17.44,
        startLon: 78.34,
        destination: const GeocodedPlace(
          latitude: 17.36,
          longitude: 78.47,
          displayName: 'Charminar',
        ),
        apiKey: '',
      );
      expect(res.isSuccess, isFalse);
      expect(res.failureReason, OrsFailureReason.missingApiKey);
    });

    test('calculates ORS route, tracks progress, off-route, arrival, cancel',
        () async {
      final announcements = <String>[];
      final fakeGps = FakeLocationSource();
      final mockHttp = MockClient((req) async {
        if (req.url.host.contains('nominatim') && req.url.path.contains('reverse')) {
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
                'importance': 0.85,
                'category': 'tourism',
                'type': 'attraction',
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
                    [78.4000, 17.4000],
                    [78.4747, 17.3616],
                  ]
                },
                'properties': {
                  'summary': {'distance': 16400.0, 'duration': 1800.0},
                  'segments': [
                    {
                      'steps': [
                        {
                          'instruction': 'Head southeast on Old Mumbai Hwy',
                          'distance': 8000.0,
                          'duration': 900.0,
                          'name': 'Old Mumbai Hwy',
                          'way_points': [0, 1],
                        },
                        {
                          'instruction': 'Arrive at Charminar',
                          'distance': 8400.0,
                          'duration': 900.0,
                          'name': 'Charminar Rd',
                          'way_points': [1, 2],
                        },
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

      final places = PersonalPlacesStore(inMemoryOnly: true);
      final service = NavigationService(
        locationSource: fakeGps,
        geocoder: NominatimGeocoder(
          httpClient: mockHttp,
          visitLookup: places.getVisits,
        ),
        orsClient: OrsClient(httpClient: mockHttp),
        placesStore: places,
        credentialStore: CredentialStore(debugDefineOrsKey: 'test-ors-key'),
        onAnnouncement: announcements.add,
        clock: () => DateTime(2026, 12, 25, 18, 0),
      );
      await service.initialize(requestPermissionOnStart: false);

      final ok = await service.navigateToQuery('Charminar');
      expect(ok, isTrue);
      expect(service.snapshot.active, isTrue);
      expect(service.snapshot.phase, RoutePhase.active);
      expect(service.snapshot.polyline.length, 3);
      expect(service.snapshot.nextStepText, contains('Head southeast'));
      expect(announcements, isNotEmpty);

      // Emit off-route fix (~5km off line, wait cooldown check won't fail mock)
      fakeGps.emit(
        fakeGps.latest.copyWith(latitude: 17.4600, longitude: 78.3489),
      );
      await Future<void>.delayed(Duration.zero);
      expect(service.snapshot.offRoute, isTrue);
      expect(
        service.snapshot.routeDeviationM,
        greaterThan(NavigationConfig.offRouteThresholdM),
      );

      // Emit arrival fix (< 35m from destination)
      fakeGps.emit(
        fakeGps.latest.copyWith(latitude: 17.36165, longitude: 78.4747),
      );
      await Future<void>.delayed(Duration.zero);
      expect(service.snapshot.arrived, isTrue);
      expect(service.snapshot.active, isFalse);
      expect(service.snapshot.phase, RoutePhase.arrived);

      // Cancel clears cleanly
      service.cancelRoute();
      expect(service.snapshot.phase, RoutePhase.idle);
      service.dispose();
    });

    test('monotonic route sequence cancels stale search when newer starts',
        () async {
      final fakeGps = FakeLocationSource();
      final slowCompleter = Completer<void>();

      final mockHttp = MockClient((req) async {
        final q = req.url.queryParameters['q'] ?? '';
        if (q.contains('Slow')) {
          await slowCompleter.future;
          return http.Response(
            jsonEncode([
              {
                'display_name': 'Slow Place',
                'lat': '17.5000',
                'lon': '78.5000',
                'importance': 0.8,
                'address': {'city': 'Hyderabad'},
              }
            ]),
            200,
          );
        }
        if (req.url.path.contains('reverse')) {
          return http.Response(
            jsonEncode({
              'address': {'city': 'Hyderabad', 'country_code': 'in'}
            }),
            200,
          );
        }
        if (req.url.host.contains('nominatim')) {
          return http.Response(
            jsonEncode([
              {
                'display_name': 'Fast Place',
                'lat': '17.4100',
                'lon': '78.4100',
                'importance': 0.9,
                'address': {'city': 'Hyderabad'},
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
                    [78.4100, 17.4100],
                  ]
                },
                'properties': {
                  'summary': {'distance': 5000.0, 'duration': 600.0},
                  'segments': [],
                },
              }
            ]
          }),
          200,
        );
      });

      final service = NavigationService(
        locationSource: fakeGps,
        geocoder: NominatimGeocoder(httpClient: mockHttp),
        orsClient: OrsClient(httpClient: mockHttp),
        placesStore: PersonalPlacesStore(inMemoryOnly: true),
        credentialStore: CredentialStore(debugDefineOrsKey: 'test-ors-key'),
      );
      await service.initialize(requestPermissionOnStart: false);

      final slowFuture = service.navigateToQuery('Slow Place');
      final fastFuture = service.navigateToQuery('Fast Place');
      expect(await fastFuture, isTrue);

      slowCompleter.complete();
      expect(await slowFuture, isFalse);
      expect(service.snapshot.destination, contains('Fast Place'));
      service.dispose();
    });
  });
}
