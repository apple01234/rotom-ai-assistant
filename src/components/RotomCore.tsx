import { useEffect, useRef, useState } from "react";

export type RotomStatus = "idle" | "listening" | "thinking" | "speaking";
export type RotomMood = "idle" | "happy" | "playful" | "curious" | "alert" | "thinking" | "proud";

type Props = {
  status: RotomStatus;
  mood: RotomMood;
  subtitle: string;
  audioLevel: number; // 0..1 live voice/tts energy
  cpu: number;
  gpu: number;
  neuralCore: string;
  voiceLabel: string;
  onPoke: () => void;
};

const STATUS_HEADLINE: Record<RotomStatus, string> = {
  idle: "STANDBY",
  listening: "LISTENING",
  thinking: "PROCESSING",
  speaking: "SPEAKING",
};

export default function RotomCore({
  status,
  mood,
  subtitle,
  audioLevel,
  cpu,
  gpu,
  neuralCore,
  voiceLabel,
  onPoke,
}: Props) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const levelRef = useRef(audioLevel);
  const statusRef = useRef(status);
  const [blinking, setBlinking] = useState(false);
  const [poked, setPoked] = useState(false);

  levelRef.current = audioLevel;
  statusRef.current = status;

  // Natural eye blinking
  useEffect(() => {
    let alive = true;
    let t1: number;
    let t2: number;
    const schedule = () => {
      const wait = 2600 + Math.random() * 3200;
      t1 = window.setTimeout(() => {
        if (!alive) return;
        setBlinking(true);
        t2 = window.setTimeout(() => {
          if (!alive) return;
          setBlinking(false);
          schedule();
        }, 140);
      }, wait);
    };
    schedule();
    return () => {
      alive = false;
      clearTimeout(t1);
      clearTimeout(t2);
    };
  }, []);

  // Radial HUD audio visualizer ring on <canvas>
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const size = 400;
    canvas.width = size * dpr;
    canvas.height = size * dpr;
    ctx.scale(dpr, dpr);

    const cx = size / 2;
    const cy = size / 2;
    const bars = 76;
    const barHeights = new Float32Array(bars).fill(8);
    let raf = 0;

    const render = (ts: number) => {
      const t = ts * 0.001;
      const lvl = levelRef.current;
      const st = statusRef.current;

      ctx.clearRect(0, 0, size, size);

      // Outer subtle rotating segmented arcs
      ctx.save();
      ctx.translate(cx, cy);
      ctx.rotate(t * (st === "thinking" ? 0.9 : 0.18));
      ctx.strokeStyle = "rgba(56, 242, 255, 0.32)";
      ctx.lineWidth = 1.5;
      for (let a = 0; a < 4; a++) {
        ctx.beginPath();
        const start = (a * Math.PI) / 2 + 0.14;
        ctx.arc(0, 0, 174, start, start + Math.PI / 2 - 0.36);
        ctx.stroke();
      }
      ctx.restore();

      // Counter-rotating dashed inner ring
      ctx.save();
      ctx.translate(cx, cy);
      ctx.rotate(-t * (st === "thinking" ? 1.2 : 0.25));
      ctx.strokeStyle =
        st === "listening"
          ? "rgba(74, 222, 128, 0.45)"
          : st === "speaking"
          ? "rgba(255, 148, 66, 0.55)"
          : "rgba(56, 242, 255, 0.4)";
      ctx.lineWidth = 1.5;
      ctx.setLineDash([6, 8]);
      ctx.beginPath();
      ctx.arc(0, 0, 118, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();

      // Radial spectrum bars (76 cyan rays like the Rotom monitor HUD)
      const innerR = 122;
      for (let i = 0; i < bars; i++) {
        const angle = (i / bars) * Math.PI * 2 - Math.PI / 2;
        let target = 14 + Math.sin(t * 2.4 + i * 0.45) * 6 + Math.cos(t * 1.3 - i * 0.25) * 4;

        if (st === "listening") {
          const boost = 16 + lvl * 42;
          target = 16 + Math.abs(Math.sin(t * 5.2 + i * 0.52)) * boost + Math.cos(t * 3 + i) * 5;
        } else if (st === "thinking") {
          const wave = Math.sin(i * 0.25 - t * 7.5);
          target = 14 + Math.max(0, wave) * 28;
        } else if (st === "speaking") {
          const voiceEnergy = Math.max(lvl, 0.32 + Math.abs(Math.sin(t * 8.5 + i * 0.3)) * 0.42);
          target =
            16 +
            (Math.abs(Math.sin(t * 9.5 + i * 0.65)) * 0.65 +
              Math.abs(Math.cos(t * 6.2 - i * 0.4)) * 0.35) *
              (42 * voiceEnergy);
        }

        barHeights[i] += (target - barHeights[i]) * 0.22;
        const h = Math.min(48, Math.max(6, barHeights[i]));

        const x1 = cx + Math.cos(angle) * innerR;
        const y1 = cy + Math.sin(angle) * innerR;
        const x2 = cx + Math.cos(angle) * (innerR + h);
        const y2 = cy + Math.sin(angle) * (innerR + h);

        ctx.beginPath();
        ctx.moveTo(x1, y1);
        ctx.lineTo(x2, y2);
        ctx.strokeStyle =
          st === "speaking" && h > 34
            ? "rgba(125, 250, 255, 0.96)"
            : st === "listening"
            ? "rgba(64, 245, 224, 0.92)"
            : "rgba(56, 242, 255, 0.85)";
        ctx.lineWidth = 2.6;
        ctx.lineCap = "round";
        ctx.stroke();
      }

      // Crisp inner glowing ring framing Rotom
      ctx.beginPath();
      ctx.arc(cx, cy, 112, 0, Math.PI * 2);
      ctx.strokeStyle = "rgba(186, 250, 255, 0.8)";
      ctx.lineWidth = 2;
      ctx.stroke();

      raf = requestAnimationFrame(render);
    };

    raf = requestAnimationFrame(render);
    return () => cancelAnimationFrame(raf);
  }, []);

  const handleClick = () => {
    setPoked(true);
    onPoke();
    window.setTimeout(() => setPoked(false), 520);
  };

  const effectiveMood: RotomMood =
    poked ? "alert" : status === "thinking" ? "thinking" : status === "listening" ? "curious" : mood;

  // Dynamic mouth height when speaking
  const speakOpen = status === "speaking" ? 10 + Math.round(Math.max(0.25, audioLevel) * 14) : 0;

  return (
    <div className="relative flex flex-col items-center justify-center w-full py-2">
      {/* Main Core Stage with 4 desktop HUD callouts */}
      <div className="relative w-[320px] h-[320px] sm:w-[370px] sm:h-[370px] xl:w-[420px] xl:h-[420px] flex items-center justify-center">
        {/* Desktop Callouts (matching the monitor screenshot) */}
        <div
          className="hidden xl:flex flex-col items-end absolute -left-36 top-16 w-40 text-right pointer-events-none"
          style={{ fontFamily: "'JetBrains Mono', monospace" }}
        >
          <span className="text-[10px] tracking-[0.18em] text-cyan-300/70">SECURITY</span>
          <span className="text-[11px] font-semibold text-cyan-100">GUARD ACTIVE</span>
          <div className="mt-1 h-[1px] w-28 bg-gradient-to-r from-cyan-400/20 to-cyan-300/80" />
        </div>

        <div
          className="hidden xl:flex flex-col items-end absolute -left-36 bottom-20 w-44 text-right pointer-events-none"
          style={{ fontFamily: "'JetBrains Mono', monospace" }}
        >
          <span className="text-[10px] tracking-[0.18em] text-cyan-300/70">COMPUTE</span>
          <span className="text-[11px] font-semibold text-cyan-100 tnum">
            GPU {gpu}% · CPU {cpu}%
          </span>
          <div className="mt-1 h-[1px] w-28 bg-gradient-to-r from-cyan-400/20 to-cyan-300/80" />
        </div>

        <div
          className="hidden xl:flex flex-col items-start absolute -right-36 top-16 w-44 text-left pointer-events-none"
          style={{ fontFamily: "'JetBrains Mono', monospace" }}
        >
          <span className="text-[10px] tracking-[0.18em] text-cyan-300/70">NEURAL CORE</span>
          <span className="text-[11px] font-semibold text-cyan-100">{neuralCore}</span>
          <div className="mt-1 h-[1px] w-28 bg-gradient-to-l from-cyan-400/20 to-cyan-300/80" />
        </div>

        <div
          className="hidden xl:flex flex-col items-start absolute -right-36 bottom-20 w-44 text-left pointer-events-none"
          style={{ fontFamily: "'JetBrains Mono', monospace" }}
        >
          <span className="text-[10px] tracking-[0.18em] text-cyan-300/70">VOICE SYNTH</span>
          <span className="text-[11px] font-semibold text-cyan-100">{voiceLabel}</span>
          <div className="mt-1 h-[1px] w-28 bg-gradient-to-l from-cyan-400/20 to-cyan-300/80" />
        </div>

        {/* Radial Visualizer Canvas */}
        <canvas
          ref={canvasRef}
          className="w-full h-full pointer-events-none"
          aria-hidden="true"
        />

        {/* Interactive Rotom Plasma Core Button */}
        <button
          type="button"
          onClick={handleClick}
          aria-label="로토무 코어 터치하기"
          className={`absolute w-[184px] h-[184px] sm:w-[214px] sm:h-[214px] xl:w-[232px] xl:h-[232px] rounded-full cursor-pointer focus-visible:outline-2 focus-visible:outline-cyan-300 transition-transform duration-200 ${
            poked ? "scale-105" : "hover:scale-[1.02]"
          }`}
        >
          <svg viewBox="0 0 240 240" className="w-full h-full drop-shadow-[0_0_28px_rgba(255,94,31,0.75)]">
            <defs>
              <radialGradient id="rotomBody" cx="50%" cy="38%" r="62%">
                <stop offset="0%" stopColor="#ff9640" />
                <stop offset="52%" stopColor="#ff5b1c" />
                <stop offset="100%" stopColor="#cc3200" />
              </radialGradient>
              <radialGradient id="rotomEye" cx="45%" cy="35%" r="65%">
                <stop offset="0%" stopColor="#b8ffff" />
                <stop offset="55%" stopColor="#38f2ff" />
                <stop offset="100%" stopColor="#06b6d4" />
              </radialGradient>
              <filter id="cyanGlow" x="-30%" y="-30%" width="160%" height="160%">
                <feGaussianBlur stdDeviation="3.5" result="blur" />
                <feMerge>
                  <feMergeNode in="blur" />
                  <feMergeNode in="SourceGraphic" />
                </feMerge>
              </filter>
            </defs>

            {/* Outer plasma aura */}
            <circle
              cx="120"
              cy="120"
              r="102"
              fill="none"
              stroke={poked || status === "speaking" ? "#7dfaff" : "#ff9442"}
              strokeOpacity="0.45"
              strokeWidth="4"
            />

            {/* Main Rotom Core Sphere */}
            <circle cx="120" cy="120" r="92" fill="url(#rotomBody)" stroke="#ffffff" strokeWidth="6" />

            {/* Subtle top glass reflection */}
            <ellipse cx="120" cy="64" rx="52" ry="18" fill="#ffffff" opacity="0.16" />

            {/* Electric spark spikes when poked or alert */}
            {(poked || effectiveMood === "alert") && (
              <g stroke="#7dfaff" strokeWidth="3.5" fill="none" strokeLinecap="round" filter="url(#cyanGlow)">
                <polyline points="24,84 44,92 32,108" />
                <polyline points="216,84 196,92 208,108" />
                <polyline points="112,18 122,34 134,16" />
              </g>
            )}

            {/* EYES */}
            {blinking ? (
              <g stroke="#ffffff" strokeWidth="5" strokeLinecap="round">
                <line x1="66" y1="104" x2="96" y2="108" />
                <line x1="174" y1="104" x2="144" y2="108" />
              </g>
            ) : effectiveMood === "happy" || effectiveMood === "proud" ? (
              <g fill="none" stroke="#9cfaff" strokeWidth="7" strokeLinecap="round" filter="url(#cyanGlow)">
                <path d="M 62 110 Q 80 84 98 110" />
                <path d="M 142 110 Q 160 84 178 110" />
              </g>
            ) : effectiveMood === "playful" ? (
              <>
                {/* Left open eye */}
                <g transform="rotate(-14 80 102)">
                  <ellipse cx="80" cy="102" rx="18" ry="27" fill="url(#rotomEye)" stroke="#ffffff" strokeWidth="4.5" filter="url(#cyanGlow)" />
                  <ellipse cx="75" cy="92" rx="5" ry="7" fill="#ffffff" opacity="0.85" />
                </g>
                {/* Right winking eye */}
                <path d="M 144 106 Q 162 90 180 106" fill="none" stroke="#ffffff" strokeWidth="6" strokeLinecap="round" />
              </>
            ) : (
              <>
                {/* Left tilted cyan oval eye (iconic Rotom eyes from screenshot) */}
                <g transform={`rotate(-16 80 102) ${effectiveMood === "thinking" ? "translate(4 -2)" : ""}`}>
                  <ellipse
                    cx="80"
                    cy="102"
                    rx={effectiveMood === "curious" ? "20" : "18"}
                    ry={effectiveMood === "curious" ? "29" : "27"}
                    fill="url(#rotomEye)"
                    stroke="#ffffff"
                    strokeWidth="4.5"
                    filter="url(#cyanGlow)"
                  />
                  <ellipse cx="74" cy="91" rx="5" ry="8" fill="#ffffff" opacity="0.85" />
                </g>
                {/* Right tilted cyan oval eye */}
                <g transform={`rotate(16 160 102) ${effectiveMood === "thinking" ? "translate(4 -2)" : ""}`}>
                  <ellipse
                    cx="160"
                    cy="102"
                    rx="18"
                    ry="27"
                    fill="url(#rotomEye)"
                    stroke="#ffffff"
                    strokeWidth="4.5"
                    filter="url(#cyanGlow)"
                  />
                  <ellipse cx="154" cy="91" rx="5" ry="8" fill="#ffffff" opacity="0.85" />
                </g>
              </>
            )}

            {/* MOUTH */}
            {status === "speaking" ? (
              <ellipse
                cx="120"
                cy="144"
                rx="22"
                ry={Math.max(8, Math.min(20, speakOpen))}
                fill="#ffffff"
                filter="url(#cyanGlow)"
              />
            ) : effectiveMood === "thinking" ? (
              <path
                d="M 102 145 Q 111 139 120 145 T 138 145"
                fill="none"
                stroke="#ffffff"
                strokeWidth="5.5"
                strokeLinecap="round"
              />
            ) : (
              /* Iconic joyful Rotom grin */
              <path
                d="M 96 135 Q 120 144 144 135 Q 142 158 120 158 Q 98 158 96 135 Z"
                fill="#ffffff"
              />
            )}
          </svg>
        </button>
      </div>

      {/* Live Status & Korean Subtitle directly below Rotom */}
      <div className="mt-1 text-center max-w-md px-4 py-1.5 rounded-lg bg-[#080f1d]/55 backdrop-blur-xs">
        <div
          className="text-lg sm:text-xl font-bold tracking-[0.28em] text-[#b9f7ff] drop-shadow-[0_0_12px_rgba(56,242,255,0.55)]"
          style={{ fontFamily: "'Orbitron', sans-serif" }}
        >
          {STATUS_HEADLINE[status]}
        </div>
        <p
          className="mt-1.5 text-sm sm:text-[15px] text-cyan-50/90 min-h-[1.75rem] line-clamp-2"
          style={{ wordBreak: "keep-all" }}
        >
          {subtitle}
        </p>
      </div>
    </div>
  );
}
