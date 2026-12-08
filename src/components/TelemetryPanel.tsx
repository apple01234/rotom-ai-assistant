import { useEffect, useRef } from "react";
import type { RotomStatus } from "./RotomCore";

export type TelemetrySnapshot = {
  cpu: number;
  memory: number;
  gpu: number;
  vram: number;
  temp: number;
  disk: number;
  netDown: number;
  netUp: number;
  cpuHistory: number[];
  netHistory: number[];
};

type Props = {
  now: Date;
  telemetry: TelemetrySnapshot;
  status: RotomStatus;
  audioLevel: number;
};

function Sparkline({ data, stroke, fill }: { data: number[]; stroke: string; fill: string }) {
  const w = 220;
  const h = 44;
  const max = 100;
  const step = w / Math.max(1, data.length - 1);
  const pts = data.map((v, i) => `${(i * step).toFixed(1)},${(h - (Math.min(max, Math.max(2, v)) / max) * (h - 6) - 3).toFixed(1)}`);
  const line = pts.join(" ");
  const area = `0,${h} ${line} ${w},${h}`;

  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-11 overflow-visible">
      <line x1="0" y1={h * 0.5} x2={w} y2={h * 0.5} stroke="rgba(56,242,255,0.12)" strokeDasharray="3 3" />
      <polygon points={area} fill={fill} />
      <polyline points={line} fill="none" stroke={stroke} strokeWidth="1.6" strokeLinejoin="round" />
    </svg>
  );
}

export default function TelemetryPanel({ now, telemetry, status, audioLevel }: Props) {
  const waveCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const levelRef = useRef(audioLevel);
  const statusRef = useRef(status);
  levelRef.current = audioLevel;
  statusRef.current = status;

  // Live VOICE SIGNAL oscillograph matching bottom-left widget of screenshot
  useEffect(() => {
    const canvas = waveCanvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = 236;
    const h = 54;
    canvas.width = w * dpr;
    canvas.height = h * dpr;
    ctx.scale(dpr, dpr);

    let raf = 0;
    const draw = (ts: number) => {
      const t = ts * 0.001;
      const lvl = levelRef.current;
      const st = statusRef.current;
      ctx.clearRect(0, 0, w, h);

      // Center baseline
      ctx.strokeStyle = "rgba(56, 242, 255, 0.22)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(0, h / 2);
      ctx.lineTo(w, h / 2);
      ctx.stroke();

      const amp =
        st === "speaking"
          ? 16 + Math.max(0.3, lvl) * 14
          : st === "listening"
          ? 10 + lvl * 22
          : st === "thinking"
          ? 8
          : 3.5;

      // Vertical bar waveform
      const cols = 48;
      const gap = w / cols;
      for (let i = 0; i < cols; i++) {
        const normX = i / cols;
        const envelope = Math.sin(normX * Math.PI);
        const wave =
          Math.sin(t * 7.5 + i * 0.45) * 0.55 +
          Math.cos(t * 4.2 - i * 0.8) * 0.45;
        const barH = Math.max(2, Math.abs(wave) * amp * (0.35 + envelope * 0.85));
        ctx.fillStyle =
          st === "listening"
            ? "rgba(74, 222, 128, 0.85)"
            : st === "speaking"
            ? "rgba(255, 148, 66, 0.9)"
            : "rgba(56, 242, 255, 0.82)";
        ctx.fillRect(i * gap + 1, h / 2 - barH, Math.max(2, gap - 2.2), barH * 2);
      }

      raf = requestAnimationFrame(draw);
    };
    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, []);

  const pad = (n: number) => String(n).padStart(2, "0");
  const timeStr = `${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;
  const days = ["일", "월", "화", "수", "목", "금", "토"];
  const dateStr = `${now.getFullYear()}.${pad(now.getMonth() + 1)}.${pad(now.getDate())} (${days[now.getDay()]})`;

  return (
    <aside className="flex flex-col gap-2.5 w-full" style={{ fontFamily: "'JetBrains Mono', monospace" }}>
      {/* 1. Clock + CPU/MEM */}
      <section className="rounded-md border border-cyan-400/30 bg-[#081220]/78 p-3.5 backdrop-blur-md shadow-[inset_0_0_24px_rgba(56,242,255,0.05)]">
        <div className="text-[30px] leading-none font-bold tracking-wider text-cyan-100 tnum">
          {timeStr}
        </div>
        <div className="text-[11px] text-cyan-300/70 mt-1.5">{dateStr}</div>
        <div className="mt-3 space-y-2 text-[10px]">
          <div>
            <div className="flex justify-between text-cyan-200/85 mb-1">
              <span>CPU</span>
              <span className="tnum">{telemetry.cpu}%</span>
            </div>
            <div className="h-1.5 bg-cyan-950/90 rounded-sm overflow-hidden">
              <div
                className="h-full bg-gradient-to-r from-cyan-500 to-cyan-300 transition-all duration-500"
                style={{ width: `${telemetry.cpu}%` }}
              />
            </div>
          </div>
          <div>
            <div className="flex justify-between text-cyan-200/85 mb-1">
              <span>MEMORY</span>
              <span className="tnum">{telemetry.memory}%</span>
            </div>
            <div className="h-1.5 bg-cyan-950/90 rounded-sm overflow-hidden">
              <div
                className="h-full bg-gradient-to-r from-sky-500 to-cyan-300 transition-all duration-500"
                style={{ width: `${telemetry.memory}%` }}
              />
            </div>
          </div>
        </div>
      </section>

      {/* 2. SYSTEM DIAGNOSTICS */}
      <section className="rounded-md border border-cyan-400/30 bg-[#081220]/78 p-3.5 backdrop-blur-md">
        <div className="flex items-center justify-between text-[10px] tracking-[0.14em] text-cyan-300 mb-1.5">
          <span className="font-semibold">SYSTEM DIAGNOSTICS</span>
          <span className="text-cyan-400/70">LIVE</span>
        </div>
        <div className="text-[10px] text-cyan-200/70 mb-1 tnum">CPU LOAD {telemetry.cpu}%</div>
        <Sparkline
          data={telemetry.cpuHistory}
          stroke="#38f2ff"
          fill="rgba(56, 242, 255, 0.16)"
        />
        <div className="mt-2.5 space-y-1.5 text-[10px]">
          {[
            { label: "GPU", value: `${telemetry.gpu}%`, pct: telemetry.gpu, color: "from-cyan-500 to-teal-300" },
            { label: "VRAM", value: `${telemetry.vram.toFixed(1)} / 8 GB`, pct: (telemetry.vram / 8) * 100, color: "from-sky-500 to-cyan-300" },
            { label: "GPU TEMP", value: `${telemetry.temp}°C`, pct: telemetry.temp, color: "from-amber-400 to-orange-400" },
            { label: "DISK C", value: `${telemetry.disk}%`, pct: telemetry.disk, color: "from-cyan-500 to-cyan-300" },
          ].map(row => (
            <div key={row.label}>
              <div className="flex justify-between text-cyan-100/80 mb-0.5">
                <span>{row.label}</span>
                <span className="tnum">{row.value}</span>
              </div>
              <div className="h-1 bg-cyan-950/90 rounded-sm overflow-hidden">
                <div
                  className={`h-full bg-gradient-to-r ${row.color} transition-all duration-500`}
                  style={{ width: `${Math.min(100, Math.round(row.pct))}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* 3. NETWORK */}
      <section className="rounded-md border border-cyan-400/30 bg-[#081220]/78 p-3.5 backdrop-blur-md">
        <div className="flex items-center justify-between text-[10px] tracking-[0.14em] mb-1">
          <span className="font-semibold text-cyan-300">NETWORK</span>
          <span className="text-[#4ade80]">LINK · ONLINE</span>
        </div>
        <Sparkline
          data={telemetry.netHistory}
          stroke="#67e8f9"
          fill="rgba(103, 232, 249, 0.12)"
        />
        <div className="flex justify-between text-[10px] text-cyan-200/75 mt-1 tnum">
          <span>DN {telemetry.netDown.toFixed(1)} Mbps</span>
          <span>UP {telemetry.netUp.toFixed(1)} Mbps</span>
        </div>
      </section>

      {/* 4. VOICE SIGNAL */}
      <section className="rounded-md border border-cyan-400/30 bg-[#081220]/78 p-3.5 backdrop-blur-md">
        <div className="flex items-center justify-between text-[10px] tracking-[0.14em] mb-1.5">
          <span className="font-semibold text-cyan-300">VOICE SIGNAL</span>
          <span className="text-cyan-200/70">
            {status === "listening" ? "MIC LIVE" : status === "speaking" ? "OUT LIVE" : "READY"}
          </span>
        </div>
        <canvas ref={waveCanvasRef} className="w-full h-[54px] block" aria-hidden="true" />
      </section>
    </aside>
  );
}
