"use client";

import { useEffect, useRef, useState } from "react";

/**
 * VAD Diagnostic — STANDALONE measurement page (/vad-test).
 *
 * Browser microphone + VAD ONLY. No FastAPI, no WebSocket, no Gemini, no STT,
 * no dashboard state, no avatar, no emotion, no network calls of any kind.
 * Purpose: measure whether the browser-side VAD produces false speech
 * detections (especially while idle) before the Raspberry Pi migration.
 *
 * Uses the EXACT thresholds + mic config that worked in webtest.html.
 */

// --- VAD thresholds (identical to the proven webtest.html hands-free path) ---
const VAD_START = 0.035; // begin an utterance above this RMS
const VAD_STOP = 0.018; // below this = silence
const VAD_SILENCE_MS = 800; // trailing silence that ends an utterance
const VAD_MIN_MS = 400; // shortest accepted utterance
const VAD_PEAK_MIN = 0.08; // an accepted utterance must peak at least this loud

type VState = "IDLE" | "SPEECH" | "SILENCE";
type Entry = {
  id: number;
  start: string;
  duration: number; // seconds
  peak: number;
  result: "Accepted" | "Rejected";
};

const fmtClock = (sec: number) => {
  const s = Math.max(0, Math.floor(sec));
  const m = Math.floor(s / 60);
  return `${m}:${String(s % 60).padStart(2, "0")}`;
};

export default function VadTestPage() {
  const [running, setRunning] = useState(false);
  const [err, setErr] = useState("");

  // live display (sampled from refs, not per-frame React state)
  const [rms, setRms] = useState(0);
  const [peakHold, setPeakHold] = useState(0);
  const [vstate, setVstate] = useState<VState>("IDLE");
  const [tick, setTick] = useState(0); // forces clocks to refresh

  // counters
  const [speechCount, setSpeechCount] = useState(0);
  const [accepted, setAccepted] = useState(0);
  const [rejected, setRejected] = useState(0);
  const [history, setHistory] = useState<Entry[]>([]);
  const [sessionStart, setSessionStart] = useState<number | null>(null);

  // idle-noise watch
  const [idleWatch, setIdleWatch] = useState(false);
  const [falseIdle, setFalseIdle] = useState(0);
  const idleWatchRef = useRef(false);
  const lastSpeechRef = useRef(0); // ms timestamp of last speech-start

  // audio graph refs (held so the graph can't be GC'd)
  const ctxRef = useRef<AudioContext | null>(null);
  const nodesRef = useRef<{ src?: MediaStreamAudioSourceNode; proc?: ScriptProcessorNode; mute?: GainNode; stream?: MediaStream }>({});

  // vad working refs (read by the display sampler)
  const rmsRef = useRef(0);
  const heldRef = useRef(0);
  const stateRef = useRef<VState>("IDLE");
  const idRef = useRef(0);

  useEffect(() => {
    idleWatchRef.current = idleWatch;
    if (idleWatch) {
      setFalseIdle(0);
      lastSpeechRef.current = Date.now();
    }
  }, [idleWatch]);

  async function start() {
    setErr("");
    let stream: MediaStream;
    try {
      // EXACT mic config from webtest.html (all processing ON).
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
    } catch (e) {
      setErr("Microphone blocked: " + String(e) + " — allow mic for this page and retry.");
      return;
    }
    const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    const ctx = new Ctx();
    try {
      await ctx.resume();
    } catch {
      /* noop */
    }
    const source = ctx.createMediaStreamSource(stream);
    const proc = ctx.createScriptProcessor(4096, 1, 1);

    // closure-local VAD state (exactly like webtest.html)
    let speaking = false;
    let speechAt = 0;
    let silenceAt = 0;
    let peak = 0;
    let startClock = "";

    proc.onaudioprocess = (e) => {
      const buf = e.inputBuffer.getChannelData(0);
      let s = 0;
      for (let i = 0; i < buf.length; i++) s += buf[i] * buf[i];
      const r = Math.sqrt(s / buf.length);
      rmsRef.current = r;
      heldRef.current = Math.max(r, heldRef.current * 0.95); // peak-hold for display
      const tnow = performance.now();

      if (!speaking) {
        if (r > VAD_START) {
          speaking = true;
          speechAt = tnow;
          silenceAt = 0;
          peak = r;
          startClock = new Date().toLocaleTimeString();
          stateRef.current = "SPEECH";
          console.log("[VAD] speech start");
          setSpeechCount((c) => c + 1);
          lastSpeechRef.current = Date.now();
          if (idleWatchRef.current) setFalseIdle((f) => f + 1); // false activation while idle
        } else {
          stateRef.current = "IDLE";
        }
      } else {
        if (r > peak) peak = r;
        if (r < VAD_STOP) {
          if (!silenceAt) {
            silenceAt = tnow;
            stateRef.current = "SILENCE";
          } else if (tnow - silenceAt > VAD_SILENCE_MS) {
            const durMs = tnow - speechAt;
            speaking = false;
            stateRef.current = "IDLE";
            console.log("[VAD] speech end");
            const ok = durMs >= VAD_MIN_MS && peak >= VAD_PEAK_MIN;
            const entry: Entry = {
              id: ++idRef.current,
              start: startClock,
              duration: +(durMs / 1000).toFixed(2),
              peak: +peak.toFixed(3),
              result: ok ? "Accepted" : "Rejected",
            };
            if (ok) {
              console.log("[VAD] accepted");
              setAccepted((a) => a + 1);
            } else {
              console.log("[VAD] rejected");
              setRejected((a) => a + 1);
            }
            setHistory((h) => [entry, ...h].slice(0, 100));
            peak = 0;
            silenceAt = 0;
          }
        } else {
          silenceAt = 0;
          stateRef.current = "SPEECH";
        }
      }
    };

    const mute = ctx.createGain();
    mute.gain.value = 0; // never play the mic back
    source.connect(proc);
    proc.connect(mute);
    mute.connect(ctx.destination);

    ctxRef.current = ctx;
    nodesRef.current = { src: source, proc, mute, stream };
    lastSpeechRef.current = Date.now();
    setSessionStart(Date.now());
    setRunning(true);
  }

  function stop() {
    try {
      nodesRef.current.proc?.disconnect();
      nodesRef.current.src?.disconnect();
      nodesRef.current.mute?.disconnect();
      nodesRef.current.stream?.getTracks().forEach((t) => t.stop());
      ctxRef.current?.close();
    } catch {
      /* noop */
    }
    setRunning(false);
    setIdleWatch(false);
  }

  // display sampler (120ms) — keeps React off the audio thread
  useEffect(() => {
    if (!running) return;
    const id = window.setInterval(() => {
      setRms(rmsRef.current);
      setPeakHold(heldRef.current);
      setVstate(stateRef.current);
      setTick((t) => t + 1);
    }, 120);
    return () => window.clearInterval(id);
  }, [running]);

  useEffect(() => () => stop(), []); // cleanup on unmount

  // --- derived metrics ---
  const nowMs = Date.now();
  const sessionDur = sessionStart ? (nowMs - sessionStart) / 1000 : 0;
  const total = accepted + rejected;
  const acceptRatio = total > 0 ? Math.round((accepted / total) * 100) : 0;
  const idleSec = running ? (nowMs - lastSpeechRef.current) / 1000 : 0;
  const idleMin = idleSec / 60;
  void tick; // tick just drives the re-render so the clocks update

  function exportReport() {
    const report = {
      session_duration: fmtClock(sessionDur),
      speech_count: speechCount,
      accepted,
      rejected,
      acceptance_ratio: acceptRatio + "%",
      false_idle_activations: falseIdle,
      minutes_idle: fmtClock(idleSec),
      thresholds: { VAD_START, VAD_STOP, VAD_SILENCE_MS, VAD_MIN_MS, VAD_PEAK_MIN },
      mic: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      history,
    };
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "vad-diagnostic-report.json";
    a.click();
    URL.revokeObjectURL(url);
  }

  const stateColor = vstate === "SPEECH" ? "#22e0a1" : vstate === "SILENCE" ? "#ffd479" : "#7f8bb5";
  const barPct = Math.min(100, (rms / Math.max(VAD_START, 0.001)) * 50);

  return (
    <main className="min-h-screen bg-[#0b1020] p-6 font-mono text-[#e8eefc]">
      <div className="mx-auto max-w-[920px]">
        <h1 className="text-xl font-bold">🐉 Bluye — VAD Diagnostic</h1>
        <p className="mb-4 text-[13px] text-[#7f8bb5]">
          Standalone browser VAD measurement. No backend, no Gemini, no network. Thresholds + mic config identical to webtest.html.
        </p>

        <div className="mb-4 flex flex-wrap items-center gap-3">
          {!running ? (
            <button onClick={start} className="rounded-lg bg-[#1faa59] px-5 py-2 font-semibold text-white">
              ▶ Start measuring
            </button>
          ) : (
            <button onClick={stop} className="rounded-lg bg-[#ff4d4f] px-5 py-2 font-semibold text-white">
              ⏹ Stop
            </button>
          )}
          <button
            onClick={() => setIdleWatch((v) => !v)}
            disabled={!running}
            className={`rounded-lg px-5 py-2 font-semibold ${idleWatch ? "bg-[#ffae00] text-black" : "bg-[#243056] text-[#e8eefc]"} disabled:opacity-40`}
          >
            {idleWatch ? "● Idle watch ON (stay silent)" : "○ Start idle watch"}
          </button>
          <button onClick={exportReport} className="rounded-lg bg-[#2b6cff] px-5 py-2 font-semibold text-white">
            ⬇ Export Diagnostic Report
          </button>
        </div>
        {err && <div className="mb-4 rounded-lg border border-[#ff4d4f]/50 bg-[#ff4d4f]/10 p-3 text-[13px] text-[#ff9a9a]">{err}</div>}

        {/* live meter */}
        <section className="mb-4 rounded-xl border border-[#243056] bg-[#121a33] p-4">
          <div className="mb-2 flex items-center justify-between">
            <span className="text-[12px] uppercase tracking-wider text-[#7f8bb5]">Live</span>
            <span className="rounded-full px-3 py-1 text-[13px] font-bold" style={{ background: stateColor + "22", color: stateColor }}>
              {vstate}
            </span>
          </div>
          <div className="h-3 w-full overflow-hidden rounded bg-white/10">
            <div className="h-full" style={{ width: `${barPct}%`, background: rms > VAD_START ? "#22e0a1" : "#3bc9ff" }} />
          </div>
          <div className="mt-2 grid grid-cols-3 gap-2 text-[13px]">
            <div>Current RMS: <b>{rms.toFixed(4)}</b></div>
            <div>Peak RMS: <b>{peakHold.toFixed(4)}</b></div>
            <div>Start={VAD_START} Peak≥{VAD_PEAK_MIN}</div>
          </div>
        </section>

        {/* counters + session */}
        <div className="mb-4 grid grid-cols-2 gap-4 md:grid-cols-4">
          <Stat label="Speech Count" value={speechCount} />
          <Stat label="Accepted" value={accepted} color="#22e0a1" />
          <Stat label="Rejected" value={rejected} color="#ff9a9a" />
          <Stat label="Acceptance Ratio" value={acceptRatio + "%"} />
          <Stat label="Session Duration" value={fmtClock(sessionDur)} />
          <Stat label="Minutes Idle" value={fmtClock(idleSec)} sub={idleMin >= 5 ? "✓ ≥5 min" : ""} />
          <Stat label="False Idle Activations" value={falseIdle} color={falseIdle === 0 ? "#22e0a1" : "#ff9a9a"} sub={idleWatch ? "watching…" : "idle watch off"} />
          <Stat label="History Entries" value={history.length} />
        </div>

        {/* history */}
        <section className="rounded-xl border border-[#243056] bg-[#121a33] p-4">
          <div className="mb-2 text-[12px] uppercase tracking-wider text-[#7f8bb5]">History (last 100)</div>
          <div className="max-h-[40vh] overflow-auto">
            <table className="w-full text-left text-[13px]">
              <thead className="sticky top-0 bg-[#121a33] text-[#7f8bb5]">
                <tr>
                  <th className="py-1 pr-3">#</th>
                  <th className="py-1 pr-3">Start Time</th>
                  <th className="py-1 pr-3">Duration</th>
                  <th className="py-1 pr-3">Peak RMS</th>
                  <th className="py-1">Result</th>
                </tr>
              </thead>
              <tbody>
                {history.length === 0 && (
                  <tr><td colSpan={5} className="py-3 text-[#7f8bb5]">No detections yet.</td></tr>
                )}
                {history.map((e) => (
                  <tr key={e.id} className="border-t border-[#243056]/60">
                    <td className="py-1 pr-3">{e.id}</td>
                    <td className="py-1 pr-3">{e.start}</td>
                    <td className="py-1 pr-3">{e.duration.toFixed(2)}s</td>
                    <td className="py-1 pr-3">{e.peak.toFixed(3)}</td>
                    <td className="py-1 font-semibold" style={{ color: e.result === "Accepted" ? "#22e0a1" : "#ff9a9a" }}>
                      {e.result}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <p className="mt-4 text-[12px] text-[#7f8bb5]">
          Idle test: click <b>Start idle watch</b>, stay silent ~5 min. <b>False Idle Activations</b> must stay <b>0</b> for a clean Pi migration.
        </p>
      </div>
    </main>
  );
}

function Stat({ label, value, color, sub }: { label: string; value: string | number; color?: string; sub?: string }) {
  return (
    <div className="rounded-xl border border-[#243056] bg-[#121a33] p-3">
      <div className="text-[11px] uppercase tracking-wider text-[#7f8bb5]">{label}</div>
      <div className="text-[22px] font-bold" style={{ color: color ?? "#e8eefc" }}>{value}</div>
      {sub ? <div className="text-[11px] text-[#7f8bb5]">{sub}</div> : null}
    </div>
  );
}
