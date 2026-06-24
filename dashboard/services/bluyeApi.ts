/**
 * bluyeApi — single service layer for all backend contracts (configurable).
 *
 * The dashboard polls GET {API_BASE}{STATE_PATH} every POLL_MS. Everything the
 * UI needs comes from one payload. If the backend is unreachable, we fall back
 * to a demo state so the kiosk still renders (and gently cycles emotions).
 *
 * Configure via env (frontend):
 *   NEXT_PUBLIC_BLUYE_API   default http://localhost:8080
 *   NEXT_PUBLIC_STATE_PATH  default /api/dashboard/state
 *   NEXT_PUBLIC_POLL_MS     default 500
 */

export type Navigation = {
  status: "idle" | "starting" | "navigating" | "arrived" | "cancelled";
  destination: string;
  next_turn: string;
  distance: string;
  road: string;
  remaining: string;
  eta: string;
  progress: number;
  current_segment: string;
};

export type Mode = "normal" | "beast" | "beast_activation" | "beast_deactivation";

export type DashboardState = {
  /** idle | listening | thinking | speaking */
  state: string;
  turn_id?: string | null;
  state_revision?: number;
  emotion: string;
  mode: Mode | string;
  reply: string;
  user_text: string;
  assistant_text: string;
  music_active: boolean;
  speed: number;
  rpm: number;
  gear: number;
  song: string;
  artist: string;
  playing?: boolean;
  fuel: number; // %
  battery: number; // volts
  /** Navigation panel is shown ONLY when this is true (i.e. maps/nav requested). */
  nav_active?: boolean;
  navigation: Navigation;
};

// ---- config -----------------------------------------------------------------
export const API_BASE =
  process.env.NEXT_PUBLIC_BLUYE_API ?? "http://localhost:8080";
export const STATE_PATH =
  process.env.NEXT_PUBLIC_STATE_PATH ?? "/api/dashboard/state";
export const POLL_MS = Number(process.env.NEXT_PUBLIC_POLL_MS ?? 500);

// ---- emotion -> video file --------------------------------------------------
// Exact filenames as they exist in /public/videos (spaces & typos preserved).
const VIDEO_FILE: Record<string, string> = {
  "idle-default": "ideal-default.mp4",
  "ideal-default": "ideal-default.mp4",
  neutral: "ideal-default.mp4",
  startup: "startup.mp4",
  listening: "listening.mp4",
  thinking: "thinking.mp4",
  talking: "Talking.mp4",
  talking2: "Talking2.mp4",
  talking3: "Talking3.mp4",
  laughing: "laughing.mp4",
  happy: "laughing.mp4",
  sad: "sad.mp4",
  anger: "anger.mp4",
  angry: "anger.mp4",
  curious: "curious.mp4",
  playful: "curious.mp4",
  goodbye: "goodbye.mp4",
  "comming close happily": "comming close happly.mp4",
  "comming close happly": "comming close happly.mp4",
  // beast videos
  "beastmode activation": "beastmode activation.mp4",
  "being in beastmode": "being in beastmode.mp4",
  "beast mode deactivation": "beast mode deactivation.mp4",
};

export const BEAST = {
  activation: videoSrc("beastmode activation"),
  loop: videoSrc("being in beastmode"),
  deactivation: videoSrc("beast mode deactivation"),
  idle: videoSrc("ideal-default"),
};

/** Resolve an emotion name to a playable /videos URL (space-safe). */
export function videoSrc(emotion: string): string {
  const key = (emotion ?? "").trim().toLowerCase();
  const file = VIDEO_FILE[key] ?? VIDEO_FILE["ideal-default"];
  return "/videos/" + encodeURIComponent(file);
}

// ---- demo / fallback state --------------------------------------------------
export const DEFAULT_STATE: DashboardState = {
  state: "idle",
  turn_id: null,
  state_revision: 0,
  emotion: "idle-default",
  mode: "normal",
  reply: "Clear roads ahead. Let's ride!",
  user_text: "",
  assistant_text: "Clear roads ahead. Let's ride!",
  music_active: false, // music panel hidden until asked in voice
  speed: 72,
  rpm: 6500,
  gear: 6,
  song: "Night Ride",
  artist: "Arijit Singh",
  playing: true,
  fuel: 62,
  battery: 13.4,
  nav_active: false, // hidden until maps/navigation is requested
  navigation: {
    status: "idle",
    destination: "",
    next_turn: "",
    distance: "",
    road: "",
    remaining: "",
    eta: "",
    progress: 0,
    current_segment: "",
  },
};

const DEMO_EMOTIONS = ["idle-default", "thinking", "Talking", "laughing", "curious", "listening"];

function demoState(tick: number): DashboardState {
  // Gently animate the demo so the avatar + gauges aren't frozen offline.
  const e = DEMO_EMOTIONS[Math.floor(tick / 8) % DEMO_EMOTIONS.length];
  const speed = 60 + Math.round(20 * Math.abs(Math.sin(tick / 12)));
  return {
    ...DEFAULT_STATE,
    emotion: e,
    speed,
    rpm: 3000 + speed * 60,
  };
}

// ---- polling ----------------------------------------------------------------
/**
 * Start polling the backend. Returns a stop() function. On any failure it serves
 * the demo state so the dashboard never goes blank.
 */
export function pollDashboardState(
  onUpdate: (s: DashboardState) => void,
  opts?: { intervalMs?: number; base?: string; path?: string }
): () => void {
  const interval = opts?.intervalMs ?? POLL_MS;
  const url = (opts?.base ?? API_BASE) + (opts?.path ?? STATE_PATH);
  let stopped = false;
  let tick = 0;

  async function loop() {
    while (!stopped) {
      try {
        const res = await fetch(url, { cache: "no-store" });
        if (!res.ok) throw new Error(String(res.status));
        const data = (await res.json()) as DashboardState;
        onUpdate({ ...DEFAULT_STATE, ...data });
      } catch {
        onUpdate(demoState(tick)); // backend not ready → demo
      }
      tick += 1;
      await new Promise((r) => setTimeout(r, interval));
    }
  }
  loop();
  return () => {
    stopped = true;
  };
}

// ---- realtime: WS /ws/dashboard (primary) + REST recovery -------------------
/**
 * Connect to the backend's real-time state feed. The backend PUSHES a snapshot
 * on connect and on every change (no polling). On disconnect we recover via the
 * REST snapshot and retry the socket. onUpdate receives a partial snapshot to
 * merge over the previous state (telemetry like speed/fuel keeps its values).
 */
export function connectDashboard(
  onUpdate: (partial: Partial<DashboardState>) => void,
  opts?: { base?: string }
): () => void {
  const base = opts?.base ?? API_BASE;
  const wsUrl = base.replace(/^http/i, "ws") + "/ws/dashboard";
  const restUrl = base + "/api/dashboard/state";
  let stopped = false;
  let ws: WebSocket | null = null;
  let retry: ReturnType<typeof setTimeout> | undefined;
  let highestRevision = -1;

  function deliver(partial: Partial<DashboardState>) {
    const revision = Number(partial.state_revision ?? -1);
    if (revision >= 0 && revision <= highestRevision) return;
    if (revision >= 0) highestRevision = revision;
    onUpdate(partial);
  }

  async function restRecover() {
    try {
      const r = await fetch(restUrl, { cache: "no-store" });
      if (r.ok) deliver(await r.json());
    } catch {
      /* backend down → keep last/default state */
    }
  }
  function schedule() {
    clearTimeout(retry);
    if (!stopped) retry = setTimeout(connect, 1200);
  }
  function connect() {
    if (stopped) return;
    try {
      ws = new WebSocket(wsUrl);
    } catch {
      schedule();
      return;
    }
    ws.onmessage = (e) => {
      try {
        deliver(JSON.parse(e.data));
      } catch {
        /* ignore malformed frame */
      }
    };
    ws.onclose = () => {
      if (!stopped) {
        restRecover();
        schedule();
      }
    };
    ws.onerror = () => {
      try {
        ws?.close();
      } catch {
        /* noop */
      }
    };
  }

  restRecover();
  connect();
  return () => {
    stopped = true;
    clearTimeout(retry);
    try {
      ws?.close();
    } catch {
      /* noop */
    }
  };
}
