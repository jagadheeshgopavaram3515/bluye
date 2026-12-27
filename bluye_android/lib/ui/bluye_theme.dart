import 'package:material_ui/material_ui.dart';

import '../config/navigation_config.dart';

class BluyeTheme {
  BluyeTheme._();

  static const Color baseBg = Color(NavigationConfig.colorBaseBg);
  static const Color mapBg = Color(NavigationConfig.colorMapBg);
  static const Color panelBg = Color(NavigationConfig.colorPanelBg);
  static const Color primaryCyan = Color(NavigationConfig.colorPrimaryCyan);
  static const Color routeCyan = Color(NavigationConfig.colorRouteCyan);
  static const Color accentCyan = Color(NavigationConfig.colorAccentCyan);
  static const Color routeHalo = Color(NavigationConfig.colorRouteHalo);
  static const Color completedRoute =
      Color(NavigationConfig.colorCompletedRoute);
  static const Color offRouteAmber = Color(NavigationConfig.colorOffRouteAmber);
  static const Color textPrimary = Color(NavigationConfig.colorTextPrimary);
  static const Color textSecondary = Color(NavigationConfig.colorTextSecondary);
  static const Color textMuted = Color(NavigationConfig.colorTextMuted);
  static const Color success = Color(NavigationConfig.colorSuccess);
  static const Color danger = Color(NavigationConfig.colorDanger);

  /// Dark-navy inversion matrix applied to OSM daylight tiles so the embedded
  /// map blends seamlessly with Bluye's `#07111F` cockpit palette.
  static const ColorFilter darkMapTileFilter = ColorFilter.matrix([
    -0.82, 0.0, 0.0, 0.0, 212.0,
    0.0, -0.74, 0.0, 0.0, 210.0,
    0.0, 0.0, -0.58, 0.0, 218.0,
    0.0, 0.0, 0.0, 1.0, 0.0,
  ]);

  static ThemeData buildTheme() {
    return ThemeData(
      useMaterial3: true,
      brightness: Brightness.dark,
      fontFamily: 'Rajdhani',
      scaffoldBackgroundColor: Colors.black,
      colorScheme: const ColorScheme.dark(
        primary: primaryCyan,
        secondary: accentCyan,
        surface: panelBg,
        onPrimary: Color(0xFF04101C),
        onSecondary: Color(0xFF04101C),
        onSurface: textPrimary,
        error: danger,
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: const Color(0xFF0A1728),
        hintStyle: const TextStyle(color: textMuted),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide(color: primaryCyan.withValues(alpha: 0.28)),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide(color: primaryCyan.withValues(alpha: 0.28)),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: const BorderSide(color: primaryCyan, width: 1.5),
        ),
      ),
    );
  }

  static BoxDecoration hudPanelDecoration({
    Color? borderColor,
    double radius = 16,
  }) {
    final border = borderColor ?? primaryCyan.withValues(alpha: 0.34);
    return BoxDecoration(
      color: panelBg,
      borderRadius: BorderRadius.circular(radius),
      border: Border.all(color: border, width: 1.2),
      boxShadow: [
        BoxShadow(
          color: Colors.black.withValues(alpha: 0.55),
          blurRadius: 18,
          offset: const Offset(0, 6),
        ),
        BoxShadow(
          color: primaryCyan.withValues(alpha: 0.08),
          blurRadius: 16,
        ),
      ],
    );
  }
}
