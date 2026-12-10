import { ArrowRight, AudioWaveform, BrainCircuit, Mic } from "lucide-react";

export type PipelineStage = "idle" | "recording" | "stt" | "llm" | "tts";

export type PipelineMetrics = {
  sttMs: number | null;
  llmMs: number | null;
  ttsMs: number | null;
  ttsUsed: "elevenlabs" | "gpt-sovits" | "gemini" | "gemini-fallback" | "browser" | null;
};

type Props = {
  stage: PipelineStage;
  metrics: PipelineMetrics;
  sttEngine: "server" | "browser";
  ttsEngine: "elevenlabs" | "gpt-sovits" | "gemini";
};

function fmtMs(ms: number | null) {
  if (ms == null) return "";
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${ms}ms`;
}

export default function VoicePipelineBar({ stage, metrics, sttEngine, ttsEngine }: Props) {
  const sttActive = stage === "recording" || stage === "stt";
  const llmActive = stage === "llm";
  const ttsActive = stage === "tts";

  const ttsLabel =
    metrics.ttsUsed === "elevenlabs"
      ? "ElevenLabs"
      : metrics.ttsUsed === "gpt-sovits"
      ? "GPT-SoVITS"
      : metrics.ttsUsed === "gemini-fallback"
      ? "Gemini (폴백)"
      : metrics.ttsUsed === "browser"
      ? "브라우저 음성"
      : ttsEngine === "elevenlabs"
      ? "ElevenLabs"
      : ttsEngine === "gpt-sovits"
      ? "GPT-SoVITS"
      : "Gemini TTS";

  return (
    <div
      className="mt-3 flex flex-wrap items-center justify-center gap-1.5 px-3 py-2 rounded-md border border-cyan-400/25 bg-[#081220]/75 backdrop-blur-md text-[11px]"
      style={{ fontFamily: "'JetBrains Mono', monospace" }}
    >
      {/* Stage 1: STT */}
      <div
        className={`flex items-center gap-1.5 px-2 py-1 rounded border transition-colors ${
          sttActive
            ? "border-emerald-400/80 bg-emerald-500/20 text-emerald-100 shadow-[0_0_12px_rgba(74,222,128,0.35)]"
            : "border-cyan-400/20 bg-cyan-950/30 text-cyan-200/80"
        }`}
      >
        <Mic className="w-3 h-3" />
        <span>{stage === "recording" ? "REC" : sttEngine === "server" ? "STT · AI" : "STT · WEB"}</span>
        {metrics.sttMs != null && <span className="text-[10px] text-cyan-300/75 tnum">{fmtMs(metrics.sttMs)}</span>}
      </div>

      <ArrowRight className="w-3 h-3 text-cyan-400/50" />

      {/* Stage 2: LLM */}
      <div
        className={`flex items-center gap-1.5 px-2 py-1 rounded border transition-colors ${
          llmActive
            ? "border-cyan-300/90 bg-cyan-400/20 text-cyan-50 shadow-[0_0_12px_rgba(56,242,255,0.4)]"
            : "border-cyan-400/20 bg-cyan-950/30 text-cyan-200/80"
        }`}
      >
        <BrainCircuit className="w-3 h-3" />
        <span>ROTOM AI</span>
        {metrics.llmMs != null && <span className="text-[10px] text-cyan-300/75 tnum">{fmtMs(metrics.llmMs)}</span>}
      </div>

      <ArrowRight className="w-3 h-3 text-cyan-400/50" />

      {/* Stage 3: TTS */}
      <div
        className={`flex items-center gap-1.5 px-2 py-1 rounded border transition-colors ${
          ttsActive
            ? "border-orange-400/90 bg-orange-500/25 text-orange-100 shadow-[0_0_12px_rgba(255,122,47,0.45)]"
            : "border-cyan-400/20 bg-cyan-950/30 text-cyan-200/80"
        }`}
      >
        <AudioWaveform className="w-3 h-3" />
        <span>{ttsLabel}</span>
        {metrics.ttsMs != null && <span className="text-[10px] text-cyan-300/75 tnum">{fmtMs(metrics.ttsMs)}</span>}
      </div>
    </div>
  );
}
