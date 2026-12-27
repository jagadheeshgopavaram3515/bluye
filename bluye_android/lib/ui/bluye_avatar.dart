import 'dart:async';
import 'dart:math' as math;

import 'package:audioplayers/audioplayers.dart';
import 'package:material_ui/material_ui.dart';
import 'package:video_player/video_player.dart';

import 'bluye_theme.dart';

/// Bluye Dragon Avatar Engine ported faithfully from
/// `dashboard/components/BluyeAvatar.tsx`.
///
/// - `idle` (`assets/videos/ideal-default.mp4`) stays mounted and looping as the
///   permanent base layer so transitions never flash black.
/// - Active state/emotion clips crossfade (`400ms`) on top and dispose cleanly
///   after crossfade so Android hardware video decoders stay within limits.
/// - Reaction clips (`laughing`, `anger`, `hungry`) play synced audio MP3s.
class BluyeAvatar extends StatefulWidget {
  const BluyeAvatar({
    super.key,
    required this.state,
    required this.emotion,
    required this.mode,
    this.enableMediaPlayback = true,
    this.onReactionComplete,
  });

  final String state;
  final String emotion;
  final String mode;
  final bool enableMediaPlayback;
  final VoidCallback? onReactionComplete;

  @override
  State<BluyeAvatar> createState() => _BluyeAvatarState();
}

class _BluyeAvatarState extends State<BluyeAvatar> {
  static const Map<String, String> _clipFiles = {
    'idle': 'assets/videos/ideal-default.mp4',
    'startup': 'assets/videos/startup.mp4',
    'listening': 'assets/videos/listening.mp4',
    'thinking': 'assets/videos/thinking.mp4',
    'talking1': 'assets/videos/Talking.mp4',
    'talking2': 'assets/videos/Talking2.mp4',
    'talking3': 'assets/videos/Talking3.mp4',
    'laughing': 'assets/videos/laughing.mp4',
    'sad': 'assets/videos/Sad.mp4',
    'anger': 'assets/videos/anger.mp4',
    'hungry': 'assets/videos/hungry.mp4',
    'curious': 'assets/videos/Curious.mp4',
    'greeting': 'assets/videos/comming close happly.mp4',
    'goodbye': 'assets/videos/goodbye.mp4',
    'beastIn': 'assets/videos/beastmode activation.mp4',
    'beastLoop': 'assets/videos/being in beastmode.mp4',
    'beastOut': 'assets/videos/beast mode deactivation.mp4',
  };

  static const Map<String, String> _reactionAudio = {
    'laughing': 'audio/laughing.mp3',
    'anger': 'audio/anger.mp3',
    'hungry': 'audio/hunger.mp3',
  };

  static const Set<String> _loopingClips = {
    'idle',
    'listening',
    'thinking',
    'talking1',
    'talking2',
    'talking3',
    'sad',
    'curious',
    'goodbye',
    'beastLoop',
  };

  static const List<String> _talkingClips = [
    'talking1',
    'talking2',
    'talking3',
  ];

  final math.Random _rng = math.Random();
  VideoPlayerController? _idleController;
  VideoPlayerController? _overlayController;
  AudioPlayer? _audioPlayer;

  String _activeClip = 'startup';
  bool _startupComplete = false;
  bool _overlayReady = false;
  bool _beastActive = false;
  String _lastTalk = '';
  int _loadToken = 0;

  Timer? _talkTimer;
  Timer? _oneShotSafetyTimer;

  @override
  void initState() {
    super.initState();
    _beastActive = widget.mode == 'beast';
    if (widget.enableMediaPlayback) {
      _audioPlayer = AudioPlayer();
      _initIdleBase();
      _playClip('startup', oneShot: true, onEnded: _onStartupDone);
    } else {
      _startupComplete = true;
      _activeClip = 'idle';
    }
  }

  Future<void> _initIdleBase() async {
    final ctrl = VideoPlayerController.asset(
      _clipFiles['idle']!,
      videoPlayerOptions: VideoPlayerOptions(mixWithOthers: true),
    );
    await ctrl.initialize();
    await ctrl.setLooping(true);
    await ctrl.setVolume(0.0);
    await ctrl.play();
    if (!mounted) {
      await ctrl.dispose();
      return;
    }
    setState(() => _idleController = ctrl);
  }

  void _onStartupDone() {
    if (!mounted) return;
    _startupComplete = true;
    _syncFromProps();
  }

  @override
  void didUpdateWidget(covariant BluyeAvatar oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!_startupComplete) return;

    final beastNow = widget.mode == 'beast';
    if (beastNow != _beastActive) {
      _beastActive = beastNow;
      _stopTalkingRotation();
      if (beastNow) {
        _playClip(
          'beastIn',
          oneShot: true,
          onEnded: () {
            if (mounted && _beastActive) {
              _playClip('beastLoop');
            }
          },
        );
      } else {
        _playClip(
          'beastOut',
          oneShot: true,
          onEnded: _syncFromProps,
        );
      }
      return;
    }

    if (oldWidget.state != widget.state ||
        oldWidget.emotion != widget.emotion ||
        oldWidget.mode != widget.mode) {
      _syncFromProps();
    }
  }

  void _syncFromProps() {
    if (_beastActive) {
      if (_activeClip != 'beastIn' && _activeClip != 'beastLoop') {
        _playClip('beastLoop');
      }
      return;
    }

    final emo = widget.emotion;
    final st = widget.state;

    // Explicit reaction clips take priority when triggered.
    if (emo == 'laughing' || emo == 'anger' || emo == 'hungry') {
      _stopTalkingRotation();
      _playReaction(emo);
      return;
    }
    if (emo == 'sad' || emo == 'curious' || emo == 'goodbye') {
      _stopTalkingRotation();
      _playClip(emo);
      return;
    }
    if (emo == 'greeting') {
      _stopTalkingRotation();
      _playClip('greeting', oneShot: true, onEnded: _afterExpression);
      return;
    }

    if (st == 'listening') {
      _stopTalkingRotation();
      _playClip('listening');
    } else if (st == 'thinking') {
      _stopTalkingRotation();
      _playClip('thinking');
    } else if (st == 'speaking') {
      _startTalkingRotation();
    } else {
      _stopTalkingRotation();
      _playClip('idle');
    }
  }

  void _afterExpression() {
    if (!mounted) return;
    if (widget.state == 'speaking') {
      _startTalkingRotation();
    } else {
      _playClip('idle');
    }
  }

  void _startTalkingRotation() {
    if (_talkTimer != null) return;
    void pick() {
      if (!mounted) return;
      var next = _lastTalk;
      while (next == _lastTalk) {
        next = _talkingClips[_rng.nextInt(_talkingClips.length)];
      }
      _lastTalk = next;
      _playClip(next);
      _talkTimer?.cancel();
      _talkTimer = Timer(
        Duration(milliseconds: 2500 + _rng.nextInt(1500)),
        pick,
      );
    }

    pick();
  }

  void _stopTalkingRotation() {
    _talkTimer?.cancel();
    _talkTimer = null;
  }

  Future<void> _playReaction(String clip) async {
    final audioAsset = _reactionAudio[clip];
    if (widget.enableMediaPlayback && audioAsset != null && _audioPlayer != null) {
      unawaited(
        _audioPlayer!.stop().then((_) => _audioPlayer!.play(AssetSource(audioAsset))),
      );
    }
    await _playClip(
      clip,
      oneShot: true,
      onEnded: () {
        widget.onReactionComplete?.call();
        _afterExpression();
      },
    );
  }

  Future<void> _playClip(
    String clip, {
    bool oneShot = false,
    VoidCallback? onEnded,
  }) async {
    _oneShotSafetyTimer?.cancel();
    _oneShotSafetyTimer = null;

    if (!widget.enableMediaPlayback) {
      if (mounted) {
        setState(() {
          _activeClip = clip;
          _overlayReady = clip != 'idle';
        });
      }
      return;
    }

    if (clip == 'idle') {
      final old = _overlayController;
      _overlayController = null;
      if (mounted) {
        setState(() {
          _activeClip = 'idle';
          _overlayReady = false;
        });
      }
      await old?.dispose();
      return;
    }

    final assetPath = _clipFiles[clip];
    if (assetPath == null) return;

    final token = ++_loadToken;
    final oldOverlay = _overlayController;
    final nextCtrl = VideoPlayerController.asset(
      assetPath,
      videoPlayerOptions: VideoPlayerOptions(mixWithOthers: true),
    );

    try {
      await nextCtrl.initialize();
      if (!mounted || token != _loadToken) {
        await nextCtrl.dispose();
        return;
      }

      final shouldLoop = !oneShot && _loopingClips.contains(clip);
      await nextCtrl.setLooping(shouldLoop);
      await nextCtrl.setVolume(0.0);

      var finished = false;
      void completeOnce() {
        if (finished || token != _loadToken) return;
        finished = true;
        _oneShotSafetyTimer?.cancel();
        onEnded?.call();
      }

      if (oneShot) {
        nextCtrl.addListener(() {
          final val = nextCtrl.value;
          if (val.isInitialized &&
              val.duration > Duration.zero &&
              val.position >= val.duration - const Duration(milliseconds: 90)) {
            completeOnce();
          }
        });
        final safetyMs = (nextCtrl.value.duration.inMilliseconds + 600).clamp(1500, 9000);
        _oneShotSafetyTimer = Timer(Duration(milliseconds: safetyMs), completeOnce);
      }

      await nextCtrl.play();
      _overlayController = nextCtrl;
      if (mounted) {
        setState(() {
          _activeClip = clip;
          _overlayReady = true;
        });
      }
      if (oldOverlay != null && oldOverlay != nextCtrl) {
        Future<void>.delayed(const Duration(milliseconds: 350), () {
          oldOverlay.dispose();
        });
      }
    } catch (_) {
      await nextCtrl.dispose();
    }
  }

  @override
  void dispose() {
    _talkTimer?.cancel();
    _oneShotSafetyTimer?.cancel();
    _idleController?.dispose();
    _overlayController?.dispose();
    _audioPlayer?.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final idleCtrl = _idleController;
    final overlayCtrl = _overlayController;

    return Stack(
      fit: StackFit.expand,
      children: [
        // Fallback dark dragon backdrop while base decoder warms or in widget tests.
        Container(
          decoration: const BoxDecoration(
            gradient: RadialGradient(
              center: Alignment(0, -0.15),
              radius: 0.95,
              colors: [
                Color(0xFF0E2744),
                Color(0xFF06101D),
                Color(0xFF020408),
              ],
            ),
          ),
          child: widget.enableMediaPlayback
              ? const SizedBox.shrink()
              : Center(
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(
                        Icons.auto_awesome,
                        size: 86,
                        color: BluyeTheme.primaryCyan.withValues(alpha: 0.55),
                      ),
                      const SizedBox(height: 8),
                      Text(
                        'BLUYE · ${_activeClip.toUpperCase()}',
                        style: const TextStyle(
                          color: BluyeTheme.textSecondary,
                          fontSize: 16,
                          fontWeight: FontWeight.w700,
                          letterSpacing: 2.2,
                        ),
                      ),
                    ],
                  ),
                ),
        ),
        if (idleCtrl != null && idleCtrl.value.isInitialized)
          SizedBox.expand(
            child: FittedBox(
              fit: BoxFit.cover,
              child: SizedBox(
                width: idleCtrl.value.size.width,
                height: idleCtrl.value.size.height,
                child: VideoPlayer(idleCtrl),
              ),
            ),
          ),
        AnimatedOpacity(
          opacity: (_overlayReady &&
                  overlayCtrl != null &&
                  overlayCtrl.value.isInitialized &&
                  _activeClip != 'idle')
              ? 1.0
              : 0.0,
          duration: const Duration(milliseconds: 350),
          child: (overlayCtrl != null && overlayCtrl.value.isInitialized)
              ? SizedBox.expand(
                  child: FittedBox(
                    fit: BoxFit.cover,
                    child: SizedBox(
                      width: overlayCtrl.value.size.width,
                      height: overlayCtrl.value.size.height,
                      child: VideoPlayer(overlayCtrl),
                    ),
                  ),
                )
              : const SizedBox.shrink(),
        ),
      ],
    );
  }
}
