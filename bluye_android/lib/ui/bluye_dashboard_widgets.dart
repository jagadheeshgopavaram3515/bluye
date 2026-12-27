import 'dart:async';
import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import '../models/navigation_models.dart';
import '../services/device_status_service.dart';
import 'bluye_theme.dart';

/// Large landscape top cockpit header showing real Android Bluetooth, Network,
/// Battery %, Charging, Clock, GPS fix/accuracy, Weather, Nav status & Settings.
class BluyeStatusBar extends StatefulWidget {
  const BluyeStatusBar({
    super.key,
    required this.deviceStatus,
    required this.gps,
    required this.navActive,
    required this.assistantState,
    required this.mode,
    required this.onOpenNav,
    required this.onOpenSettings,
  });

  final DeviceStatusSnapshot deviceStatus;
  final LocationFix gps;
  final bool navActive;
  final String assistantState;
  final String mode;
  final VoidCallback onOpenNav;
  final VoidCallback onOpenSettings;

  @override
  State<BluyeStatusBar> createState() => _BluyeStatusBarState();
}

class _BluyeStatusBarState extends State<BluyeStatusBar> {
  late Timer _clockTimer;
  String _timeStr = '';

  @override
  void initState() {
    super.initState();
    _updateTime();
    _clockTimer = Timer.periodic(const Duration(seconds: 1), (_) {
      if (mounted) _updateTime();
    });
  }

  void _updateTime() {
    final now = DateTime.now();
    final h12 = now.hour % 12 == 0 ? 12 : now.hour % 12;
    final hh = h12.toString().padLeft(2, '0');
    final mm = now.minute.toString().padLeft(2, '0');
    final suffix = now.hour >= 12 ? 'PM' : 'AM';
    setState(() => _timeStr = '$hh:$mm $suffix');
  }

  @override
  void dispose() {
    _clockTimer.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final dev = widget.deviceStatus;
    final gps = widget.gps;
    final beast = widget.mode != 'normal';

    final gpsColor = !gps.permissionGranted
        ? BluyeTheme.danger
        : (!gps.locationEnabled || !gps.hasCoordinate || gps.isWeak)
            ? BluyeTheme.offRouteAmber
            : BluyeTheme.success;
    final gpsText = !gps.permissionGranted
        ? 'NO GPS PERM'
        : !gps.locationEnabled
            ? 'GPS OFF'
            : !gps.hasCoordinate
                ? 'GPS WAIT'
                : 'GPS ±${gps.accuracy?.round() ?? 0}m';

    final batteryText = dev.batteryPercent != null
        ? '${dev.batteryPercent}%${dev.charging ? '⚡' : ''}'
        : '--%';
    final weatherText = dev.weather != null
        ? '${dev.weather!.temperatureC.round()}°C'
        : '--°C';

    return Container(
      height: 56,
      padding: const EdgeInsets.symmetric(horizontal: 22),
      decoration: BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topCenter,
          end: Alignment.bottomCenter,
          colors: [
            Colors.black.withValues(alpha: 0.72),
            Colors.black.withValues(alpha: 0.0),
          ],
        ),
      ),
      child: Stack(
        alignment: Alignment.center,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Row(
                children: [
                  Icon(
                    dev.bluetoothEnabled
                        ? Icons.bluetooth_connected_rounded
                        : Icons.bluetooth_disabled_rounded,
                    color: dev.bluetoothEnabled
                        ? BluyeTheme.primaryCyan
                        : BluyeTheme.textMuted,
                    size: 19,
                  ),
                  const SizedBox(width: 5),
                  Text(
                    dev.bluetoothEnabled ? 'BT ON' : 'BT OFF',
                    style: const TextStyle(
                      color: Color(0xFFCFE4FF),
                      fontSize: 14,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                  const SizedBox(width: 14),
                  Icon(
                    dev.online
                        ? (dev.networkType == 'WIFI'
                            ? Icons.wifi_rounded
                            : Icons.signal_cellular_alt_rounded)
                        : Icons.signal_cellular_off_rounded,
                    color:
                        dev.online ? BluyeTheme.primaryCyan : BluyeTheme.danger,
                    size: 19,
                  ),
                  const SizedBox(width: 5),
                  Text(
                    dev.networkType,
                    style: TextStyle(
                      color: dev.online
                          ? const Color(0xFFCFE4FF)
                          : BluyeTheme.danger,
                      fontSize: 14,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                  const SizedBox(width: 14),
                  Icon(
                    dev.charging
                        ? Icons.battery_charging_full_rounded
                        : Icons.battery_std_rounded,
                    color: (dev.batteryPercent ?? 100) <= 20
                        ? BluyeTheme.danger
                        : BluyeTheme.success,
                    size: 20,
                  ),
                  const SizedBox(width: 3),
                  Text(
                    batteryText,
                    style: const TextStyle(
                      color: Color(0xFFCFE4FF),
                      fontSize: 14,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ],
              ),
              Row(
                children: [
                  const Icon(
                    Icons.wb_sunny_rounded,
                    color: BluyeTheme.offRouteAmber,
                    size: 18,
                  ),
                  const SizedBox(width: 5),
                  Text(
                    weatherText,
                    style: const TextStyle(
                      color: Color(0xFFCFE4FF),
                      fontSize: 15,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  const SizedBox(width: 10),
                  Container(
                    padding:
                        const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                    decoration: BoxDecoration(
                      color: Colors.black.withValues(alpha: 0.55),
                      borderRadius: BorderRadius.circular(999),
                      border: Border.all(
                        color: gpsColor.withValues(alpha: 0.45),
                      ),
                    ),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Container(
                          width: 8,
                          height: 8,
                          decoration: BoxDecoration(
                            shape: BoxShape.circle,
                            color: gpsColor,
                          ),
                        ),
                        const SizedBox(width: 6),
                        Text(
                          gpsText,
                          style: TextStyle(
                            color: gpsColor,
                            fontSize: 12,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        Text(
                          ' · ${widget.assistantState}${beast ? ' · BEAST' : ''}',
                          style: const TextStyle(
                            color: Color(0xFF8FB2D8),
                            fontSize: 12,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(width: 10),
                  InkWell(
                    key: const Key('topbar_nav_button'),
                    onTap: widget.onOpenNav,
                    borderRadius: BorderRadius.circular(999),
                    child: Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 12,
                        vertical: 6,
                      ),
                      decoration: BoxDecoration(
                        color: widget.navActive
                            ? BluyeTheme.primaryCyan.withValues(alpha: 0.25)
                            : BluyeTheme.primaryCyan.withValues(alpha: 0.14),
                        borderRadius: BorderRadius.circular(999),
                        border: Border.all(
                          color: BluyeTheme.primaryCyan.withValues(alpha: 0.55),
                        ),
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          const Icon(
                            Icons.map_rounded,
                            color: BluyeTheme.primaryCyan,
                            size: 16,
                          ),
                          const SizedBox(width: 5),
                          Text(
                            widget.navActive ? 'NAV ACTIVE' : 'NAV',
                            style: const TextStyle(
                              color: BluyeTheme.primaryCyan,
                              fontSize: 12,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  InkWell(
                    key: const Key('nav_settings_button'),
                    onTap: widget.onOpenSettings,
                    borderRadius: BorderRadius.circular(999),
                    child: Container(
                      padding: const EdgeInsets.all(7),
                      decoration: BoxDecoration(
                        color: Colors.black.withValues(alpha: 0.45),
                        shape: BoxShape.circle,
                        border: Border.all(
                          color: BluyeTheme.primaryCyan.withValues(alpha: 0.35),
                        ),
                      ),
                      child: const Icon(
                        Icons.tune_rounded,
                        color: BluyeTheme.textPrimary,
                        size: 20,
                      ),
                    ),
                  ),
                ],
              ),
            ],
          ),
          Text(
            _timeStr,
            style: const TextStyle(
              color: Colors.white,
              fontSize: 19,
              fontWeight: FontWeight.w700,
              letterSpacing: 3.0,
            ),
          ),
        ],
      ),
    );
  }
}

/// Glowing 360x360 GPS speedometer matching `Speedometer.tsx`.
/// Uses real GPS speed (`km/h`) and clearly distinguishes GPS fix vs unavailable
/// telemetry (no invented RPM or gear values).
class BluyeSpeedometer extends StatelessWidget {
  const BluyeSpeedometer({
    super.key,
    required this.speedKmh,
    this.gpsAvailable = true,
  });

  final double speedKmh;
  final bool gpsAvailable;

  @override
  Widget build(BuildContext context) {
    final effectiveArcValue = gpsAvailable
        ? (speedKmh / 140.0 * 12000.0).clamp(0.0, 12000.0)
        : 0.0;
    final speedDigits = gpsAvailable
        ? speedKmh.round().clamp(0, 299).toString().padLeft(3, '0')
        : '---';

    return SizedBox(
      width: 360,
      height: 360,
      child: Stack(
        alignment: Alignment.center,
        children: [
          CustomPaint(
            size: const Size(360, 360),
            painter: _SpeedometerPainter(rpm: effectiveArcValue),
          ),
          Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const SizedBox(height: 16),
              Text(
                speedDigits,
                style: TextStyle(
                  color: Colors.white,
                  fontSize: 78,
                  fontWeight: FontWeight.w700,
                  height: 0.95,
                  fontFeatures: const [FontFeature.tabularFigures()],
                  shadows: [
                    Shadow(
                      color: BluyeTheme.primaryCyan.withValues(alpha: 0.4),
                      blurRadius: 18,
                    ),
                  ],
                ),
              ),
              const Text(
                'km/h',
                style: TextStyle(
                  color: Color(0xFF9EC7EE),
                  fontSize: 15,
                  fontWeight: FontWeight.w600,
                  letterSpacing: 2.2,
                ),
              ),
              const SizedBox(height: 10),
              const Text(
                'TELEMETRY',
                style: TextStyle(
                  color: Color(0xFF5E7DA3),
                  fontSize: 11,
                  fontWeight: FontWeight.w600,
                  letterSpacing: 1.8,
                ),
              ),
              Text(
                gpsAvailable ? 'GPS' : '--',
                style: TextStyle(
                  color: gpsAvailable
                      ? BluyeTheme.primaryCyan
                      : BluyeTheme.offRouteAmber,
                  fontSize: 28,
                  fontWeight: FontWeight.w700,
                  height: 1.05,
                ),
              ),
              const SizedBox(height: 4),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 2),
                decoration: BoxDecoration(
                  color: BluyeTheme.primaryCyan.withValues(alpha: 0.1),
                  borderRadius: BorderRadius.circular(6),
                  border: Border.all(
                    color: BluyeTheme.primaryCyan.withValues(alpha: 0.4),
                  ),
                ),
                child: const Text(
                  'ROAD',
                  style: TextStyle(
                    color: BluyeTheme.primaryCyan,
                    fontSize: 12,
                    fontWeight: FontWeight.w600,
                    letterSpacing: 2.4,
                  ),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _SpeedometerPainter extends CustomPainter {
  _SpeedometerPainter({required this.rpm});

  final double rpm;

  static const double _startDeg = 135.0;
  static const double _sweepDeg = 270.0;
  static const double _rpmMax = 12000.0;
  static const double _redline = 10000.0;

  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height / 2);
    const radius = 150.0;
    final rect = Rect.fromCircle(center: center, radius: radius);

    final trackPaint = Paint()
      ..color = BluyeTheme.primaryCyan.withValues(alpha: 0.14)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 10
      ..strokeCap = StrokeCap.round;
    canvas.drawArc(
      rect,
      _degToRad(_startDeg),
      _degToRad(_sweepDeg),
      false,
      trackPaint,
    );

    final redStart = _startDeg + (_redline / _rpmMax) * _sweepDeg;
    final redSweep = _sweepDeg - (_redline / _rpmMax) * _sweepDeg;
    final redPaint = Paint()
      ..color = const Color(0xFFFF3B46).withValues(alpha: 0.55)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 10
      ..strokeCap = StrokeCap.round;
    canvas.drawArc(
      rect,
      _degToRad(redStart),
      _degToRad(redSweep),
      false,
      redPaint,
    );

    final t = (rpm / _rpmMax).clamp(0.0, 1.0);
    if (t > 0.005) {
      final activePaint = Paint()
        ..color = t > (_redline / _rpmMax)
            ? const Color(0xFFFF3B46)
            : BluyeTheme.primaryCyan
        ..style = PaintingStyle.stroke
        ..strokeWidth = 10
        ..strokeCap = StrokeCap.round;
      canvas.drawArc(
        rect,
        _degToRad(_startDeg),
        _degToRad(_sweepDeg * t),
        false,
        activePaint,
      );
    }

    for (var k = 0; k <= 12; k += 2) {
      final a = _degToRad(_startDeg + (k / 12.0) * _sweepDeg);
      final isRed = k >= 10;
      final p1 = Offset(
        center.dx + (radius - 14) * math.cos(a),
        center.dy + (radius - 14) * math.sin(a),
      );
      final p2 = Offset(
        center.dx + (radius - 4) * math.cos(a),
        center.dy + (radius - 4) * math.sin(a),
      );
      canvas.drawLine(
        p1,
        p2,
        Paint()
          ..color = isRed ? const Color(0xFFFF3B46) : const Color(0xFF7FB8E6)
          ..strokeWidth = 2.5
          ..strokeCap = StrokeCap.round,
      );

      final tp = TextPainter(
        text: TextSpan(
          text: '$k',
          style: TextStyle(
            fontFamily: 'Rajdhani',
            fontSize: 14,
            fontWeight: FontWeight.w600,
            color: isRed ? const Color(0xFFFF6671) : const Color(0xFF9EC7EE),
          ),
        ),
        textDirection: TextDirection.ltr,
      )..layout();
      final lp = Offset(
        center.dx + (radius - 30) * math.cos(a) - tp.width / 2,
        center.dy + (radius - 30) * math.sin(a) - tp.height / 2,
      );
      tp.paint(canvas, lp);
    }

    final rpmLabel = TextPainter(
      text: const TextSpan(
        text: 'x1000 RPM',
        style: TextStyle(
          fontFamily: 'Rajdhani',
          fontSize: 11,
          letterSpacing: 2.0,
          color: Color(0xFF5E7DA3),
        ),
      ),
      textDirection: TextDirection.ltr,
    )..layout();
    rpmLabel.paint(canvas, Offset(center.dx - rpmLabel.width / 2, 74));

    final needleRad = _degToRad(_startDeg + t * _sweepDeg);
    final needleTip = Offset(
      center.dx + (radius - 26) * math.cos(needleRad),
      center.dy + (radius - 26) * math.sin(needleRad),
    );
    canvas.drawLine(
      center,
      needleTip,
      Paint()
        ..color = BluyeTheme.primaryCyan.withValues(alpha: 0.65)
        ..strokeWidth = 2.6
        ..strokeCap = StrokeCap.round,
    );
    canvas.drawCircle(
      center,
      6,
      Paint()..color = const Color(0xFF0A1222).withValues(alpha: 0.7),
    );
    canvas.drawCircle(
      center,
      6,
      Paint()
        ..color = BluyeTheme.primaryCyan.withValues(alpha: 0.55)
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.6,
    );
  }

  static double _degToRad(double deg) => deg * math.pi / 180.0;

  @override
  bool shouldRepaint(covariant _SpeedometerPainter oldDelegate) =>
      oldDelegate.rpm != rpm;
}

/// Center-bottom glowing voice caption banner matching `VoiceBanner.tsx`.
class BluyeVoiceBanner extends StatefulWidget {
  const BluyeVoiceBanner({
    super.key,
    required this.reply,
    required this.activeWaveform,
  });

  final String reply;
  final bool activeWaveform;

  @override
  State<BluyeVoiceBanner> createState() => _BluyeVoiceBannerState();
}

class _BluyeVoiceBannerState extends State<BluyeVoiceBanner>
    with SingleTickerProviderStateMixin {
  late final AnimationController _anim;
  static const List<double> _heights = [10, 18, 8, 22, 14, 20, 9];

  @override
  void initState() {
    super.initState();
    _anim = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 900),
    )..repeat(reverse: true);
  }

  @override
  void dispose() {
    _anim.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      key: const Key('voice_banner'),
      width: 600,
      constraints: const BoxConstraints(minHeight: 70),
      padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
      decoration: BoxDecoration(
        color: const Color(0xEB05101D),
        borderRadius: BorderRadius.circular(18),
        border: Border.all(
          color: BluyeTheme.primaryCyan.withValues(alpha: 0.52),
          width: 1.4,
        ),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: 0.65),
            blurRadius: 20,
            offset: const Offset(0, 6),
          ),
          BoxShadow(
            color: BluyeTheme.primaryCyan.withValues(alpha: 0.22),
            blurRadius: 22,
          ),
        ],
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.center,
        children: [
          AnimatedBuilder(
            animation: _anim,
            builder: (context, _) {
              return Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  for (var i = 0; i < _heights.length; i++)
                    Container(
                      width: 3.5,
                      height: widget.activeWaveform
                          ? _heights[i] *
                              (0.45 + 0.55 * math.sin(_anim.value * math.pi + i * 0.7).abs())
                          : _heights[i] * 0.55,
                      margin: const EdgeInsets.symmetric(horizontal: 2),
                      decoration: BoxDecoration(
                        color: BluyeTheme.primaryCyan,
                        borderRadius: BorderRadius.circular(99),
                      ),
                    ),
                ],
              );
            },
          ),
          const SizedBox(width: 16),
          Expanded(
            child: Text(
              widget.reply,
              maxLines: 3,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(
                color: Colors.white,
                fontSize: 20,
                fontWeight: FontWeight.w600,
                height: 1.25,
                shadows: [
                  Shadow(color: Colors.black, blurRadius: 8),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}
