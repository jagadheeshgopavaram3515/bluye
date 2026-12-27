/// Bluye Navigation & Map configuration constants.
///
/// Preserves the exact backend thresholds from `backend/assistant/config.py`,
/// `backend/navigation/*`, `dashboard/components/navigation/LiveMap.tsx`, and
/// `BluyeMobile/services/locationService.js`.
class NavigationConfig {
  NavigationConfig._();

  // --- Map presentation (LiveMap.tsx + globals.css) ---
  static const double fallbackCenterLat = 17.385;
  static const double fallbackCenterLon = 78.4867;
  static const double idleZoom = 15.0;
  static const double activeNavZoom = 16.5;
  static const String osmTileUrlTemplate =
      'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
  static const String regionHint = 'Hyderabad, Telangana, India';

  // --- Palette (Bluye UI / Dark Map Theme) ---
  static const int colorBaseBg = 0xFF05080F;
  static const int colorMapBg = 0xFF07111F;
  static const int colorPanelBg = 0xEB05101D; // rgba(5, 16, 29, 0.92)
  static const int colorPrimaryCyan = 0xFF3BC9FF;
  static const int colorRouteCyan = 0xFF1FD3FF;
  static const int colorAccentCyan = 0xFF35D6FF;
  static const int colorRouteHalo = 0xFF051321;
  static const int colorCompletedRoute = 0xFF667085;
  static const int colorOffRouteAmber = 0xFFFFB020;
  static const int colorTextPrimary = 0xFFEAF4FF;
  static const int colorTextSecondary = 0xFFBEDFFF;
  static const int colorTextMuted = 0xFF82B7DF;
  static const int colorSuccess = 0xFF3EE59B;
  static const int colorDanger = 0xFFFF5E7E;

  // --- GPS tracking (useLocationTracking.js + LiveMap.tsx) ---
  static const int gpsIntervalMs = 1000;
  static const double gpsDistanceFilterM = 2.0;
  static const double gpsWeakAccuracyThresholdM = 35.0;
  static const int gpsStaleThresholdMs = 30000;

  // --- OpenRouteService (route_engine.py + map_matcher.py + config.py) ---
  static const String orsDirectionsUrl =
      'https://api.openrouteservice.org/v2/directions/driving-car/geojson';
  static const String orsSnapUrl =
      'https://api.openrouteservice.org/v2/snap/driving-car/json';
  static const Duration orsTimeout = Duration(seconds: 15);
  static const Duration orsSnapTimeout = Duration(seconds: 8);
  static const bool mapMatchEnabledDefault = false;
  static const double mapMatchMaxSnapM = 50.0;
  static const double mapMatchRadiusM = 350.0;

  // --- Nominatim geocoder & place search (geocoder.py + place_search.py) ---
  static const String nominatimSearchUrl =
      'https://nominatim.openstreetmap.org/search';
  static const String nominatimReverseUrl =
      'https://nominatim.openstreetmap.org/reverse';
  static const String nominatimUserAgent =
      'Bluye-Navigation/1.0 (contact: santhoshainleni@gmail.com)';
  static const Duration nominatimTimeout = Duration(seconds: 10);

  static const int placeSearchLimit = 5;
  static const List<double> placeSearchRadiiKm = [5.0, 10.0, 25.0];
  static const double placeSearchWeightCity = 0.5;
  static const double placeSearchWeightDistance = 0.3;
  static const double placeSearchWeightImportance = 0.2;
  static const double placeSearchDistScaleKm = 15.0;
  static const double placeSearchWeightCategory = 0.15;
  static const double placeSearchWeightName = 0.15;
  static const double placeSearchWeightHistory = 0.2;
  static const double placeSearchMinScore = 0.0;
  static const double placeSearchConfidenceThreshold = 0.90;
  static const double placeSearchClarifyMargin = 0.0;
  static const double placeSearchNearKm = 25.0;
  static const double placeSearchFarKm = 150.0;
  static const double locationContextCacheM = 1000.0;

  // --- Navigation thresholds (config.py) ---
  static const double offRouteThresholdM = 55.0;
  static const double rerouteThresholdM = 90.0;
  static const double rerouteCooldownS = 12.0;
  static const double arrivalRadiusM = 35.0;
}
