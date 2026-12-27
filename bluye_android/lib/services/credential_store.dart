import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

/// Client wrapper for Android Keystore-backed [CredentialStore] (`bluye/credentials`).
///
/// Production builds NEVER bundle API keys into source or assets. The owner
/// provisions OPENROUTESERVICE_API_KEY and GEMINI_API_KEY_1..7 inside Bluye
/// Settings post-install, or supplies `--dart-define=...` strictly for local
/// developer testing.
class CredentialStore {
  CredentialStore({
    MethodChannel? channel,
    String? debugDefineOrsKey,
    List<String>? debugDefineGeminiKeys,
    this.skipNativeChannel = false,
  })  : _channel = channel ?? const MethodChannel(_channelName),
        _debugDefineOrsKey =
            debugDefineOrsKey ?? const String.fromEnvironment('ORS_API_KEY'),
        _debugDefineGeminiKeys = debugDefineGeminiKeys ??
            const [
              String.fromEnvironment('GEMINI_API_KEY_1'),
              String.fromEnvironment('GEMINI_API_KEY_2'),
              String.fromEnvironment('GEMINI_API_KEY_3'),
              String.fromEnvironment('GEMINI_API_KEY_4'),
              String.fromEnvironment('GEMINI_API_KEY_5'),
              String.fromEnvironment('GEMINI_API_KEY_6'),
              String.fromEnvironment('GEMINI_API_KEY_7'),
            ];

  static const String _channelName = 'bluye/credentials';
  static const String orsApiKeyName = 'openrouteservice_api_key';
  static const String fastApiUrlKeyName = 'fastapi_bridge_url';
  static const int geminiSlotCount = 7;

  static String geminiSlotKey(int slotIndex) => 'gemini_api_key_$slotIndex';

  final MethodChannel _channel;
  final String _debugDefineOrsKey;
  final List<String> _debugDefineGeminiKeys;
  final bool skipNativeChannel;

  Future<void> setSecret(String key, String value) async {
    if (skipNativeChannel) return;
    await _channel.invokeMethod<void>('setSecret', {
      'key': key,
      'value': value.trim(),
    });
  }

  Future<String?> getSecret(String key) async {
    if (skipNativeChannel) return null;
    try {
      final stored = await _channel.invokeMethod<String>('getSecret', {
        'key': key,
      });
      if (stored != null && stored.trim().isNotEmpty) {
        return stored.trim();
      }
    } on MissingPluginException {
      // Pure unit/widget test environment.
    } on FlutterError {
      // Pure Dart test without WidgetsFlutterBinding.
    }
    return null;
  }

  Future<bool> hasSecret(String key) async {
    if (skipNativeChannel) return false;
    try {
      final res = await _channel.invokeMethod<bool>('hasSecret', {'key': key});
      return res == true;
    } on MissingPluginException {
      return false;
    } on FlutterError {
      return false;
    }
  }

  Future<void> deleteSecret(String key) async {
    if (skipNativeChannel) return;
    try {
      await _channel.invokeMethod<void>('deleteSecret', {'key': key});
    } on MissingPluginException {
      // Ignore in tests.
    } on FlutterError {
      // Ignore in tests.
    }
  }

  Future<void> setOrsApiKey(String value) => setSecret(orsApiKeyName, value);

  Future<String?> getOrsApiKey() async {
    final stored = await getSecret(orsApiKeyName);
    if (stored != null) return stored;
    final defineVal = _debugDefineOrsKey.trim();
    return defineVal.isNotEmpty ? defineVal : null;
  }

  Future<bool> hasOrsApiKey() async {
    if (await hasSecret(orsApiKeyName)) return true;
    return _debugDefineOrsKey.trim().isNotEmpty;
  }

  Future<void> clearOrsApiKey() => deleteSecret(orsApiKeyName);

  Future<void> setGeminiKey(int slot1Based, String value) =>
      setSecret(geminiSlotKey(slot1Based), value);

  Future<List<({int slot, String key})>> getGeminiKeys() async {
    final out = <({int slot, String key})>[];
    for (var slot = 1; slot <= geminiSlotCount; slot++) {
      final stored = await getSecret(geminiSlotKey(slot));
      if (stored != null && stored.isNotEmpty) {
        out.add((slot: slot, key: stored));
        continue;
      }
      if (slot - 1 < _debugDefineGeminiKeys.length) {
        final def = _debugDefineGeminiKeys[slot - 1].trim();
        if (def.isNotEmpty) {
          out.add((slot: slot, key: def));
        }
      }
    }
    return out;
  }

  Future<List<int>> getConfiguredGeminiSlots() async {
    final keys = await getGeminiKeys();
    return keys.map((k) => k.slot).toList();
  }

  Future<void> clearAllGeminiKeys() async {
    for (var slot = 1; slot <= geminiSlotCount; slot++) {
      await deleteSecret(geminiSlotKey(slot));
    }
  }

  Future<void> setFastApiBridgeUrl(String url) =>
      setSecret(fastApiUrlKeyName, url);

  Future<String?> getFastApiBridgeUrl() => getSecret(fastApiUrlKeyName);
}
