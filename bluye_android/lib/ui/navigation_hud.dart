import 'package:material_ui/material_ui.dart';

import '../models/navigation_models.dart';
import '../services/navigation_service.dart';
import '../services/personal_places_store.dart';
import 'bluye_theme.dart';

class GpsStatusPill extends StatelessWidget {
  const GpsStatusPill({
    super.key,
    required this.gps,
    required this.onRequestPermission,
    required this.onOpenLocationSettings,
    required this.onOpenAppSettings,
  });

  final LocationFix gps;
  final VoidCallback onRequestPermission;
  final VoidCallback onOpenLocationSettings;
  final VoidCallback onOpenAppSettings;

  @override
  Widget build(BuildContext context) {
    final String label;
    final Color dotColor;
    String? actionLabel;
    VoidCallback? action;

    if (gps.status == GpsPermissionStatus.denied) {
      label = 'GPS PERMISSION DENIED';
      dotColor = BluyeTheme.danger;
      actionLabel = 'Grant';
      action = onRequestPermission;
    } else if (gps.status == GpsPermissionStatus.disabled) {
      label = 'GPS DISABLED';
      dotColor = BluyeTheme.offRouteAmber;
      actionLabel = 'Enable';
      action = onOpenLocationSettings;
    } else if (!gps.connected || !gps.hasCoordinate) {
      label = 'WAITING FOR GPS FIX';
      dotColor = BluyeTheme.offRouteAmber;
    } else if (gps.isWeak) {
      label = 'GPS WEAK (±${gps.accuracy!.round()}m)';
      dotColor = BluyeTheme.offRouteAmber;
    } else {
      final acc = gps.accuracy == null ? '' : ' ±${gps.accuracy!.round()}m';
      label = 'GPS LIVE$acc';
      dotColor = BluyeTheme.success;
    }

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BluyeTheme.hudPanelDecoration(
        borderColor: dotColor.withValues(alpha: 0.45),
        radius: 14,
      ),
      child: Wrap(
        spacing: 7,
        runSpacing: 4,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          Container(
            width: 8,
            height: 8,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              color: dotColor,
              boxShadow: [
                BoxShadow(
                  color: dotColor.withValues(alpha: 0.65),
                  blurRadius: 8,
                ),
              ],
            ),
          ),
          Text(
            label,
            style: TextStyle(
              color: dotColor,
              fontSize: 11,
              fontWeight: FontWeight.w700,
              letterSpacing: 0.6,
            ),
          ),
          if (action != null && actionLabel != null)
            InkWell(
              onTap: action,
              borderRadius: BorderRadius.circular(8),
              child: Container(
                padding:
                    const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                decoration: BoxDecoration(
                  color: dotColor.withValues(alpha: 0.18),
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: dotColor.withValues(alpha: 0.5)),
                ),
                child: Text(
                  actionLabel,
                  style: TextStyle(
                    color: dotColor,
                    fontSize: 11,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
            ),
          if (gps.status == GpsPermissionStatus.denied)
            InkWell(
              onTap: onOpenAppSettings,
              child: const Padding(
                padding: EdgeInsets.symmetric(horizontal: 4, vertical: 2),
                child: Text(
                  'Settings',
                  style: TextStyle(
                    color: BluyeTheme.textSecondary,
                    fontSize: 11,
                    decoration: TextDecoration.underline,
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}

class DestinationSearchCard extends StatefulWidget {
  const DestinationSearchCard({
    super.key,
    required this.service,
    required this.onOpenSettings,
  });

  final NavigationService service;
  final VoidCallback onOpenSettings;

  @override
  State<DestinationSearchCard> createState() => _DestinationSearchCardState();
}

class _DestinationSearchCardState extends State<DestinationSearchCard> {
  final TextEditingController _controller = TextEditingController();

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final text = _controller.text.trim();
    if (text.isEmpty) return;
    FocusScope.of(context).unfocus();
    await widget.service.navigateToQuery(text);
  }

  @override
  Widget build(BuildContext context) {
    final snap = widget.service.snapshot;
    final busy = snap.phase == RoutePhase.searching ||
        snap.phase == RoutePhase.routing;

    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BluyeTheme.hudPanelDecoration(radius: 16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        mainAxisSize: MainAxisSize.min,
        children: [
          Row(
            children: [
              const Icon(
                Icons.explore_rounded,
                color: BluyeTheme.primaryCyan,
                size: 18,
              ),
              const SizedBox(width: 8),
              const Expanded(
                child: Text(
                  'BLUYE NAVIGATION',
                  style: TextStyle(
                    color: BluyeTheme.textSecondary,
                    fontWeight: FontWeight.w800,
                    fontSize: 12,
                    letterSpacing: 1.4,
                  ),
                ),
              ),
              if (!widget.service.hasOrsKey)
                InkWell(
                  onTap: widget.onOpenSettings,
                  borderRadius: BorderRadius.circular(8),
                  child: Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 8,
                      vertical: 3,
                    ),
                    decoration: BoxDecoration(
                      color: BluyeTheme.offRouteAmber.withValues(alpha: 0.16),
                      borderRadius: BorderRadius.circular(8),
                      border: Border.all(
                        color: BluyeTheme.offRouteAmber.withValues(alpha: 0.55),
                      ),
                    ),
                    child: const Text(
                      'Add ORS Key',
                      style: TextStyle(
                        color: BluyeTheme.offRouteAmber,
                        fontSize: 11,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                ),
              const SizedBox(width: 6),
              IconButton(
                key: const Key('nav_settings_button'),
                onPressed: widget.onOpenSettings,
                icon: const Icon(
                  Icons.tune_rounded,
                  color: BluyeTheme.textSecondary,
                  size: 20,
                ),
                tooltip: 'Navigation & Key Settings',
                constraints: const BoxConstraints(minWidth: 34, minHeight: 34),
                padding: EdgeInsets.zero,
              ),
            ],
          ),
          const SizedBox(height: 8),
          Row(
            children: [
              Expanded(
                child: TextField(
                  key: const Key('destination_search_input'),
                  controller: _controller,
                  textInputAction: TextInputAction.search,
                  onSubmitted: (_) => _submit(),
                  style: const TextStyle(
                    color: BluyeTheme.textPrimary,
                    fontSize: 14,
                  ),
                  decoration: const InputDecoration(
                    hintText: 'Where to? (e.g. Charminar, Home, Cafe)',
                    isDense: true,
                    contentPadding:
                        EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                  ),
                ),
              ),
              const SizedBox(width: 8),
              ElevatedButton(
                key: const Key('destination_go_button'),
                onPressed: busy ? null : _submit,
                style: ElevatedButton.styleFrom(
                  backgroundColor: BluyeTheme.primaryCyan,
                  foregroundColor: const Color(0xFF04101C),
                  padding:
                      const EdgeInsets.symmetric(horizontal: 14, vertical: 11),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(12),
                  ),
                ),
                child: busy
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(
                          strokeWidth: 2,
                          color: Color(0xFF04101C),
                        ),
                      )
                    : const Text(
                        'Go',
                        style: TextStyle(fontWeight: FontWeight.w800),
                      ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          _PersonalPlacesRow(service: widget.service),
        ],
      ),
    );
  }
}

class _PersonalPlacesRow extends StatelessWidget {
  const _PersonalPlacesRow({required this.service});

  final NavigationService service;

  static const Map<String, ({String label, IconData icon})> _slotMeta = {
    'home': (label: 'Home', icon: Icons.home_rounded),
    'office': (label: 'Office', icon: Icons.work_rounded),
    'gym': (label: 'Gym', icon: Icons.fitness_center_rounded),
    'favourite_cafe': (label: 'Cafe', icon: Icons.local_cafe_rounded),
  };

  @override
  Widget build(BuildContext context) {
    final places = service.personalPlaces;
    return SingleChildScrollView(
      scrollDirection: Axis.horizontal,
      child: Row(
        children: [
          for (final slot in PersonalPlacesStore.slots)
            Padding(
              padding: const EdgeInsets.only(right: 6),
              child: Builder(
                builder: (context) {
                  final saved = places[slot];
                  final meta = _slotMeta[slot]!;
                  return ActionChip(
                    avatar: Icon(
                      meta.icon,
                      size: 15,
                      color: saved != null
                          ? BluyeTheme.primaryCyan
                          : BluyeTheme.textMuted,
                    ),
                    label: Text(
                      saved != null ? meta.label : '+ ${meta.label}',
                      style: TextStyle(
                        color: saved != null
                            ? BluyeTheme.textPrimary
                            : BluyeTheme.textMuted,
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    backgroundColor: const Color(0xFF0A1728),
                    side: BorderSide(
                      color: saved != null
                          ? BluyeTheme.primaryCyan.withValues(alpha: 0.45)
                          : BluyeTheme.primaryCyan.withValues(alpha: 0.16),
                    ),
                    onPressed: () {
                      if (saved != null) {
                        service.navigateToPersonalSlot(slot);
                      } else {
                        _showSavePlaceDialog(context, slot, meta.label);
                      }
                    },
                  );
                },
              ),
            ),
        ],
      ),
    );
  }

  Future<void> _showSavePlaceDialog(
    BuildContext context,
    String slot,
    String label,
  ) async {
    final gps = service.gps;
    final nameCtrl = TextEditingController(text: label);
    final latCtrl = TextEditingController(
      text: gps.hasCoordinate ? gps.latitude!.toStringAsFixed(6) : '',
    );
    final lonCtrl = TextEditingController(
      text: gps.hasCoordinate ? gps.longitude!.toStringAsFixed(6) : '',
    );

    await showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: const Color(0xFF081423),
        title: Text('Save $label'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(
              controller: nameCtrl,
              decoration: const InputDecoration(labelText: 'Label'),
            ),
            const SizedBox(height: 10),
            TextField(
              controller: latCtrl,
              keyboardType:
                  const TextInputType.numberWithOptions(decimal: true, signed: true),
              decoration: const InputDecoration(labelText: 'Latitude'),
            ),
            const SizedBox(height: 10),
            TextField(
              controller: lonCtrl,
              keyboardType:
                  const TextInputType.numberWithOptions(decimal: true, signed: true),
              decoration: const InputDecoration(labelText: 'Longitude'),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(),
            child: const Text('Cancel'),
          ),
          ElevatedButton(
            onPressed: () async {
              final lat = double.tryParse(latCtrl.text.trim());
              final lon = double.tryParse(lonCtrl.text.trim());
              if (lat == null || lon == null) return;
              await service.savePersonalPlace(
                slot: slot,
                name: nameCtrl.text.trim(),
                latitude: lat,
                longitude: lon,
              );
              if (ctx.mounted) Navigator.of(ctx).pop();
            },
            child: const Text('Save'),
          ),
        ],
      ),
    );
  }
}

class ClarificationCard extends StatelessWidget {
  const ClarificationCard({
    super.key,
    required this.clarification,
    required this.onChoose,
    required this.onDismiss,
  });

  final ClarificationState clarification;
  final ValueChanged<int> onChoose;
  final VoidCallback onDismiss;

  @override
  Widget build(BuildContext context) {
    if (!clarification.pending || clarification.options.isEmpty) {
      return const SizedBox.shrink();
    }

    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BluyeTheme.hudPanelDecoration(radius: 16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        mainAxisSize: MainAxisSize.min,
        children: [
          Row(
            children: [
              const Expanded(
                child: Text(
                  'CHOOSE DESTINATION',
                  style: TextStyle(
                    color: BluyeTheme.primaryCyan,
                    fontSize: 11,
                    fontWeight: FontWeight.w800,
                    letterSpacing: 1.2,
                  ),
                ),
              ),
              TextButton(
                onPressed: onDismiss,
                style: TextButton.styleFrom(
                  padding: const EdgeInsets.symmetric(horizontal: 8),
                  minimumSize: const Size(0, 28),
                ),
                child: const Text('Dismiss'),
              ),
            ],
          ),
          for (final opt in clarification.options)
            Padding(
              padding: const EdgeInsets.only(top: 6),
              child: InkWell(
                key: Key('clarify_option_${opt.index}'),
                onTap: () => onChoose(opt.index),
                borderRadius: BorderRadius.circular(12),
                child: Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                  decoration: BoxDecoration(
                    color: const Color(0xFF0A1728),
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(
                      color: BluyeTheme.primaryCyan.withValues(alpha: 0.25),
                    ),
                  ),
                  child: Row(
                    children: [
                      CircleAvatar(
                        radius: 12,
                        backgroundColor:
                            BluyeTheme.primaryCyan.withValues(alpha: 0.2),
                        child: Text(
                          '${opt.index}',
                          style: const TextStyle(
                            color: BluyeTheme.primaryCyan,
                            fontSize: 11,
                            fontWeight: FontWeight.w800,
                          ),
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              opt.primaryTitle,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(
                                color: BluyeTheme.textPrimary,
                                fontWeight: FontWeight.w700,
                                fontSize: 13,
                              ),
                            ),
                            if (opt.secondarySubtitle.isNotEmpty)
                              Text(
                                opt.secondarySubtitle,
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: const TextStyle(
                                  color: BluyeTheme.textMuted,
                                  fontSize: 11,
                                ),
                              ),
                          ],
                        ),
                      ),
                      if (opt.distanceKm != null)
                        Text(
                          '${opt.distanceKm!.toStringAsFixed(1)} km',
                          style: const TextStyle(
                            color: BluyeTheme.textSecondary,
                            fontSize: 11,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                    ],
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}

class ActiveRouteHudCard extends StatelessWidget {
  const ActiveRouteHudCard({
    super.key,
    required this.snapshot,
    required this.onCancel,
  });

  final NavigationSnapshot snapshot;
  final VoidCallback onCancel;

  IconData _turnIconFor(String instruction) {
    final low = instruction.toLowerCase();
    if (low.contains('u-turn')) return Icons.u_turn_left_rounded;
    if (low.contains('roundabout')) return Icons.roundabout_right_rounded;
    if (low.contains('slight left')) return Icons.turn_slight_left_rounded;
    if (low.contains('sharp left') || low.contains('left')) {
      return Icons.turn_left_rounded;
    }
    if (low.contains('slight right')) return Icons.turn_slight_right_rounded;
    if (low.contains('sharp right') || low.contains('right')) {
      return Icons.turn_right_rounded;
    }
    if (low.contains('arrive')) return Icons.flag_rounded;
    return Icons.straight_rounded;
  }

  @override
  Widget build(BuildContext context) {
    if (snapshot.phase == RoutePhase.idle ||
        snapshot.phase == RoutePhase.searching ||
        snapshot.phase == RoutePhase.routing) {
      return const SizedBox.shrink();
    }

    if (snapshot.phase == RoutePhase.error) {
      return Container(
        key: const Key('route_error_banner'),
        padding: const EdgeInsets.all(12),
        decoration: BluyeTheme.hudPanelDecoration(
          borderColor: BluyeTheme.danger.withValues(alpha: 0.6),
          radius: 16,
        ),
        child: Row(
          children: [
            const Icon(Icons.error_outline_rounded, color: BluyeTheme.danger),
            const SizedBox(width: 10),
            Expanded(
              child: Text(
                snapshot.errorMessage ?? 'Navigation error.',
                style: const TextStyle(
                  color: BluyeTheme.textPrimary,
                  fontSize: 13,
                ),
              ),
            ),
            IconButton(
              onPressed: onCancel,
              icon: const Icon(Icons.close_rounded, color: BluyeTheme.textMuted),
            ),
          ],
        ),
      );
    }

    final borderColor = snapshot.arrived
        ? BluyeTheme.success
        : (snapshot.offRoute
            ? BluyeTheme.offRouteAmber
            : BluyeTheme.primaryCyan.withValues(alpha: 0.4));

    return Container(
      key: const Key('active_route_hud'),
      padding: const EdgeInsets.all(14),
      decoration: BluyeTheme.hudPanelDecoration(borderColor: borderColor),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        mainAxisSize: MainAxisSize.min,
        children: [
          Row(
            children: [
              Container(
                width: 44,
                height: 44,
                decoration: BoxDecoration(
                  color: (snapshot.offRoute
                          ? BluyeTheme.offRouteAmber
                          : BluyeTheme.routeCyan)
                      .withValues(alpha: 0.16),
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: borderColor),
                ),
                child: Icon(
                  snapshot.arrived
                      ? Icons.check_circle_rounded
                      : _turnIconFor(snapshot.nextStepText),
                  color: snapshot.arrived
                      ? BluyeTheme.success
                      : (snapshot.offRoute
                          ? BluyeTheme.offRouteAmber
                          : BluyeTheme.routeCyan),
                  size: 26,
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      snapshot.arrived
                          ? 'ARRIVED AT DESTINATION'
                          : (snapshot.offRoute
                              ? 'OFF ROUTE · REROUTING'
                              : snapshot.nextStepDistanceText),
                      style: TextStyle(
                        color: snapshot.arrived
                            ? BluyeTheme.success
                            : (snapshot.offRoute
                                ? BluyeTheme.offRouteAmber
                                : BluyeTheme.primaryCyan),
                        fontSize: 12,
                        fontWeight: FontWeight.w800,
                        letterSpacing: 1.0,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      snapshot.arrived
                          ? snapshot.destination
                          : (snapshot.nextStepText.isNotEmpty
                              ? snapshot.nextStepText
                              : 'Follow route to ${snapshot.destination}'),
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                        color: BluyeTheme.textPrimary,
                        fontSize: 14,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    if (snapshot.nextStepStreet.isNotEmpty && !snapshot.arrived)
                      Text(
                        snapshot.nextStepStreet,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(
                          color: BluyeTheme.textMuted,
                          fontSize: 12,
                        ),
                      ),
                  ],
                ),
              ),
              IconButton(
                key: const Key('cancel_route_button'),
                onPressed: onCancel,
                icon: const Icon(
                  Icons.close_rounded,
                  color: BluyeTheme.danger,
                ),
                tooltip: 'Cancel Navigation',
              ),
            ],
          ),
          const SizedBox(height: 10),
          ClipRRect(
            borderRadius: BorderRadius.circular(999),
            child: LinearProgressIndicator(
              value: snapshot.progress.clamp(0.0, 1.0),
              minHeight: 5,
              backgroundColor: const Color(0xFF0E2036),
              valueColor: AlwaysStoppedAnimation<Color>(
                snapshot.arrived
                    ? BluyeTheme.success
                    : (snapshot.offRoute
                        ? BluyeTheme.offRouteAmber
                        : BluyeTheme.routeCyan),
              ),
            ),
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(child: _StatCell(label: 'ETA', value: snapshot.etaClock)),
              Expanded(child: _StatCell(label: 'DURATION', value: snapshot.etaText)),
              Expanded(child: _StatCell(label: 'REMAINING', value: snapshot.remainingText)),
              Expanded(
                child: _StatCell(
                  label: 'SPEED',
                  value: '${snapshot.speedKmh.round()} km/h',
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _StatCell extends StatelessWidget {
  const _StatCell({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: const TextStyle(
            color: BluyeTheme.textMuted,
            fontSize: 10,
            fontWeight: FontWeight.w700,
            letterSpacing: 0.9,
          ),
        ),
        Text(
          value,
          style: const TextStyle(
            color: BluyeTheme.textPrimary,
            fontSize: 13,
            fontWeight: FontWeight.w800,
          ),
        ),
      ],
    );
  }
}
