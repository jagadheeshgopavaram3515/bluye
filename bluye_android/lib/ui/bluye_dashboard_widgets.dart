import 'dart:async';
import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import 'bluye_theme.dart';

/// Top 44px status bar matching `dashboard/components/StatusBar.tsx` +
/// `BackendStatus.tsx`.
class BluyeStatusBar extends StatefulWidget {
  const BluyeStatusBar({
    super.key,
    required this.connected,
    required this.assistantState,
    required this.mode,
    required this.gpsConnected,
    required this.onOpenNav,
    required this.onOpenSettings,
  });

  final bool connected;
  final String assistantState;
  final String mode;
  final bool gpsConnected;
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
    final beast = widget.mode != 'normal';
    final dotColor = widget.gpsConnected
        ? BluyeTheme.success
        : BluyeTheme.primaryCyan;

    return SizedBox(
      height: 46,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 24),
        child: Stack(
          alignment: Alignment.center,
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Row(
                  children: [
                    const Icon(
                      Icons.bluetooth_rounded,
                      color: BluyeTheme.primaryCyan,
                      size: 17,
                    ),
                    const SizedBox(width: 6),
                    Text(
                      widget.connected ? 'Connected' : 'Offline',
                      style: const TextStyle(
                        color: Color(0xFFCFE4FF),
                        fontSize: 15,
                        fontWeight: FontWeight.w500,
                        letterSpacing: 0.5,
                      ),
                    ),
                    const SizedBox(width: 14),
                    const Icon(
                      Icons.signal_cellular_alt_rounded,
                      color: BluyeTheme.primaryCyan,
                      size: 16,
                    ),
                    const SizedBox(width: 6),
                    const Icon(
                      Icons.smartphone_rounded,
                      color: BluyeTheme.primaryCyan,
                      size: 15,
                    ),
                  ],
                ),
                Row(
                  children: [
                    const Icon(
                      Icons.wb_sunny_rounded,
                      color: BluyeTheme.offRouteAmber,
                      size: 16,
                    ),
                    const SizedBox(width: 6),
                    const Text(
                      '28°C',
                      style: TextStyle(
                        color: Color(0xFFCFE4FF),
                        fontSize: 14,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    const SizedBox(width: 6),
                    const Icon(
                      Icons.cloud_rounded,
                      color: Color(0xFF8FB2D8),
                      size: 17,
                    ),
                    const SizedBox(width: 12),
                    Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 10,
                        vertical: 4,
                      ),
                      decoration: BoxDecoration(
                        color: Colors.black.withValues(alpha: 0.55),
                        borderRadius: BorderRadius.circular(999),
                        border: Border.all(
                          color: Colors.white.withValues(alpha: 0.14),
                        ),
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Container(
                            width: 7,
                            height: 7,
                            decoration: BoxDecoration(
                              shape: BoxShape.circle,
                              color: dotColor,
                              boxShadow: [
                                BoxShadow(
                                  color: dotColor.withValues(alpha: 0.7),
                                  blurRadius: 8,
                                ),
                              ],
                            ),
                          ),
                          const SizedBox(width: 6),
                          Text(
                            widget.gpsConnected ? 'GPS LIVE' : 'ANDROID',
                            style: TextStyle(
                              color: dotColor,
                              fontSize: 11,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                          Text(
                            ' · ${widget.assistantState}${beast ? ' · ${widget.mode}' : ''}',
                            style: const TextStyle(
                              color: Color(0xFF8FB2D8),
                              fontSize: 11,
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(width: 8),
                    InkWell(
                      key: const Key('topbar_nav_button'),
                      onTap: widget.onOpenNav,
                      borderRadius: BorderRadius.circular(999),
                      child: Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 10,
                          vertical: 4,
                        ),
                        decoration: BoxDecoration(
                          color: BluyeTheme.primaryCyan.withValues(alpha: 0.14),
                          borderRadius: BorderRadius.circular(999),
                          border: Border.all(
                            color: BluyeTheme.primaryCyan.withValues(alpha: 0.45),
                          ),
                        ),
                        child: const Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Icon(
                              Icons.map_rounded,
                              color: BluyeTheme.primaryCyan,
                              size: 14,
                            ),
                            SizedBox(width: 4),
                            Text(
                              'NAV',
                              style: TextStyle(
                                color: BluyeTheme.primaryCyan,
                                fontSize: 11,
                                fontWeight: FontWeight.w700,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(width: 6),
                    InkWell(
                      key: const Key('nav_settings_button'),
                      onTap: widget.onOpenSettings,
                      borderRadius: BorderRadius.circular(999),
                      child: const Padding(
                        padding: EdgeInsets.all(4),
                        child: Icon(
                          Icons.tune_rounded,
                          color: BluyeTheme.textSecondary,
                          size: 18,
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
                fontSize: 17,
                fontWeight: FontWeight.w600,
                letterSpacing: 3.0,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// Glowing 360x360 motorcycle speedometer matching `Speedometer.tsx`.
class BluyeSpeedometer extends StatelessWidget {
  const BluyeSpeedometer({
    super.key,
    required this.speedKmh,
    this.rpm,
  });

  final double speedKmh;
  final double? rpm;

  @override
  Widget build(BuildContext context) {
    final effectiveRpm = rpm ?? (1200.0 + speedKmh * 65.0).clamp(0.0, 12000.0);
    final speedDigits = speedKmh.round().clamp(0, 299).toString().padLeft(3, '0');

    return SizedBox(
      width: 360,
      height: 360,
      child: Stack(
        alignment: Alignment.center,
        children: [
          CustomPaint(
            size: const Size(360, 360),
            painter: _SpeedometerPainter(rpm: effectiveRpm),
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
                'GEAR',
                style: TextStyle(
                  color: Color(0xFF5E7DA3),
                  fontSize: 11,
                  fontWeight: FontWeight.w600,
                  letterSpacing: 1.8,
                ),
              ),
              Text(
                speedKmh > 1 ? '${(speedKmh / 20).ceil().clamp(1, 6)}' : '0',
                style: TextStyle(
                  color: BluyeTheme.primaryCyan,
                  fontSize: 34,
                  fontWeight: FontWeight.w700,
                  height: 1.0,
                  shadows: [
                    Shadow(
                      color: BluyeTheme.primaryCyan.withValues(alpha: 0.5),
                      blurRadius: 14,
                    ),
                  ],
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
