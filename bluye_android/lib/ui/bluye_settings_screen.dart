import 'package:material_ui/material_ui.dart';

import '../services/credential_store.dart';
import '../services/gemini_client.dart';
import '../services/navigation_service.dart';
import '../services/ors_client.dart';
import '../services/realtime_search_service.dart';
import 'bluye_theme.dart';

/// Polished Bluye Settings & Android Keystore Credential Provisioning screen.
class BluyeSettingsScreen extends StatefulWidget {
  const BluyeSettingsScreen({
    super.key,
    required this.credentialStore,
    required this.geminiClient,
    required this.navigationService,
  });

  final CredentialStore credentialStore;
  final GeminiClient geminiClient;
  final NavigationService navigationService;

  @override
  State<BluyeSettingsScreen> createState() => _BluyeSettingsScreenState();
}

class _BluyeSettingsScreenState extends State<BluyeSettingsScreen> {
  final List<TextEditingController> _geminiCtrls = List.generate(
    CredentialStore.geminiSlotCount,
    (_) => TextEditingController(),
  );
  final Map<int, bool> _configuredSlots = {};
  final Map<int, String> _verifyStatus = {};

  final TextEditingController _orsCtrl = TextEditingController();
  final TextEditingController _serpCtrl = TextEditingController();
  final TextEditingController _bridgeCtrl = TextEditingController();

  bool _hasOrs = false;
  bool _hasSerp = false;
  String _orsTestResult = '';
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _loadStatus();
  }

  Future<void> _loadStatus() async {
    final slots = await widget.credentialStore.getConfiguredGeminiSlots();
    final hasOrs = await widget.credentialStore.hasOrsApiKey();
    final hasSerp = await widget.credentialStore.hasSecret(
      RealtimeSearchService.serpApiKeyName,
    );
    final bridge = await widget.credentialStore.getFastApiBridgeUrl();

    if (!mounted) return;
    setState(() {
      for (var s = 1; s <= CredentialStore.geminiSlotCount; s++) {
        _configuredSlots[s] = slots.contains(s);
        final last = widget.geminiClient.lastSlotStates[s];
        if (last != null) _verifyStatus[s] = last;
      }
      _hasOrs = hasOrs;
      _hasSerp = hasSerp;
      _bridgeCtrl.text = bridge ?? '';
      _loading = false;
    });
  }

  @override
  void dispose() {
    for (final c in _geminiCtrls) {
      c.dispose();
    }
    _orsCtrl.dispose();
    _serpCtrl.dispose();
    _bridgeCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: BluyeTheme.baseBg,
      appBar: AppBar(
        backgroundColor: const Color(0xFF071322),
        title: const Text(
          'BLUYE SETTINGS · ANDROID KEYSTORE',
          style: TextStyle(
            color: BluyeTheme.primaryCyan,
            fontWeight: FontWeight.w700,
            letterSpacing: 1.4,
            fontSize: 16,
          ),
        ),
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.all(20),
              children: [
                _SectionCard(
                  title: 'GEMINI CONFIGURATION (7-KEY STICKY FAILOVER)',
                  subtitle:
                      'Model order: ${widget.geminiClient.activeModelOrder.join(' -> ')}',
                  child: Column(
                    children: [
                      for (var slot = 1;
                          slot <= CredentialStore.geminiSlotCount;
                          slot++)
                        Padding(
                          padding: const EdgeInsets.only(bottom: 10),
                          child: Row(
                            children: [
                              SizedBox(
                                width: 70,
                                child: Text(
                                  'Slot $slot',
                                  style: TextStyle(
                                    color: _configuredSlots[slot] == true
                                        ? BluyeTheme.success
                                        : BluyeTheme.textMuted,
                                    fontWeight: FontWeight.w700,
                                  ),
                                ),
                              ),
                              Expanded(
                                child: TextField(
                                  key: Key('gemini_slot_$slot'),
                                  controller: _geminiCtrls[slot - 1],
                                  obscureText: true,
                                  decoration: InputDecoration(
                                    isDense: true,
                                    hintText: _configuredSlots[slot] == true
                                        ? 'Stored encrypted in Keystore (enter new to replace)'
                                        : 'Paste GEMINI_API_KEY_$slot',
                                  ),
                                ),
                              ),
                              const SizedBox(width: 8),
                              ElevatedButton(
                                onPressed: () async {
                                  final val = _geminiCtrls[slot - 1].text.trim();
                                  if (val.isEmpty) return;
                                  await widget.credentialStore.setGeminiKey(
                                    slot,
                                    val,
                                  );
                                  _geminiCtrls[slot - 1].clear();
                                  final status =
                                      await widget.geminiClient.verifyKeyValue(val);
                                  if (!mounted) return;
                                  setState(() {
                                    _configuredSlots[slot] = true;
                                    _verifyStatus[slot] = status;
                                  });
                                },
                                child: const Text('Save'),
                              ),
                              const SizedBox(width: 6),
                              if (_configuredSlots[slot] == true)
                                OutlinedButton(
                                  onPressed: () async {
                                    final existing =
                                        await widget.credentialStore.getSecret(
                                      CredentialStore.geminiSlotKey(slot),
                                    );
                                    if (existing == null) return;
                                    final status = await widget.geminiClient
                                        .verifyKeyValue(existing);
                                    if (!mounted) return;
                                    setState(() => _verifyStatus[slot] = status);
                                  },
                                  child: const Text('Verify'),
                                ),
                              if (_configuredSlots[slot] == true) ...[
                                const SizedBox(width: 4),
                                IconButton(
                                  icon: const Icon(
                                    Icons.delete_outline_rounded,
                                    color: BluyeTheme.danger,
                                  ),
                                  onPressed: () async {
                                    await widget.credentialStore.deleteSecret(
                                      CredentialStore.geminiSlotKey(slot),
                                    );
                                    if (!mounted) return;
                                    setState(() {
                                      _configuredSlots[slot] = false;
                                      _verifyStatus.remove(slot);
                                    });
                                  },
                                ),
                              ],
                              if (_verifyStatus[slot] != null) ...[
                                const SizedBox(width: 8),
                                Text(
                                  _verifyStatus[slot]!,
                                  style: TextStyle(
                                    color: _verifyStatus[slot] == 'VALID' ||
                                            _verifyStatus[slot] == 'OK'
                                        ? BluyeTheme.success
                                        : BluyeTheme.offRouteAmber,
                                    fontWeight: FontWeight.w700,
                                    fontSize: 12,
                                  ),
                                ),
                              ],
                            ],
                          ),
                        ),
                    ],
                  ),
                ),
                const SizedBox(height: 16),
                _SectionCard(
                  title: 'OPENROUTESERVICE (NAVIGATION)',
                  subtitle: _hasOrs
                      ? 'Status: Stored encrypted in Android Keystore'
                      : 'Status: Not configured',
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Row(
                        children: [
                          Expanded(
                            child: TextField(
                              key: const Key('ors_api_key_input'),
                              controller: _orsCtrl,
                              obscureText: true,
                              decoration: InputDecoration(
                                isDense: true,
                                hintText: _hasOrs
                                    ? 'Stored in Keystore (enter new to replace)'
                                    : 'Paste OPENROUTESERVICE_API_KEY',
                              ),
                            ),
                          ),
                          const SizedBox(width: 8),
                          ElevatedButton(
                            key: const Key('save_ors_key_button'),
                            onPressed: () async {
                              final val = _orsCtrl.text.trim();
                              if (val.isEmpty) return;
                              await widget.navigationService.saveOrsApiKey(val);
                              _orsCtrl.clear();
                              if (!mounted) return;
                              setState(() {
                                _hasOrs = true;
                                _orsTestResult = 'Saved to Keystore.';
                              });
                            },
                            child: const Text('Save'),
                          ),
                          const SizedBox(width: 8),
                          OutlinedButton(
                            onPressed: () async {
                              final key =
                                  await widget.credentialStore.getOrsApiKey();
                              final res = await OrsClient().snapToRoad(
                                rawLat: 17.385,
                                rawLon: 78.4867,
                                apiKey: key,
                                enabled: true,
                              );
                              if (!mounted) return;
                              setState(() {
                                _orsTestResult = (key == null || key.isEmpty)
                                    ? 'Missing ORS key'
                                    : (res.snapped
                                        ? 'ORS connection OK'
                                        : 'ORS reachable / snap checked');
                              });
                            },
                            child: const Text('Test'),
                          ),
                        ],
                      ),
                      if (_orsTestResult.isNotEmpty) ...[
                        const SizedBox(height: 6),
                        Text(
                          _orsTestResult,
                          style: const TextStyle(
                            color: BluyeTheme.primaryCyan,
                            fontSize: 12,
                          ),
                        ),
                      ],
                    ],
                  ),
                ),
                const SizedBox(height: 16),
                _SectionCard(
                  title: 'MAP PROVIDER & ROUTING OPTIONS',
                  subtitle:
                      'Tiles: OpenStreetMap (dark-filtered in-app) · No external key required',
                  child: SwitchListTile(
                    contentPadding: EdgeInsets.zero,
                    title: const Text(
                      'ORS Snap-to-Road Matching',
                      style: TextStyle(color: BluyeTheme.textPrimary),
                    ),
                    subtitle: const Text(
                      'MAP_MATCH_ENABLED (default off, max 50m snap)',
                      style: TextStyle(color: BluyeTheme.textMuted),
                    ),
                    value: widget.navigationService.mapMatchEnabled,
                    onChanged: (v) {
                      widget.navigationService.setMapMatchEnabled(v);
                      setState(() {});
                    },
                  ),
                ),
                const SizedBox(height: 16),
                _SectionCard(
                  title: 'OTHER PROVIDERS (REALTIME SEARCH & DEV BRIDGE)',
                  subtitle: _hasSerp
                      ? 'SerpAPI: Configured in Keystore (Open-Meteo weather requires no key)'
                      : 'SerpAPI: Not configured (using DuckDuckGo/Open-Meteo fallback)',
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Row(
                        children: [
                          Expanded(
                            child: TextField(
                              controller: _serpCtrl,
                              obscureText: true,
                              decoration: InputDecoration(
                                isDense: true,
                                hintText: _hasSerp
                                    ? 'Stored in Keystore (enter new to replace)'
                                    : 'Paste SERPAPI_KEY (optional)',
                              ),
                            ),
                          ),
                          const SizedBox(width: 8),
                          ElevatedButton(
                            onPressed: () async {
                              final val = _serpCtrl.text.trim();
                              if (val.isEmpty) return;
                              await widget.credentialStore.setSecret(
                                RealtimeSearchService.serpApiKeyName,
                                val,
                              );
                              _serpCtrl.clear();
                              if (!mounted) return;
                              setState(() => _hasSerp = true);
                            },
                            child: const Text('Save SerpAPI'),
                          ),
                        ],
                      ),
                      const SizedBox(height: 10),
                      Row(
                        children: [
                          Expanded(
                            child: TextField(
                              controller: _bridgeCtrl,
                              decoration: const InputDecoration(
                                isDense: true,
                                labelText: 'Optional FastAPI Dev Bridge URL',
                                hintText: 'e.g. http://192.168.42.100:8085',
                              ),
                            ),
                          ),
                          const SizedBox(width: 8),
                          OutlinedButton(
                            onPressed: () async {
                              await widget.credentialStore.setFastApiBridgeUrl(
                                _bridgeCtrl.text.trim(),
                              );
                              if (context.mounted) {
                                ScaffoldMessenger.of(context).showSnackBar(
                                  const SnackBar(
                                    content: Text('FastAPI bridge URL saved'),
                                  ),
                                );
                              }
                            },
                            child: const Text('Save URL'),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
              ],
            ),
    );
  }
}

class _SectionCard extends StatelessWidget {
  const _SectionCard({
    required this.title,
    required this.subtitle,
    required this.child,
  });

  final String title;
  final String subtitle;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BluyeTheme.hudPanelDecoration(radius: 16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            title,
            style: const TextStyle(
              color: BluyeTheme.primaryCyan,
              fontWeight: FontWeight.w800,
              letterSpacing: 1.2,
              fontSize: 13,
            ),
          ),
          const SizedBox(height: 4),
          Text(
            subtitle,
            style: const TextStyle(
              color: BluyeTheme.textMuted,
              fontSize: 12,
            ),
          ),
          const SizedBox(height: 12),
          child,
        ],
      ),
    );
  }
}
