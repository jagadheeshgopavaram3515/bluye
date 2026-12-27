import 'package:material_ui/material_ui.dart';

import '../models/navigation_models.dart';
import '../services/bluye_assistant_controller.dart';
import '../services/credential_store.dart';
import '../services/device_status_service.dart';
import '../services/gemini_client.dart';
import '../services/navigation_service.dart';
import 'bluye_avatar.dart';
import 'bluye_dashboard_widgets.dart';
import 'bluye_map_view.dart';
import 'bluye_settings_screen.dart';
import 'bluye_theme.dart';
import 'navigation_hud.dart';

/// Restored Bluye horizontal cockpit dashboard (`dashboard/app/page.tsx`):
/// - Full-screen `BluyeAvatar` (`BoxFit.cover`, zero black bars, zero stretch)
/// - Proportional 720p-tall HUD stage expanding horizontally to match 20:9
///   phones (`SafeArea`-protected against punch-hole cutouts)
/// - Larger Mic (`54x54`) & Ask/Reactions buttons + readable `VoiceBanner`
/// - Integrated right-side ORS/OSM navigation overlay
class BluyeCockpitScreen extends StatefulWidget {
  const BluyeCockpitScreen({
    super.key,
    required this.service,
    required this.assistant,
    required this.credentialStore,
    required this.geminiClient,
    required this.deviceStatusService,
    this.useNetworkTiles = true,
    this.enableAvatarMedia = true,
  });

  final NavigationService service;
  final BluyeAssistantController assistant;
  final CredentialStore credentialStore;
  final GeminiClient geminiClient;
  final DeviceStatusService deviceStatusService;
  final bool useNetworkTiles;
  final bool enableAvatarMedia;

  @override
  State<BluyeCockpitScreen> createState() => _BluyeCockpitScreenState();
}

class _BluyeCockpitScreenState extends State<BluyeCockpitScreen> {
  final TextEditingController _promptController = TextEditingController();
  bool _navPanelOpen = false;
  bool _mapExpanded = false;

  @override
  void dispose() {
    _promptController.dispose();
    super.dispose();
  }

  Future<void> _submitPrompt() async {
    final text = _promptController.text.trim();
    if (text.isEmpty) return;
    _promptController.clear();
    FocusScope.of(context).unfocus();
    await widget.assistant.handleUserPrompt(text);
  }

  Future<void> _openAssistantControlsSheet() async {
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: const Color(0xFF071322),
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (ctx) => ListenableBuilder(
        listenable: widget.assistant,
        builder: (ctx, _) => Padding(
          padding: EdgeInsets.only(
            left: 20,
            right: 20,
            top: 18,
            bottom: MediaQuery.of(ctx).viewInsets.bottom + 18,
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Text(
                'BLUYE VOICE & REACTIONS',
                style: TextStyle(
                  color: BluyeTheme.primaryCyan,
                  fontWeight: FontWeight.w700,
                  letterSpacing: 1.4,
                  fontSize: 13,
                ),
              ),
              const SizedBox(height: 10),
              Row(
                children: [
                  Expanded(
                    child: TextField(
                      key: const Key('bluye_prompt_input'),
                      controller: _promptController,
                      onSubmitted: (_) async {
                        await _submitPrompt();
                        if (ctx.mounted) Navigator.of(ctx).pop();
                      },
                      style: const TextStyle(color: Colors.white, fontSize: 15),
                      decoration: const InputDecoration(
                        hintText:
                            'Talk to Bluye or say "Navigate to Kurnool"...',
                        isDense: true,
                        contentPadding:
                            EdgeInsets.symmetric(horizontal: 12, vertical: 11),
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  ElevatedButton(
                    key: const Key('bluye_prompt_send'),
                    onPressed: () async {
                      await _submitPrompt();
                      if (ctx.mounted) Navigator.of(ctx).pop();
                    },
                    style: ElevatedButton.styleFrom(
                      backgroundColor: BluyeTheme.primaryCyan,
                      foregroundColor: const Color(0xFF04101C),
                      padding: const EdgeInsets.symmetric(
                        horizontal: 16,
                        vertical: 12,
                      ),
                    ),
                    child: const Text(
                      'Send',
                      style: TextStyle(fontWeight: FontWeight.w700),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 12),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  _ReactionChip(
                    label: 'Laugh',
                    onTap: () => widget.assistant.triggerReaction('laughing'),
                  ),
                  _ReactionChip(
                    label: 'Anger',
                    onTap: () => widget.assistant.triggerReaction('anger'),
                  ),
                  _ReactionChip(
                    label: 'Hungry',
                    onTap: () => widget.assistant.triggerReaction('hungry'),
                  ),
                  _ReactionChip(
                    label: 'Sad',
                    onTap: () => widget.assistant.triggerReaction('sad'),
                  ),
                  _ReactionChip(
                    label: 'Curious',
                    onTap: () => widget.assistant.triggerReaction('curious'),
                  ),
                  _ReactionChip(
                    label: 'Beast',
                    active: widget.assistant.mode == 'beast',
                    onTap: () => widget.assistant.setBeastMode(
                      widget.assistant.mode != 'beast',
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }

  Future<void> _openSettingsSheet() async {
    await Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => BluyeSettingsScreen(
          credentialStore: widget.credentialStore,
          geminiClient: widget.geminiClient,
          navigationService: widget.service,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: Listenable.merge([
        widget.service,
        widget.assistant,
        widget.deviceStatusService,
      ]),
      builder: (context, _) {
        final gps = widget.service.gps;
        final dev = widget.deviceStatusService.snapshot;
        final snap = widget.service.snapshot;
        final clarify = widget.service.clarification;
        final showNav = snap.active ||
            snap.phase == RoutePhase.searching ||
            snap.phase == RoutePhase.routing ||
            snap.phase == RoutePhase.arrived ||
            snap.phase == RoutePhase.error ||
            _navPanelOpen;

        return Scaffold(
          backgroundColor: Colors.black,
          resizeToAvoidBottomInset: false,
          body: Stack(
            children: [
              // ---- 1. Full-bleed Dragon Avatar across entire screen (zero black bars, zero stretch) ----
              Positioned.fill(
                child: BluyeAvatar(
                  state: widget.assistant.state,
                  emotion: widget.assistant.emotion,
                  mode: widget.assistant.mode,
                  enableMediaPlayback: widget.enableAvatarMedia,
                  onReactionComplete: widget.assistant.onReactionClipFinished,
                ),
              ),

              // ---- 2. Edge vignette ----
              Positioned.fill(
                child: IgnorePointer(
                  child: Stack(
                    children: [
                      Container(
                        decoration: const BoxDecoration(
                          gradient: LinearGradient(
                            begin: Alignment.centerLeft,
                            end: Alignment.centerRight,
                            stops: [0.0, 0.22, 0.78, 1.0],
                            colors: [
                              Color(0x9E05080F),
                              Color(0x0005080F),
                              Color(0x0005080F),
                              Color(0x9E05080F),
                            ],
                          ),
                        ),
                      ),
                      Container(
                        decoration: const BoxDecoration(
                          gradient: LinearGradient(
                            begin: Alignment.topCenter,
                            end: Alignment.bottomCenter,
                            stops: [0.0, 0.14, 0.70, 1.0],
                            colors: [
                              Color(0x8C05080F),
                              Color(0x0005080F),
                              Color(0x0005080F),
                              Color(0xA805080F),
                            ],
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),

              // ---- 3. Responsive 720p-tall HUD stage inside SafeArea ----
              SafeArea(
                minimum: const EdgeInsets.symmetric(horizontal: 6),
                child: LayoutBuilder(
                  builder: (context, constraints) {
                    final aspect = constraints.maxHeight > 0
                        ? constraints.maxWidth / constraints.maxHeight
                        : 16.0 / 9.0;
                    final stageWidth = (720.0 * aspect).clamp(1280.0, 1800.0);

                    return SizedBox.expand(
                      child: FittedBox(
                        fit: BoxFit.contain,
                        child: SizedBox(
                          width: stageWidth,
                          height: 720,
                          child: Stack(
                            children: [
                              // Top status bar
                              Positioned(
                                top: 0,
                                left: 0,
                                right: 0,
                                child: BluyeStatusBar(
                                  deviceStatus: dev,
                                  gps: gps,
                                  navActive: snap.active,
                                  assistantState: widget.assistant.state,
                                  mode: widget.assistant.mode,
                                  onOpenNav: () => setState(
                                    () => _navPanelOpen = !_navPanelOpen,
                                  ),
                                  onOpenSettings: _openSettingsSheet,
                                ),
                              ),

                              // Left speedometer (real smoothed GPS speed)
                              Positioned(
                                left: 26,
                                top: 150,
                                child: BluyeSpeedometer(
                                  speedKmh: widget.service.smoothedSpeedKmh,
                                  gpsAvailable:
                                      gps.connected && gps.hasCoordinate,
                                ),
                              ),

                              // Right integrated navigation overlay
                              if (showNav)
                                Positioned(
                                  right: 26,
                                  top: _mapExpanded ? 54 : 150,
                                  width: _mapExpanded ? 740 : 370,
                                  height: _mapExpanded ? 560 : 370,
                                  child: Container(
                                    key: const Key('nav_overlay_panel'),
                                    decoration: BoxDecoration(
                                      color: BluyeTheme.mapBg,
                                      borderRadius: BorderRadius.circular(22),
                                      border: Border.all(
                                        color: BluyeTheme.primaryCyan
                                            .withValues(alpha: 0.35),
                                        width: 1.3,
                                      ),
                                      boxShadow: [
                                        BoxShadow(
                                          color: Colors.black
                                              .withValues(alpha: 0.7),
                                          blurRadius: 24,
                                        ),
                                      ],
                                    ),
                                    clipBehavior: Clip.antiAlias,
                                    child: Stack(
                                      children: [
                                        Positioned.fill(
                                          child: BluyeMapView(
                                            gps: gps,
                                            snapshot: snap,
                                            followMode:
                                                widget.service.followMode,
                                            onFollowChanged:
                                                widget.service.setFollowMode,
                                            useNetworkTiles:
                                                widget.useNetworkTiles,
                                          ),
                                        ),
                                        Positioned(
                                          top: 8,
                                          left: 8,
                                          right: 72,
                                          child: GpsStatusPill(
                                            gps: gps,
                                            onRequestPermission: widget.service
                                                .requestLocationPermission,
                                            onOpenLocationSettings: widget
                                                .service.openLocationSettings,
                                            onOpenAppSettings:
                                                widget.service.openAppSettings,
                                          ),
                                        ),
                                        Positioned(
                                          top: 8,
                                          right: 8,
                                          child: Row(
                                            mainAxisSize: MainAxisSize.min,
                                            children: [
                                              _CornerCircleButton(
                                                icon: _mapExpanded
                                                    ? Icons
                                                        .close_fullscreen_rounded
                                                    : Icons.open_in_full_rounded,
                                                onTap: () => setState(
                                                  () => _mapExpanded =
                                                      !_mapExpanded,
                                                ),
                                              ),
                                              const SizedBox(width: 6),
                                              _CornerCircleButton(
                                                key: const Key(
                                                  'close_nav_overlay_button',
                                                ),
                                                icon: Icons.close_rounded,
                                                onTap: () {
                                                  widget.service.cancelRoute();
                                                  setState(() {
                                                    _navPanelOpen = false;
                                                    _mapExpanded = false;
                                                  });
                                                },
                                              ),
                                            ],
                                          ),
                                        ),
                                        Positioned(
                                          left: 8,
                                          right: 8,
                                          bottom: 8,
                                          child: Column(
                                            mainAxisSize: MainAxisSize.min,
                                            children: [
                                              if (clarify.pending) ...[
                                                ClarificationCard(
                                                  clarification: clarify,
                                                  onChoose: widget.service
                                                      .chooseClarification,
                                                  onDismiss: widget.service
                                                      .dismissClarification,
                                                ),
                                                const SizedBox(height: 6),
                                              ],
                                              if (snap.active ||
                                                  snap.phase ==
                                                      RoutePhase.arrived ||
                                                  snap.phase ==
                                                      RoutePhase.error)
                                                ActiveRouteHudCard(
                                                  snapshot: snap,
                                                  onCancel:
                                                      widget.service.cancelRoute,
                                                )
                                              else
                                                DestinationSearchCard(
                                                  service: widget.service,
                                                  onOpenSettings:
                                                      _openSettingsSheet,
                                                ),
                                            ],
                                          ),
                                        ),
                                      ],
                                    ),
                                  ),
                                )
                              else if (clarify.pending)
                                Positioned(
                                  right: 26,
                                  top: 150,
                                  width: 370,
                                  child: ClarificationCard(
                                    clarification: clarify,
                                    onChoose:
                                        widget.service.chooseClarification,
                                    onDismiss:
                                        widget.service.dismissClarification,
                                  ),
                                ),

                              // Center Bottom: Voice Banner (bottom 92, width 600)
                              Positioned(
                                bottom: 92,
                                left: (stageWidth - 600) / 2,
                                child: GestureDetector(
                                  onTap: _openAssistantControlsSheet,
                                  child: BluyeVoiceBanner(
                                    reply: widget.assistant.reply,
                                    activeWaveform:
                                        widget.assistant.state == 'speaking' ||
                                            widget.assistant.state ==
                                                'listening',
                                  ),
                                ),
                              ),

                              // Bottom-right larger touch controls (Mic 54x54 + Ask/Reactions)
                              Positioned(
                                right: 26,
                                bottom: 22,
                                child: Row(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    InkWell(
                                      key: const Key('bluye_controls_button'),
                                      onTap: _openAssistantControlsSheet,
                                      borderRadius: BorderRadius.circular(999),
                                      child: Container(
                                        constraints: const BoxConstraints(
                                          minHeight: 48,
                                        ),
                                        padding: const EdgeInsets.symmetric(
                                          horizontal: 16,
                                          vertical: 11,
                                        ),
                                        decoration: BoxDecoration(
                                          color: const Color(0xCC05101D),
                                          borderRadius:
                                              BorderRadius.circular(999),
                                          border: Border.all(
                                            color: BluyeTheme.primaryCyan
                                                .withValues(alpha: 0.45),
                                            width: 1.3,
                                          ),
                                          boxShadow: [
                                            BoxShadow(
                                              color: Colors.black
                                                  .withValues(alpha: 0.55),
                                              blurRadius: 14,
                                            ),
                                          ],
                                        ),
                                        child: const Row(
                                          mainAxisSize: MainAxisSize.min,
                                          children: [
                                            Icon(
                                              Icons.bolt_rounded,
                                              color: BluyeTheme.primaryCyan,
                                              size: 18,
                                            ),
                                            SizedBox(width: 6),
                                            Text(
                                              'ASK / REACTIONS',
                                              style: TextStyle(
                                                color: BluyeTheme.textPrimary,
                                                fontSize: 13,
                                                fontWeight: FontWeight.w700,
                                                letterSpacing: 1.0,
                                              ),
                                            ),
                                          ],
                                        ),
                                      ),
                                    ),
                                    const SizedBox(width: 12),
                                    InkWell(
                                      key: const Key('bluye_mic_button'),
                                      onTap: widget.assistant.toggleListening,
                                      borderRadius: BorderRadius.circular(999),
                                      child: Container(
                                        width: 54,
                                        height: 54,
                                        decoration: BoxDecoration(
                                          shape: BoxShape.circle,
                                          color: widget.assistant.listening
                                              ? BluyeTheme.primaryCyan
                                              : const Color(0xD905101D),
                                          border: Border.all(
                                            color: BluyeTheme.primaryCyan,
                                            width: 1.8,
                                          ),
                                          boxShadow: [
                                            BoxShadow(
                                              color: BluyeTheme.primaryCyan
                                                  .withValues(
                                                alpha: widget.assistant.listening
                                                    ? 0.65
                                                    : 0.25,
                                              ),
                                              blurRadius: 18,
                                            ),
                                          ],
                                        ),
                                        child: Icon(
                                          widget.assistant.listening
                                              ? Icons.mic_rounded
                                              : Icons.mic_none_rounded,
                                          color: widget.assistant.listening
                                              ? const Color(0xFF04101C)
                                              : BluyeTheme.primaryCyan,
                                          size: 26,
                                        ),
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    );
                  },
                ),
              ),
            ],
          ),
        );
      },
    );
  }
}

class _CornerCircleButton extends StatelessWidget {
  const _CornerCircleButton({
    super.key,
    required this.icon,
    required this.onTap,
  });

  final IconData icon;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(999),
      child: Container(
        width: 32,
        height: 32,
        decoration: BoxDecoration(
          shape: BoxShape.circle,
          color: const Color(0xD907111F),
          border: Border.all(color: Colors.white.withValues(alpha: 0.24)),
        ),
        child: Icon(icon, size: 17, color: Colors.white),
      ),
    );
  }
}

class _ReactionChip extends StatelessWidget {
  const _ReactionChip({
    required this.label,
    required this.onTap,
    this.active = false,
  });

  final String label;
  final VoidCallback onTap;
  final bool active;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(999),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 7),
        decoration: BoxDecoration(
          color: active
              ? BluyeTheme.danger.withValues(alpha: 0.25)
              : const Color(0xFF0A1728),
          borderRadius: BorderRadius.circular(999),
          border: Border.all(
            color: active
                ? BluyeTheme.danger
                : BluyeTheme.primaryCyan.withValues(alpha: 0.35),
          ),
        ),
        child: Text(
          label,
          style: TextStyle(
            color: active ? BluyeTheme.danger : BluyeTheme.textSecondary,
            fontSize: 13,
            fontWeight: FontWeight.w700,
          ),
        ),
      ),
    );
  }
}
