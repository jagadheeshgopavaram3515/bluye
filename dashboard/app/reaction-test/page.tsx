"use client";

import { useEffect, useState } from "react";
import BluyeAvatar from "@/components/BluyeAvatar";

type AuditEntry = { ts: string; tag: string; data: unknown };

export default function ReactionTestPage() {
  const [state, setState] = useState<"idle" | "thinking" | "speaking">("idle");
  const [emotion, setEmotion] = useState<string>("idle-default");
  const [turnId, setTurnId] = useState<string>("TEST-0");
  const [entries, setEntries] = useState<AuditEntry[]>([]);

  useEffect(() => {
    const origLog = console.log;
    const origWarn = console.warn;
    const origErr = console.error;
    const capture = (tag: string, args: unknown[]) => {
      const first = String(args[0] ?? "");
      if (first.includes("[REACTION_AUDIT]") || first.includes("[AVATAR]")) {
        setEntries((prev) => [
          ...prev.slice(-60),
          { ts: new Date().toISOString().slice(11, 23), tag: first, data: args[1] ?? null },
        ]);
      }
    };
    console.log = (...args) => {
      capture("log", args);
      origLog(...args);
    };
    console.warn = (...args) => {
      capture("warn", args);
      origWarn(...args);
    };
    console.error = (...args) => {
      capture("error", args);
      origErr(...args);
    };
    const onComplete = (ev: Event) => {
      const detail = (ev as CustomEvent).detail;
      setEntries((prev) => [
        ...prev.slice(-60),
        { ts: new Date().toISOString().slice(11, 23), tag: "[EVENT] bluye-reaction-complete", data: detail },
      ]);
    };
    window.addEventListener("bluye-reaction-complete", onComplete);
    return () => {
      console.log = origLog;
      console.warn = origWarn;
      console.error = origErr;
      window.removeEventListener("bluye-reaction-complete", onComplete);
    };
  }, []);

  function trigger(clip: "laughing" | "anger" | "hungry" | "Talking") {
    const nextTurn = `TEST-${Date.now().toString().slice(-4)}`;
    setTurnId(nextTurn);
    setState("speaking");
    setEmotion(clip);
  }

  return (
    <main className="relative h-screen w-screen overflow-hidden bg-black text-white">
      <div className="relative h-full w-full">
        <BluyeAvatar state={state} emotion={emotion} mode="normal" turnId={turnId} />
      </div>
      <div className="absolute left-4 top-4 z-50 flex flex-wrap gap-2 rounded-lg bg-black/80 p-3 backdrop-blur">
        <button
          id="btn-laugh"
          type="button"
          onClick={() => trigger("laughing")}
          className="rounded bg-blue-600 px-3 py-1.5 text-sm font-semibold"
        >
          Trigger LAUGH (laughing)
        </button>
        <button
          id="btn-anger"
          type="button"
          onClick={() => trigger("anger")}
          className="rounded bg-red-600 px-3 py-1.5 text-sm font-semibold"
        >
          Trigger MOCK_ANNOYED (anger)
        </button>
        <button
          id="btn-hungry"
          type="button"
          onClick={() => trigger("hungry")}
          className="rounded bg-amber-600 px-3 py-1.5 text-sm font-semibold"
        >
          Trigger HUNGRY (hungry)
        </button>
        <button
          id="btn-talking"
          type="button"
          onClick={() => trigger("Talking")}
          className="rounded bg-emerald-600 px-3 py-1.5 text-sm font-semibold"
        >
          Trigger Talking
        </button>
        <button
          id="btn-idle"
          type="button"
          onClick={() => {
            setState("idle");
            setEmotion("idle-default");
          }}
          className="rounded bg-slate-600 px-3 py-1.5 text-sm font-semibold"
        >
          Reset Idle
        </button>
      </div>
      <pre
        id="reaction-audit-log"
        className="absolute bottom-4 left-4 right-4 z-50 max-h-64 overflow-auto rounded-lg bg-black/85 p-3 text-xs text-green-300"
      >
        {`state=${state} emotion=${emotion} turnId=${turnId}\n` +
          entries.map((e) => `${e.ts} ${e.tag} ${JSON.stringify(e.data)}`).join("\n")}
      </pre>
    </main>
  );
}
