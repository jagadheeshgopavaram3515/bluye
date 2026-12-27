import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';

import '../config/navigation_config.dart';
import '../models/navigation_models.dart';
import 'bluye_theme.dart';

/// Embedded Bluye dark OSM + ORS route map (`flutter_map`).
///
/// Mirrors `dashboard/components/navigation/LiveMap.tsx`:
/// - Dark `#07111F` base with filtered OSM raster tiles
/// - Completed (`#667085`) + dark halo (`#051321`) + active cyan (`#1FD3FF`)
///   or dashed off-route amber (`#FFB020`) polylines
/// - Current rider directional marker + accuracy ring
/// - Automatic camera follow with gesture-detected manual exploration + Recenter
class BluyeMapView extends StatefulWidget {
  const BluyeMapView({
    super.key,
    required this.gps,
    required this.snapshot,
    required this.followMode,
    required this.onFollowChanged,
    this.useNetworkTiles = true,
  });

  final LocationFix gps;
  final NavigationSnapshot snapshot;
  final bool followMode;
  final ValueChanged<bool> onFollowChanged;
  final bool useNetworkTiles;

  @override
  State<BluyeMapView> createState() => _BluyeMapViewState();
}

class _BluyeMapViewState extends State<BluyeMapView> {
  final MapController _mapController = MapController();
  double _currentZoom = NavigationConfig.idleZoom;
  bool _mapReady = false;
  LatLng? _lastMovedCenter;

  LatLng get _targetCenter {
    if (widget.gps.hasCoordinate) {
      return LatLng(widget.gps.latitude!, widget.gps.longitude!);
    }
    if (widget.snapshot.polyline.isNotEmpty) {
      final first = widget.snapshot.polyline.first;
      return LatLng(first.latitude, first.longitude);
    }
    return const LatLng(
      NavigationConfig.fallbackCenterLat,
      NavigationConfig.fallbackCenterLon,
    );
  }

  @override
  void didUpdateWidget(covariant BluyeMapView oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!_mapReady || !widget.followMode) return;

    final next = _targetCenter;
    final turnedFollowOn = !oldWidget.followMode && widget.followMode;
    final movedSignificantly = _lastMovedCenter == null ||
        (_lastMovedCenter!.latitude - next.latitude).abs() > 0.00001 ||
        (_lastMovedCenter!.longitude - next.longitude).abs() > 0.00001;
    final routeJustStarted = !oldWidget.snapshot.active && widget.snapshot.active;

    if (turnedFollowOn || movedSignificantly || routeJustStarted) {
      final desiredZoom = widget.snapshot.active
          ? math.max(_currentZoom, NavigationConfig.activeNavZoom)
          : _currentZoom;
      _moveCamera(next, desiredZoom);
    }
  }

  void _moveCamera(LatLng center, double zoom) {
    if (!_mapReady) return;
    _lastMovedCenter = center;
    _currentZoom = zoom;
    _mapController.move(center, zoom);
  }

  @override
  Widget build(BuildContext context) {
    final center = _targetCenter;
    final allPoints = widget.snapshot.polyline
        .map((p) => LatLng(p.latitude, p.longitude))
        .toList();

    final int maxIdx = allPoints.isEmpty ? 0 : allPoints.length - 1;
    final int splitIdx = widget.snapshot.completedIndex.clamp(0, maxIdx);
    final completedPoints = allPoints.length > 1 && splitIdx > 0
        ? allPoints.sublist(0, splitIdx + 1)
        : <LatLng>[];
    final remainingPoints = allPoints.length > 1
        ? allPoints.sublist(splitIdx)
        : allPoints;

    return Stack(
      children: [
        ColoredBox(
          color: BluyeTheme.mapBg,
          child: FlutterMap(
            mapController: _mapController,
            options: MapOptions(
              initialCenter: center,
              initialZoom: NavigationConfig.idleZoom,
              minZoom: 3,
              maxZoom: 19,
              backgroundColor: BluyeTheme.mapBg,
              interactionOptions: const InteractionOptions(
                flags: InteractiveFlag.all & ~InteractiveFlag.rotate,
              ),
              onMapReady: () {
                _mapReady = true;
                _lastMovedCenter = center;
              },
              onPositionChanged: (camera, hasGesture) {
                _currentZoom = camera.zoom;
                if (hasGesture && widget.followMode) {
                  widget.onFollowChanged(false);
                }
              },
            ),
            children: [
              if (widget.useNetworkTiles)
                TileLayer(
                  urlTemplate: NavigationConfig.osmTileUrlTemplate,
                  userAgentPackageName: 'com.bluye.bluye_android',
                  maxZoom: 19,
                  tileBuilder: (context, tileWidget, tile) {
                    return ColorFiltered(
                      colorFilter: BluyeTheme.darkMapTileFilter,
                      child: tileWidget,
                    );
                  },
                ),
              if (widget.gps.hasCoordinate &&
                  widget.gps.accuracy != null &&
                  widget.gps.accuracy! > 0)
                CircleLayer(
                  circles: [
                    CircleMarker(
                      point: LatLng(
                        widget.gps.latitude!,
                        widget.gps.longitude!,
                      ),
                      radius: widget.gps.accuracy!.clamp(10.0, 200.0),
                      useRadiusInMeter: true,
                      color: (widget.gps.isWeak
                              ? BluyeTheme.offRouteAmber
                              : BluyeTheme.routeCyan)
                          .withValues(alpha: 0.14),
                      borderColor: (widget.gps.isWeak
                              ? BluyeTheme.offRouteAmber
                              : BluyeTheme.routeCyan)
                          .withValues(alpha: 0.55),
                      borderStrokeWidth: 1.2,
                    ),
                  ],
                ),
              if (allPoints.length >= 2)
                PolylineLayer(
                  polylines: [
                    if (completedPoints.length >= 2)
                      Polyline(
                        points: completedPoints,
                        strokeWidth: 5.0,
                        color: BluyeTheme.completedRoute.withValues(alpha: 0.78),
                      ),
                    if (remainingPoints.length >= 2)
                      Polyline(
                        points: remainingPoints,
                        strokeWidth: 10.0,
                        color: BluyeTheme.routeHalo.withValues(alpha: 0.92),
                      ),
                    if (remainingPoints.length >= 2)
                      Polyline(
                        points: remainingPoints,
                        strokeWidth: 5.0,
                        color: widget.snapshot.offRoute
                            ? BluyeTheme.offRouteAmber
                            : BluyeTheme.routeCyan,
                        pattern: widget.snapshot.offRoute
                            ? StrokePattern.dashed(segments: const [14, 10])
                            : const StrokePattern.solid(),
                      ),
                  ],
                ),
              MarkerLayer(
                markers: [
                  if (allPoints.isNotEmpty)
                    Marker(
                      point: allPoints.last,
                      width: 38,
                      height: 38,
                      alignment: Alignment.topCenter,
                      child: const _DestinationPin(),
                    ),
                  if (widget.gps.hasCoordinate)
                    Marker(
                      point: LatLng(
                        widget.gps.latitude!,
                        widget.gps.longitude!,
                      ),
                      width: 44,
                      height: 44,
                      child: _RiderMarker(
                        headingDeg: widget.gps.heading ?? 0.0,
                        weak: widget.gps.isWeak,
                      ),
                    ),
                ],
              ),
            ],
          ),
        ),
        Positioned(
          right: 12,
          bottom: 18,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (!widget.followMode)
                Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: _MapActionButton(
                    key: const Key('recenter_button'),
                    icon: Icons.my_location_rounded,
                    label: 'Recenter',
                    highlighted: true,
                    onTap: () {
                      widget.onFollowChanged(true);
                      _moveCamera(
                        _targetCenter,
                        widget.snapshot.active
                            ? NavigationConfig.activeNavZoom
                            : NavigationConfig.idleZoom,
                      );
                    },
                  ),
                ),
              _MapActionButton(
                key: const Key('zoom_in_button'),
                icon: Icons.add_rounded,
                onTap: () {
                  final nextZoom = (_currentZoom + 1.0).clamp(3.0, 19.0);
                  _moveCamera(_mapController.camera.center, nextZoom);
                },
              ),
              const SizedBox(height: 8),
              _MapActionButton(
                key: const Key('zoom_out_button'),
                icon: Icons.remove_rounded,
                onTap: () {
                  final nextZoom = (_currentZoom - 1.0).clamp(3.0, 19.0);
                  _moveCamera(_mapController.camera.center, nextZoom);
                },
              ),
            ],
          ),
        ),
        Positioned(
          left: 10,
          bottom: 6,
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
            decoration: BoxDecoration(
              color: Colors.black.withValues(alpha: 0.45),
              borderRadius: BorderRadius.circular(6),
            ),
            child: const Text(
              '© OpenStreetMap · ORS',
              style: TextStyle(
                color: BluyeTheme.textMuted,
                fontSize: 10,
              ),
            ),
          ),
        ),
      ],
    );
  }
}

class _RiderMarker extends StatelessWidget {
  const _RiderMarker({
    required this.headingDeg,
    required this.weak,
  });

  final double headingDeg;
  final bool weak;

  @override
  Widget build(BuildContext context) {
    final color = weak ? BluyeTheme.offRouteAmber : BluyeTheme.routeCyan;
    return Transform.rotate(
      angle: headingDeg * math.pi / 180.0,
      child: Center(
        child: Container(
          width: 30,
          height: 30,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            color: BluyeTheme.routeHalo.withValues(alpha: 0.92),
            border: Border.all(color: color, width: 2.2),
            boxShadow: [
              BoxShadow(
                color: color.withValues(alpha: 0.45),
                blurRadius: 12,
              ),
            ],
          ),
          child: Icon(
            Icons.navigation_rounded,
            color: color,
            size: 18,
          ),
        ),
      ),
    );
  }
}

class _DestinationPin extends StatelessWidget {
  const _DestinationPin();

  @override
  Widget build(BuildContext context) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        Container(
          width: 24,
          height: 24,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            color: BluyeTheme.primaryCyan,
            border: Border.all(color: Colors.white, width: 2),
            boxShadow: [
              BoxShadow(
                color: BluyeTheme.primaryCyan.withValues(alpha: 0.5),
                blurRadius: 12,
              ),
            ],
          ),
          child: const Icon(
            Icons.flag_rounded,
            size: 13,
            color: Color(0xFF04101C),
          ),
        ),
        Container(
          width: 2,
          height: 8,
          color: Colors.white,
        ),
      ],
    );
  }
}

class _MapActionButton extends StatelessWidget {
  const _MapActionButton({
    super.key,
    required this.icon,
    required this.onTap,
    this.label,
    this.highlighted = false,
  });

  final IconData icon;
  final VoidCallback onTap;
  final String? label;
  final bool highlighted;

  @override
  Widget build(BuildContext context) {
    return Material(
      color: Colors.transparent,
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(14),
        child: Container(
          padding: EdgeInsets.symmetric(
            horizontal: label == null ? 10 : 12,
            vertical: 10,
          ),
          decoration: BluyeTheme.hudPanelDecoration(
            borderColor: highlighted
                ? BluyeTheme.primaryCyan
                : BluyeTheme.primaryCyan.withValues(alpha: 0.32),
            radius: 14,
          ),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(
                icon,
                color: highlighted
                    ? BluyeTheme.primaryCyan
                    : BluyeTheme.textPrimary,
                size: 20,
              ),
              if (label != null) ...[
                const SizedBox(width: 6),
                Text(
                  label!,
                  style: const TextStyle(
                    color: BluyeTheme.primaryCyan,
                    fontWeight: FontWeight.w700,
                    fontSize: 12,
                  ),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}
