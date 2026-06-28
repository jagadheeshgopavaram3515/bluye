"use client";

import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useState } from "react";
import { DEFAULT_STATE, connectDashboard, type DashboardState } from "@/services/bluyeApi";
import StatusBar from "@/components/StatusBar";
import Speedometer from "@/components/Speedometer";
import BluyeAvatar from "@/components/BluyeAvatar";
import VoiceBanner from "@/components/VoiceBanner";
import MusicPanel from "@/components/MusicPanel";
import NavigationPanel from "@/components/NavigationPanel";
import FuelCard from "@/components/FuelCard";
import BatteryCard from "@/components/BatteryCard";
import VoiceController from "@/components/VoiceController";
import BackendStatus from "@/components/BackendStatus";

export default function Page() {
  const [s, setS] = useState<DashboardState>(DEFAULT_STATE);
  const [localPlayback, setLocalPlayback] = useState<{
    state: "speaking" | "idle";
    emotion?: string;
  } | null>(null);
  const [scale, setScale] = useState(1);

  // Real-time state via WS /ws/dashboard (REST recovery on reconnect). Partial
  // snapshots are merged over telemetry so speed/fuel/etc. keep their values.
  useEffect(
    () => connectDashboard((p) => setS((prev) => ({ ...prev, ...p }))),
    []
  );

  // Navigation is shown ONLY when maps/nav is requested by the backend.
  const showNav = !!s.nav_active;

  // The local audio element knows the exact frame playback starts. Use that
  // signal for the avatar, then hand control back once the pushed backend state
  // catches up. This removes visible listening lag without changing lifecycle
  // ownership or the backend/dashboard broadcaster.
  useEffect(() => {
    if (localPlayback?.state === s.state) setLocalPlayback(null);
  }, [s.state, localPlayback]);

  const avatarState = localPlayback?.state ?? s.state;
  const avatarEmotion = localPlayback?.emotion ?? s.emotion;

  // Fit the fixed 1280x720 stage into the actual viewport (1:1 on the Pi).
  useEffect(() => {
    const fit = () => setScale(Math.min(window.innerWidth / 1280, window.innerHeight / 720));
    fit();
    window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, []);

  return (
    <main className="fixed inset-0 grid place-items-center overflow-hidden bg-black">
      <div
        className="relative origin-center overflow-hidden bg-black"
        style={{ width: 1280, height: 720, transform: `scale(${scale})` }}
      >
        {/* ---- background video (full screen, no bars) ---- */}
        <BluyeAvatar state={avatarState} emotion={avatarEmotion} mode={String(s.mode)} />

        {/* ---- edge vignette: darkens panel zones, keeps avatar bright. No blur. ---- */}
        <div
          className="pointer-events-none absolute inset-0 z-[1]"
          style={{
            background:
              "linear-gradient(90deg, rgba(5,8,15,0.62) 0%, rgba(5,8,15,0) 22%, rgba(5,8,15,0) 76%, rgba(5,8,15,0.62) 100%)," +
              "linear-gradient(180deg, rgba(5,8,15,0.55) 0%, rgba(5,8,15,0) 14%, rgba(5,8,15,0) 70%, rgba(5,8,15,0.66) 100%)",
          }}
        />

        {/* ---- overlay UI ---- */}
        <div className="absolute inset-0 z-10">
          {/* top status bar */}
          <div className="absolute inset-x-0 top-0">
            <StatusBar connected temperature={28} />
          </div>

          {/* left: speedometer */}
          <div className="absolute left-[26px] top-[150px]">
            <Speedometer speed={s.speed} rpm={s.rpm} gear={s.gear} />
          </div>

          {/* left bottom: ODO / TRIP */}
          <div className="absolute bottom-[30px] left-[40px] flex items-center gap-8 text-[14px]">
            <div className="flex items-baseline gap-2">
              <span className="text-[12px] font-semibold tracking-[0.18em] text-cyan">ODO</span>
              <span className="font-semibold tabular-nums text-white">2564</span>
              <span className="text-[#8fb2d8]">km</span>
            </div>
            <div className="flex items-baseline gap-2">
              <span className="text-[12px] font-semibold tracking-[0.18em] text-cyan">TRIP A</span>
              <span className="font-semibold tabular-nums text-white">128.6</span>
              <span className="text-[#8fb2d8]">km</span>
            </div>
          </div>

          {/* right: navigation card — ONLY when maps/navigation is requested */}
          <AnimatePresence>
            {showNav && (
              <motion.div
                key="nav"
                className="absolute right-[26px] top-[150px] h-[300px] w-[300px]"
                initial={{ opacity: 0, x: 40 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, x: 40 }}
                transition={{ duration: 0.3, ease: "easeOut" }}
              >
                <NavigationPanel nav={s.navigation} />
              </motion.div>
            )}
          </AnimatePresence>

          {/* right bottom: fuel + battery */}
          <div className="absolute bottom-[30px] right-[26px] grid w-[300px] grid-cols-2 gap-3">
            <FuelCard fuel={s.fuel} />
            <BatteryCard battery={s.battery} />
          </div>

          {/* center bottom: voice banner */}
          <div className="absolute bottom-[110px] left-1/2 w-[560px] -translate-x-1/2">
            <VoiceBanner reply={s.reply} />
          </div>

          {/* center bottom: music panel (directly below the voice banner) —
              ONLY when music is requested in voice. Centering lives on this
              non-animated wrapper so Framer's transform doesn't undo it. */}
          <div className="absolute bottom-[36px] left-1/2 w-[560px] -translate-x-1/2">
            <AnimatePresence>
              {s.music_active && (
                <motion.div
                  key="music"
                  className="panel px-5 py-3"
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: 20 }}
                  transition={{ duration: 0.3, ease: "easeOut" }}
                >
                  <MusicPanel song={s.song} artist={s.artist} playing={s.playing} />
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        </div>

        {/* top-right backend health + live state pill */}
        <BackendStatus state={s.state} mode={String(s.mode)} />

        {/* dashboard's own voice client (mic + auto-start pickup line) */}
        <VoiceController
          onPlaybackState={(state, emotion) => setLocalPlayback({ state, emotion })}
        />
      </div>
    </main>
  );
}
