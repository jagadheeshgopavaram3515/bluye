enum NavIntentKind {
  startDestination,
  startBare,
  stop,
  whereToTurn,
  repeatInstruction,
  howFar,
  beastOn,
  beastOff,
  none,
}

class ParsedNavIntent {
  const ParsedNavIntent({
    required this.kind,
    this.destination = '',
  });

  final NavIntentKind kind;
  final String destination;
}

/// Deterministic navigation + beast-mode intent parser ported faithfully from
/// `backend/api/bridge.py` (`detect_navigation_intent`, `detect_beast_command`)
/// plus active-route Q&A (`where should I turn`, `repeat last instruction`,
/// `how far is my destination`).
class NavigationIntentParser {
  NavigationIntentParser._();

  static const List<String> _beastOnCmds = [
    'beast mode on',
    'activate beast mode',
    'beast mode activate',
    'beast mode activation',
    'enter beast mode',
    'go beast',
    'beast on',
    'turn on beast',
    'beast mode',
    'unleash',
  ];

  static const List<String> _beastOffCmds = [
    'beast mode off',
    'deactivate beast mode',
    'beast mode deactivate',
    'beast mode deactivation',
    'back to normal',
    'exit beast mode',
    'stop beast mode',
    'turn off beast',
    'beast off',
    'normal mode',
    'deactivate beast',
  ];

  static final RegExp _navStop = RegExp(
    r'\b(?:stop navigation|stop showing (?:the )?map|close maps?|hide maps?)\b|'
    r'(?:నావిగేషన్ ఆపు|మ్యాప్ మూసివేయి|రూట్ ఆపు)|'
    r'(?:नेविगेशन बंद करो|मैप बंद करो|रूट बंद करो)',
    caseSensitive: false,
  );

  static final RegExp _navStopExtra = RegExp(
    r'\b(?:stop|exit|close|cancel|hide|end)\s+(?:the\s+)?(?:navigation|nav|maps?|route|directions?)\b|'
    r'\b(?:stop showing|close|hide)\s+(?:the\s+)?maps?\b|'
    r'\b(?:navigation|nav|maps?|route|directions?)\s+(?:off|stop|exit|close|cancel|hide|end)\b',
    caseSensitive: false,
  );

  static final List<RegExp> _navStartPatterns = [
    RegExp(r'\b(?:navigate|route|directions?)\s+(?:to\s+)?(?<destination>.+)$', caseSensitive: false),
    RegExp(r'\btake\s+me\s+to\s+(?<destination>.+)$', caseSensitive: false),
    RegExp(r'\bgo\s+to\s+(?<destination>.+)$', caseSensitive: false),
    RegExp(r'\bmap\s+my\s+way\s+to\s+(?<destination>.+)$', caseSensitive: false),
    RegExp(r'\bshow\s+(?:me\s+)?(?:the\s+)?route\s+to\s+(?<destination>.+)$', caseSensitive: false),
    RegExp(r'(?:దారి చూపించు|నన్ను తీసుకెళ్ళు|నన్ను తీసుకెళ్లు|రూట్ చూపించు)\s*(?<destination>.*)$', caseSensitive: false),
    RegExp(r'(?:मुझे ले चलो|रास्ता दिखाओ|नेविगेट करो)\s*(?<destination>.*)$', caseSensitive: false),
  ];

  static final RegExp _navBareStart = RegExp(
    r'^(?:hey\s+bluye[,\s]+)?(?:start\s+navigation|begin\s+navigation|open\s+(?:the\s+)?maps?|మ్యాప్ ఓపెన్ చేయి|मैप खोलो)[.!?]*$',
    caseSensitive: false,
  );

  static final RegExp _whereTurn = RegExp(
    r'\b(?:where\s+should\s+i\s+turn|next\s+turn|which\s+way\s+(?:do\s+i\s+)?turn|what(?:\x27s|\s+is)\s+my\s+next\s+(?:turn|step|maneuver))\b',
    caseSensitive: false,
  );

  static final RegExp _repeatInstruction = RegExp(
    r'\b(?:repeat\s+(?:the\s+)?(?:last\s+)?(?:navigation\s+)?(?:instruction|direction|turn|step)|say\s+that\s+turn\s+again)\b',
    caseSensitive: false,
  );

  static final RegExp _howFar = RegExp(
    r'\b(?:how\s+far\s+(?:is\s+(?:my\s+)?destination|are\s+we|left|to\s+go)|how\s+long\s+(?:till|until|left|to\s+reach)|what(?:\x27s|\s+is)\s+(?:the\s+)?(?:eta|remaining\s+distance))\b',
    caseSensitive: false,
  );

  static String _cleanDestination(String value) {
    var dest = value.trim().replaceAll(RegExp(r'^[\s,.!?]+|[\s\t\r\n.,!?।]+$'), '');
    dest = dest.replaceFirst(
      RegExp(r'\s+from\s+(?:my\s+)?(?:home|current location)\s*$', caseSensitive: false),
      '',
    );
    return dest.trim();
  }

  static ParsedNavIntent parse(String message) {
    final text = message.trim();
    if (text.isEmpty) {
      return const ParsedNavIntent(kind: NavIntentKind.none);
    }

    final low = text.toLowerCase();
    for (final cmd in _beastOffCmds) {
      if (low.contains(cmd)) {
        return const ParsedNavIntent(kind: NavIntentKind.beastOff);
      }
    }
    for (final cmd in _beastOnCmds) {
      if (low.contains(cmd)) {
        return const ParsedNavIntent(kind: NavIntentKind.beastOn);
      }
    }

    if (_navStop.hasMatch(text) || _navStopExtra.hasMatch(text)) {
      return const ParsedNavIntent(kind: NavIntentKind.stop);
    }
    if (_whereTurn.hasMatch(text)) {
      return const ParsedNavIntent(kind: NavIntentKind.whereToTurn);
    }
    if (_repeatInstruction.hasMatch(text)) {
      return const ParsedNavIntent(kind: NavIntentKind.repeatInstruction);
    }
    if (_howFar.hasMatch(text)) {
      return const ParsedNavIntent(kind: NavIntentKind.howFar);
    }
    if (_navBareStart.hasMatch(text)) {
      return const ParsedNavIntent(kind: NavIntentKind.startBare);
    }

    for (final pattern in _navStartPatterns) {
      final m = pattern.firstMatch(text);
      if (m != null) {
        final rawDest = m.namedGroup('destination') ?? '';
        final cleanDest = _cleanDestination(rawDest);
        if (cleanDest.isNotEmpty) {
          return ParsedNavIntent(
            kind: NavIntentKind.startDestination,
            destination: cleanDest,
          );
        }
        return const ParsedNavIntent(kind: NavIntentKind.startBare);
      }
    }

    // Direct personal place keywords ("home", "office", "gym", "my cafe")
    if (low == 'home' ||
        low == 'office' ||
        low == 'work' ||
        low == 'gym' ||
        low == 'my cafe' ||
        low == 'favourite cafe') {
      return ParsedNavIntent(
        kind: NavIntentKind.startDestination,
        destination: text,
      );
    }

    return const ParsedNavIntent(kind: NavIntentKind.none);
  }
}
