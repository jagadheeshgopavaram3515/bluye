import 'dart:convert';
import 'dart:typed_data';

/// Exact Dart port of `edge_tts.drm.generate_sec_ms_gec_v2` (edge-tts 7.4.2)
/// so standalone Android connects directly to Microsoft Edge ReadAloud
/// (`Sec-MS-GEC-Version: 2-143.0.3650.75`) without requiring a FastAPI server.
class EdgeTtsDrm {
  EdgeTtsDrm._();

  static const String trustedClientToken = '6A5AA1D4EAFF4E9FB37E23D68491D6F4';
  static const String secMsGecVersion = '2-143.0.3650.75';
  static const int _winEpoch = 11644473600;
  static const int _u32Mask = 0xFFFFFFFF;
  static int clockSkewSeconds = 0;

  static const List<int> _sha256Initial = [
    0x6A09E667, 0xBB67AE85, 0x3C6EF372, 0xA54FF53A,
    0x510E527F, 0x9B05688C, 0x1F83D9AB, 0x5BE0CD19,
  ];
  static const List<int> _sha256State = [
    0xFD9FBEA2, 0x91243CE7, 0xBE499094, 0xCD2E1E0A,
    0x6C006F49, 0x04BD35AB, 0xFEB0A7E4, 0x03EFFBD2,
  ];
  static const List<int> _sha256Schedule = [
    0xEB24BF9E, 0x1558691F, 0xA0C09EE2, 0x0CFA32BA,
    0xA622EE8C, 0xD1DD9491, 0xC0DD25A0, 0xF9E70AB6,
    0xF0C31573, 0x7058CE4E, 0x7188E606, 0x00E5AB33,
    0xD258B060, 0x72766564,
  ];
  static const List<int> _sha256RoundConstants = [
    0x428A2F98, 0x71374491, 0xB5C0FBCF, 0xE9B5DBA5,
    0x3956C25B, 0x59F111F1, 0x923F82A4, 0xAB1C5ED5,
    0xD807AA98, 0x12835B01, 0x243185BE, 0x550C7DC3,
    0x72BE5D74, 0x80DEB1FE, 0x9BDC06A7, 0xC19BF174,
    0xE49B69C1, 0xEFBE4786, 0x0FC19DC6, 0x240CA1CC,
    0x2DE92C6F, 0x4A7484AA, 0x5CB0A9DC, 0x76F988DA,
    0x983E5152, 0xA831C66D, 0xB00327C8, 0xBF597FC7,
    0xC6E00BF3, 0xD5A79147, 0x06CA6351, 0x14292967,
    0x27B70A85, 0x2E1B2138, 0x4D2C6DFC, 0x53380D13,
    0x650A7354, 0x766A0ABB, 0x81C2C92E, 0x92722C85,
    0xA2BFE8A1, 0xA81A664B, 0xC24B8B70, 0xC76C51A3,
    0xD192E819, 0xD6990624, 0xF40E3585, 0x106AA070,
    0x19A4C116, 0x1E376C08, 0x2748774C, 0x34B0BCB5,
    0x391C0CB3, 0x4ED8AA4A, 0x5B9CCA4F, 0x682E6FF3,
    0x748F82EE, 0x78A5636F, 0x84C87814, 0x8CC70208,
    0x90BEFFFA, 0xA4506CEB, 0xBEF9A3F7, 0xC67178F2,
  ];
  static const int _sha256Adjustment = 0xC9DC06A7;
  static const int _sha256Sigma0Adjustment = 0x059C0B80;
  static const int _sha256Sigma1Adjustment = 0x000B92C0;

  static const List<(int, int)> _cs64Coefficients = [
    (0xE82E91B1, 0xB32700D0),
    (0x44DE24C6, 0x88DFF51D),
    (0x3BEB65BC, 0x29514038),
    (0xC89C5933, 0xB328CBDF),
    (0x8D1EC211, 0xD405B4D5),
    (0x314EF5D5, 0x26E55F3C),
    (0xE92491B1, 0x607801C6),
    (0xF0A5B9D5, 0x82B2C1FB),
    (0x06064CF3, 0xFA51A3DA),
    (0xDA79FA60, 0x207CC464),
    (0xBED20560, 0x3C3C74F3),
    (0x89F9C9F8, 0xD2D14B61),
    (0x35FA38C6, 0xBB04A2C1),
    (0xCB49E3C6, 0xC5626167),
  ];
  static const int _cs64Factor = 0x82893933;
  static const int _cs64Adjustment0 = 0xF2F90B1A;
  static const int _cs64Adjustment1 = 0x0B1A0000;

  static String generateSecMsGecV2({int? unixTimestampSeconds}) {
    final unix = unixTimestampSeconds ??
        ((DateTime.now().toUtc().millisecondsSinceEpoch ~/ 1000) +
            clockSkewSeconds);
    var ticks = unix + _winEpoch;
    ticks -= ticks % 300;
    final fileTime100ns = ticks * 10000000;
    final data = ascii.encode('$fileTime100ns$trustedClientToken');
    final digest = _sha256Digest(data);
    final (w0, w1) = _cs64Digest(data, digest);
    final csBytes = Uint8List(8);
    final bd = ByteData.sublistView(csBytes);
    bd.setUint32(0, w0, Endian.little);
    bd.setUint32(4, w1, Endian.little);
    final csHex = _toUpperHex(csBytes);
    final shaHex = _toUpperHex(digest);
    return '$csHex-$shaHex';
  }

  static String _toUpperHex(Uint8List bytes) {
    final sb = StringBuffer();
    for (final b in bytes) {
      sb.write(b.toRadixString(16).padLeft(2, '0').toUpperCase());
    }
    return sb.toString();
  }

  static int _rotr32(int x, int n) {
    final v = x & _u32Mask;
    return ((v >>> n) | (v << (32 - n))) & _u32Mask;
  }

  static int _rol16(int x) {
    final v = x & _u32Mask;
    return ((v << 16) | (v >>> 16)) & _u32Mask;
  }

  static int _sigma0(int v) =>
      (_rotr32(v, 7) ^ _rotr32(v, 18) ^ ((v & _u32Mask) >>> 3)) & _u32Mask;

  static int _sigma1(int v) =>
      (_rotr32(v, 17) ^ _rotr32(v, 19) ^ ((v & _u32Mask) >>> 10)) & _u32Mask;

  static int _bigSigma0(int v) =>
      (_rotr32(v, 2) ^ _rotr32(v, 13) ^ _rotr32(v, 22)) & _u32Mask;

  static int _bigSigma1(int v) =>
      (_rotr32(v, 6) ^ _rotr32(v, 11) ^ _rotr32(v, 25)) & _u32Mask;

  static int _mul32(int a, int b) {
    // Exact 32-bit unsigned multiplication without JS/Dart 53-bit float overflow.
    final aLo = a & 0xFFFF;
    final aHi = (a >>> 16) & 0xFFFF;
    final bLo = b & 0xFFFF;
    final bHi = (b >>> 16) & 0xFFFF;
    final lo = aLo * bLo;
    final mid = (aHi * bLo + aLo * bHi) & 0xFFFF;
    return (lo + (mid << 16)) & _u32Mask;
  }

  static void _expandSha256Schedule(List<int> words, [int firstWord = 16]) {
    for (var i = firstWord; i < 64; i++) {
      final s1 = _sigma1(words[i - 2]);
      final s0 = _sigma0(words[i - 15]);
      words.add((s1 + words[i - 7] + s0 + words[i - 16]) & _u32Mask);
    }
  }

  static List<int> _sha256Rounds(
    List<int> state,
    List<int> words, [
    int firstRound = 0,
  ]) {
    var a = state[0],
        b = state[1],
        c = state[2],
        d = state[3],
        e = state[4],
        f = state[5],
        g = state[6],
        h = state[7];
    for (var i = firstRound; i < 64; i++) {
      final k = (firstRound == 14 && i == 14)
          ? _sha256Adjustment
          : _sha256RoundConstants[i];
      final t1 = (h +
              _bigSigma1(e) +
              (g ^ (e & (f ^ g))) +
              k +
              words[i]) &
          _u32Mask;
      final t2 = (_bigSigma0(a) + ((a & b) | (c & (a | b)))) & _u32Mask;
      h = g;
      g = f;
      f = e;
      e = (d + t1) & _u32Mask;
      d = c;
      c = b;
      b = a;
      a = (t1 + t2) & _u32Mask;
    }
    return [a, b, c, d, e, f, g, h];
  }

  static List<int> _sha256Init(Uint8List head7) {
    final words = List<int>.filled(14, 0, growable: true);
    words.add((head7[0] << 16) | (head7[1] << 8) | head7[2]);
    words.add(
      (head7[3] << 24) | (head7[4] << 16) | (head7[5] << 8) | head7[6],
    );
    for (var i = 16; i < 30; i++) {
      var val = _sha256Schedule[i - 16];
      if (i - 2 >= 14) {
        val += i == 16
            ? (_sigma1(words[i - 2]) ^ _sha256Sigma1Adjustment)
            : _sigma1(words[i - 2]);
      }
      if (i - 7 >= 14) val += words[i - 7];
      if (i - 15 >= 14) {
        val += i == 29
            ? (_sigma0(words[i - 15]) ^ _sha256Sigma0Adjustment)
            : _sigma0(words[i - 15]);
      }
      words.add(val & _u32Mask);
    }
    words.add(
      (_sigma1(words[28]) +
              words[23] +
              _sigma0(words[15]) +
              words[14] +
              _sha256Adjustment -
              _sha256RoundConstants[14]) &
          _u32Mask,
    );
    _expandSha256Schedule(words, 31);
    final working = _sha256Rounds(_sha256State, words, 14);
    return [
      for (var i = 0; i < 8; i++) (_sha256Initial[i] + working[i]) & _u32Mask,
    ];
  }

  static Uint8List _sha256Digest(Uint8List data) {
    final length = 57 + data.length;
    final tailLen = data.length - 7;
    final padZeros = (55 - length) % 64;
    final paddedLen = tailLen + 1 + padZeros + 8;
    final padded = Uint8List(paddedLen);
    padded.setRange(0, tailLen, data, 7);
    padded[tailLen] = 0x80;
    final bitLen = length * 8;
    final bd = ByteData.sublistView(padded);
    bd.setUint32(paddedLen - 8, (bitLen ~/ 0x100000000) & _u32Mask, Endian.big);
    bd.setUint32(paddedLen - 4, bitLen & _u32Mask, Endian.big);

    var state = _sha256Init(Uint8List.sublistView(data, 0, 7));
    for (var off = 0; off < paddedLen; off += 64) {
      final words = <int>[];
      for (var i = 0; i < 16; i++) {
        words.add(bd.getUint32(off + i * 4, Endian.big));
      }
      _expandSha256Schedule(words);
      final working = _sha256Rounds(state, words);
      state = [
        for (var i = 0; i < 8; i++) (state[i] + working[i]) & _u32Mask,
      ];
    }
    final out = Uint8List(32);
    final outBd = ByteData.sublistView(out);
    for (var i = 0; i < 8; i++) {
      outBd.setUint32(i * 4, state[i], Endian.big);
    }
    return out;
  }

  static (int, int) _cs64Digest(Uint8List data, Uint8List digest) {
    final dBd = ByteData.sublistView(digest);
    final keyA = (dBd.getUint32(0, Endian.little) | 1) & _u32Mask;
    final keyB = (dBd.getUint32(4, Endian.little) | 1) & _u32Mask;
    final factor0 = _mul32(keyA, _cs64Factor);
    final factor1 = _mul32(keyB, _cs64Factor);

    final terms = <int>[];
    final offsets = <int>[];
    for (var i = 0; i < _cs64Coefficients.length; i++) {
      final (coeff, off) = _cs64Coefficients[i];
      terms.add(_mul32(coeff, i % 2 == 0 ? factor0 : factor1));
      offsets.add(off);
    }

    final prefixed = Uint8List(1 + data.length);
    prefixed[0] = 0;
    prefixed.setRange(1, prefixed.length, data);
    final padLen = (prefixed.length + 3) & ~3;
    final padded = Uint8List(padLen);
    padded.setAll(0, prefixed);
    final pBd = ByteData.sublistView(padded);
    final words = <int>[
      for (var i = 0; i < padLen; i += 4) pBd.getUint32(i, Endian.little),
    ];
    if (words.length % 2 == 1) words.add(0);

    for (var i = 0; i < words.length; i++) {
      final w = words[i];
      var term = _mul32(w, i % 2 == 0 ? keyA : keyB);
      var offset = _mul32(_rol16(w), i % 2 == 0 ? 0xEF0569FB : 0xC31713DB);
      if (i == 0) {
        term = (term + _mul32(_cs64Adjustment0, factor0)) & _u32Mask;
        offset = (offset + _cs64Adjustment1) & _u32Mask;
      }
      terms.add(term);
      offsets.add(offset);
    }

    var swapAcc = 0, swapLast = 0, state = 0, acc = 0;
    for (var i = 0; i < terms.length; i += 2) {
      final x = terms[i];
      final y = terms[i + 1];
      var t = _rol16((offsets[i] + x) & _u32Mask);
      var q = _mul32(t, 0x76F50F34);
      swapAcc = (swapAcc + (_mul32(_rol16(q), 0xC3EFEA97) + q)) & _u32Mask;

      t = _rol16((offsets[i + 1] + y) & _u32Mask);
      q = _mul32(t, 0x1881CE3C);
      swapLast = (_mul32(_rol16(q), 0x35BD1EC9) + q) & _u32Mask;
      swapAcc = (swapAcc + swapLast) & _u32Mask;

      state = (_mul32(state, keyA) + x) & _u32Mask;
      state = _mul32(_rol16(state), 0xCF98B111);
      state = _mul32(_rol16(state), 0x87085B9F);
      state = _mul32(_rol16(state), 0x12CEB96D);
      state = _mul32(_rol16(state), 0x257E1D83);
      acc = (acc + state) & _u32Mask;

      t = (_mul32(state, keyB) + y) & _u32Mask;
      t = _mul32(_rol16(t), 0xA27416F5);
      t = _mul32(_rol16(t), 0xD38396FF);
      state = _mul32(_rol16(_mul32(_rol16(t), 0x7C932B89)), 0xBFA49F69);
      acc = (acc + state) & _u32Mask;
    }

    return ((swapLast ^ state) & _u32Mask, (swapAcc ^ acc) & _u32Mask);
  }
}
