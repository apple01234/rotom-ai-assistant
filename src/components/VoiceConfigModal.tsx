import { useRef, useState } from "react";
import { AlertCircle, CheckCircle2, ChevronDown, ChevronUp, Loader2, Lock, Play, Radio, Sliders, Square, X } from "lucide-react";
import { callLocalGptSovits, isLocalSovitsUrl } from "../lib/localSovits";
import ElevenLabsPanel from "./ElevenLabsPanel";

export type PersonaStyle = "classic" | "tech" | "cute";
export type EmotionKey = "happy" | "playful" | "curious" | "alert";

export type EmotionRef = {
  refAudioPath: string;
  promptText: string;
};

export type VoiceConfig = {
  personaStyle: PersonaStyle;
  sttEngine: "server" | "browser";
  ttsEngine: "elevenlabs" | "gpt-sovits" | "gemini";
  gptSovitsUrl: string;
  refAudioPath: string;
  promptText: string;
  speedFactor: number;
  fallbackToGemini: boolean;
  emotionRefs: Partial<Record<EmotionKey, EmotionRef>>;
  elevenVoiceId: string;
  elevenVoiceName: string;
  elevenModel: string;
};

type Props = {
  config: VoiceConfig;
  onClose: () => void;
  onSaved: (next: VoiceConfig) => void;
};

const PERSONA_OPTIONS: Array<{ id: PersonaStyle; title: string; desc: string }> = [
  { id: "classic", title: "기본 장난꾸러기", desc: "활발하고 호기심 많은 ~로토! 말투" },
  { id: "tech", title: "시스템 분석가", desc: "침착·논리적인 브리핑형 ~로토." },
  { id: "cute", title: "다정한 파트너", desc: "응원하고 애교 섞인 ~로토~" },
];

const EMOTION_SLOTS: Array<{ key: EmotionKey; label: string; samplePath: string; samplePrompt: string }> = [
  {
    key: "happy",
    label: "신남 (happy / proud)",
    samplePath: "gpt-sovits/ref/rotom_ko_happy.wav",
    samplePrompt: "자, 얘들아, 이번 포켓 문제는 바로 내가 낼 거다로토!",
  },
  {
    key: "curious",
    label: "집중·호기심 (curious / thinking)",
    samplePath: "gpt-sovits/ref/rotom_ko_curious.wav",
    samplePrompt: "오늘 이야기에서 나랑 싸우는 상대는 누굴까로토?",
  },
  {
    key: "playful",
    label: "장난 (playful)",
    samplePath: "gpt-sovits/ref/rotom_ko_playful.wav",
    samplePrompt: "지우, 키아웨, 나몰빼미, 피카츄. 정답은 마지막에 알려 줄게로토!",
  },
  {
    key: "alert",
    label: "충격·긴급 (alert)",
    samplePath: "gpt-sovits/ref/rotom_ko_alert.wav",
    samplePrompt: "난 잘못한 거 없다로토! 두 번째 시즌 제6화, 인어 목걸이 사건에선",
  },
];

export default function VoiceConfigModal({ config, onClose, onSaved }: Props) {
  const [draft, setDraft] = useState<VoiceConfig>({
    ...config,
    emotionRefs: { ...(config.emotionRefs ?? {}) },
  });
  const [showEmotions, setShowEmotions] = useState(
    () => Object.keys(config.emotionRefs ?? {}).length > 0
  );
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [playingRef, setPlayingRef] = useState(false);
  const previewAudioRef = useRef<HTMLAudioElement | null>(null);
  const [testResult, setTestResult] = useState<{ ok: boolean; message: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const togglePlayRef = () => {
    if (playingRef && previewAudioRef.current) {
      previewAudioRef.current.pause();
      previewAudioRef.current = null;
      setPlayingRef(false);
      return;
    }
    const audio = new Audio("/rotom-ref-voice.wav");
    previewAudioRef.current = audio;
    setPlayingRef(true);
    audio.onended = () => {
      previewAudioRef.current = null;
      setPlayingRef(false);
    };
    audio.onerror = () => {
      previewAudioRef.current = null;
      setPlayingRef(false);
    };
    audio.play().catch(() => setPlayingRef(false));
  };

  const updateEmotionRef = (key: EmotionKey, field: keyof EmotionRef, value: string) => {
    setDraft(prev => {
      const current = prev.emotionRefs[key] ?? { refAudioPath: "", promptText: "" };
      const nextEntry = { ...current, [field]: value };
      const nextMap = { ...prev.emotionRefs };
      if (!nextEntry.refAudioPath.trim() && !nextEntry.promptText.trim()) {
        delete nextMap[key];
      } else {
        nextMap[key] = nextEntry;
      }
      return { ...prev, emotionRefs: nextMap };
    });
  };

  const handleTest = async () => {
    setTesting(true);
    setTestResult(null);
    setError(null);
    try {
      if (isLocalSovitsUrl(draft.gptSovitsUrl)) {
        const started = performance.now();
        try {
          const blob = await callLocalGptSovits(draft, "안녕하다로토! 음성 연결 테스트다로토!", "happy", 15000);
          const ms = Math.round(performance.now() - started);
          const url = URL.createObjectURL(blob);
          const audio = new Audio(url);
          audio.onended = () => URL.revokeObjectURL(url);
          audio.play().catch(() => URL.revokeObjectURL(url));
          setTestResult({
            ok: true,
            message: `내 PC의 GPT-SoVITS 연결 성공! (${ms}ms · ${(blob.size / 1024).toFixed(1)} KB WAV)`,
          });
        } catch (err) {
          const reason = err instanceof Error ? err.message : "";
          const looksLikeOffline =
            !reason || reason.includes("Failed to fetch") || reason.includes("NetworkError") || reason.includes("abort");
          setTestResult({
            ok: false,
            message: looksLikeOffline
              ? `내 PC의 GPT-SoVITS(${draft.gptSovitsUrl})에 연결하지 못했어요. Windows에서 최신 RotomLauncher.exe를 실행한 뒤 다시 테스트해 주세요.`
              : `GPT-SoVITS 응답 오류: ${reason}`,
          });
        }
        return;
      }

      const res = await fetch("/api/rotom/tts/test", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(draft),
      });
      const data = (await res.json()) as { ok?: boolean; message?: string };
      setTestResult({
        ok: Boolean(data.ok),
        message: data.message || "응답을 확인하지 못했어요.",
      });
    } catch {
      setTestResult({ ok: false, message: "연결 테스트 요청 중 오류가 발생했어요." });
    } finally {
      setTesting(false);
    }
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const res = await fetch("/api/rotom/voice-config", {
        method: "PUT",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(draft),
      });
      const data = (await res.json()) as { config?: VoiceConfig; error?: string };
      if (!res.ok || !data.config) {
        setError(data.error || "설정을 저장하지 못했어요.");
        return;
      }
      onSaved(data.config);
      onClose();
    } catch {
      setError("설정 저장 중 네트워크 오류가 발생했어요.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[#040812]/78 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="voice-config-title"
    >
      <div className="w-full max-w-xl rounded-lg border border-cyan-400/40 bg-[#081220] text-[#e6f4fa] shadow-[0_20px_60px_rgba(0,0,0,0.75)] overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-cyan-400/20">
          <div className="flex items-center gap-2">
            <Sliders className="w-4 h-4 text-cyan-300" />
            <h2 id="voice-config-title" className="text-sm font-semibold text-cyan-100">
              로토무 말투 &amp; 음성 설정
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="설정 닫기"
            className="p-1.5 rounded text-cyan-300/70 hover:text-cyan-50 hover:bg-cyan-400/10 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleSave} className="p-5 space-y-4 max-h-[82vh] overflow-y-auto text-sm" style={{ wordBreak: "keep-all" }}>
          {/* Pinned Rotom Reference Voice Banner */}
          <div className="rounded-md border border-orange-400/45 bg-orange-500/10 px-3.5 py-3 flex items-center justify-between gap-3">
            <div className="min-w-0">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-orange-200">
                <Lock className="w-3.5 h-3.5 shrink-0" />
                <span>고정 로토무 목소리 원본</span>
              </div>
              <p className="text-[11px] text-orange-100/80 mt-0.5 truncate">
                rotom_ko_ref.wav (6.9초 · 32kHz 모노 + 감정별 4종 클립 포함)
              </p>
            </div>
            <button
              type="button"
              onClick={togglePlayRef}
              className="shrink-0 px-3 py-1.5 rounded border border-orange-300/60 bg-orange-500/20 hover:bg-orange-500/35 text-orange-50 text-xs flex items-center gap-1.5 cursor-pointer"
            >
              {playingRef ? <Square className="w-3 h-3" /> : <Play className="w-3 h-3" />}
              <span>{playingRef ? "정지" : "원본 듣기"}</span>
            </button>
          </div>

          {/* Persona Style */}
          <div>
            <label className="block text-xs font-semibold text-cyan-200 mb-2">1. 로토무 말투 스타일</label>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              {PERSONA_OPTIONS.map(opt => (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setDraft(d => ({ ...d, personaStyle: opt.id }))}
                  className={`text-left p-2.5 rounded border cursor-pointer ${
                    draft.personaStyle === opt.id
                      ? "border-cyan-300 bg-cyan-400/15 text-cyan-50"
                      : "border-cyan-400/20 bg-[#0c1a2e]/70 text-cyan-200/75"
                  }`}
                >
                  <div className="text-xs font-semibold">{opt.title}</div>
                  <div className="text-[11px] text-cyan-200/70 mt-0.5">{opt.desc}</div>
                </button>
              ))}
            </div>
          </div>

          {/* STT Mode */}
          <div>
            <label className="block text-xs font-semibold text-cyan-200 mb-2">2. 음성 인식 (STT)</label>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setDraft(d => ({ ...d, sttEngine: "server" }))}
                className={`text-left p-2.5 rounded border cursor-pointer ${
                  draft.sttEngine === "server"
                    ? "border-cyan-300 bg-cyan-400/15 text-cyan-50"
                    : "border-cyan-400/20 bg-[#0c1a2e]/70 text-cyan-200/75"
                }`}
              >
                <div className="text-xs font-semibold">AI 고정밀 STT (추천)</div>
                <div className="text-[11px] text-cyan-200/70 mt-0.5">마이크 녹음·오디오 파일을 한국어 AI로 변환</div>
              </button>
              <button
                type="button"
                onClick={() => setDraft(d => ({ ...d, sttEngine: "browser" }))}
                className={`text-left p-2.5 rounded border cursor-pointer ${
                  draft.sttEngine === "browser"
                    ? "border-cyan-300 bg-cyan-400/15 text-cyan-50"
                    : "border-cyan-400/20 bg-[#0c1a2e]/70 text-cyan-200/75"
                }`}
              >
                <div className="text-xs font-semibold">브라우저 빠른 음성인식</div>
                <div className="text-[11px] text-cyan-200/70 mt-0.5">크롬 내장 음성인식으로 즉시 텍스트 변환</div>
              </button>
            </div>
          </div>

          {/* TTS Engine */}
          <div>
            <label className="block text-xs font-semibold text-cyan-200 mb-2">3. 로토무 음성 합성 (TTS)</label>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <button
                type="button"
                onClick={() => setDraft(d => ({ ...d, ttsEngine: "elevenlabs" }))}
                className={`text-left p-2.5 rounded border cursor-pointer ${
                  draft.ttsEngine === "elevenlabs"
                    ? "border-violet-300 bg-violet-500/20 text-violet-50"
                    : "border-cyan-400/20 bg-[#0c1a2e]/70 text-cyan-200/75"
                }`}
              >
                <div className="text-xs font-semibold">ElevenLabs (추천)</div>
                <div className="text-[11px] text-cyan-200/70 mt-0.5">PC 프로그램 없이 웹에서 바로 로토무 목소리</div>
              </button>
              <button
                type="button"
                onClick={() => setDraft(d => ({ ...d, ttsEngine: "gpt-sovits" }))}
                className={`text-left p-2.5 rounded border cursor-pointer ${
                  draft.ttsEngine === "gpt-sovits"
                    ? "border-orange-400 bg-orange-500/15 text-orange-50"
                    : "border-cyan-400/20 bg-[#0c1a2e]/70 text-cyan-200/75"
                }`}
              >
                <div className="text-xs font-semibold">GPT-SoVITS (내 PC)</div>
                <div className="text-[11px] text-cyan-200/70 mt-0.5">Windows 실행기를 켜 둔 PC에서만 동작</div>
              </button>
              <button
                type="button"
                onClick={() => setDraft(d => ({ ...d, ttsEngine: "gemini" }))}
                className={`text-left p-2.5 rounded border cursor-pointer ${
                  draft.ttsEngine === "gemini"
                    ? "border-cyan-300 bg-cyan-400/15 text-cyan-50"
                    : "border-cyan-400/20 bg-[#0c1a2e]/70 text-cyan-200/75"
                }`}
              >
                <div className="text-xs font-semibold">기본 AI 음성 (Gemini)</div>
                <div className="text-[11px] text-cyan-200/70 mt-0.5">별도 GPU 서버 없이 바로 한국어로 말하기</div>
              </button>
            </div>
          </div>

          {draft.ttsEngine === "elevenlabs" && (
            <ElevenLabsPanel draft={draft} setDraft={setDraft} onConfigSaved={onSaved} />
          )}

          {/* GPT-SoVITS Settings */}
          {draft.ttsEngine === "gpt-sovits" && (
          <div className="rounded-md border border-cyan-400/25 bg-[#0b182a]/80 p-3.5 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-orange-300">GPT-SoVITS v2 연결 정보</span>
              <button
                type="button"
                onClick={handleTest}
                disabled={testing}
                className="px-2.5 py-1 rounded text-[11px] border border-cyan-300/50 bg-cyan-400/15 text-cyan-100 hover:bg-cyan-400/25 flex items-center gap-1 cursor-pointer disabled:opacity-50"
              >
                {testing ? <Loader2 className="w-3 h-3 animate-spin" /> : <Radio className="w-3 h-3" />}
                <span>연결 테스트</span>
              </button>
            </div>

            <div>
              <label htmlFor="sovits-url" className="block text-[11px] text-cyan-200/80 mb-1">
                GPT-SoVITS 주소 *
              </label>
              <input
                id="sovits-url"
                type="url"
                value={draft.gptSovitsUrl}
                onChange={e => setDraft(d => ({ ...d, gptSovitsUrl: e.target.value }))}
                placeholder="http://127.0.0.1:9880 또는 https://터널주소"
                className="w-full !min-h-[38px] px-3 py-1.5 text-xs !bg-[#060e1a] !border-cyan-400/30 !text-cyan-50"
              />
              {isLocalSovitsUrl(draft.gptSovitsUrl) && (
                <p className="text-[11px] text-cyan-200/75 mt-1 leading-relaxed">
                  내 PC 주소는 브라우저에서 직접 연결돼요. Windows에서 최신 RotomLauncher.exe를 켜 둔 상태여야 해요.
                </p>
              )}
            </div>

            <div>
              <label htmlFor="sovits-ref" className="block text-[11px] text-cyan-200/80 mb-1">
                기본 참조 로토무 음성 경로 (ref_audio_path)
              </label>
              <input
                id="sovits-ref"
                type="text"
                value={draft.refAudioPath}
                onChange={e => setDraft(d => ({ ...d, refAudioPath: e.target.value }))}
                placeholder="gpt-sovits/ref/rotom_ko_ref.wav"
                className="w-full !min-h-[38px] px-3 py-1.5 text-xs !bg-[#060e1a] !border-cyan-400/30 !text-cyan-50"
              />
            </div>

            <div>
              <label htmlFor="sovits-prompt" className="block text-[11px] text-cyan-200/80 mb-1">
                기본 참조 대사 (prompt_text · 한국어)
              </label>
              <input
                id="sovits-prompt"
                type="text"
                value={draft.promptText}
                onChange={e => setDraft(d => ({ ...d, promptText: e.target.value }))}
                placeholder="안녕하다로토! 네 컴퓨터에 이식된 로토무 시스템이다로토!"
                className="w-full !min-h-[38px] px-3 py-1.5 text-xs !bg-[#060e1a] !border-cyan-400/30 !text-cyan-50"
              />
            </div>

            {/* Emotion-specific Reference Audio Accordion */}
            <div className="pt-1 border-t border-cyan-400/15">
              <button
                type="button"
                onClick={() => setShowEmotions(v => !v)}
                className="w-full flex items-center justify-between py-1 text-xs text-cyan-200 hover:text-cyan-50 cursor-pointer"
              >
                <span>감정별 참조 음성 자동 전환 (선택 · {Object.keys(draft.emotionRefs).length}/4 설정됨)</span>
                {showEmotions ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
              </button>
              {showEmotions && (
                <div className="mt-2 space-y-2.5">
                  <p className="text-[11px] text-cyan-300/70">
                    로토무 답변 감정에 맞춰 해당 감정 톤의 참조 음성을 자동으로 바꿔 불러요. 비워 둔 감정은 기본 참조 음성을 써요.
                  </p>
                  {EMOTION_SLOTS.map(slot => {
                    const current = draft.emotionRefs[slot.key] ?? { refAudioPath: "", promptText: "" };
                    return (
                      <div key={slot.key} className="rounded border border-cyan-400/20 bg-[#071120]/80 p-2.5 space-y-1.5">
                        <div className="text-[11px] font-semibold text-cyan-100">{slot.label}</div>
                        <input
                          type="text"
                          aria-label={`${slot.label} 참조 음성 경로`}
                          value={current.refAudioPath}
                          onChange={e => updateEmotionRef(slot.key, "refAudioPath", e.target.value)}
                          placeholder={`예시: ${slot.samplePath}`}
                          className="w-full !min-h-[34px] px-2.5 py-1 text-xs !bg-[#050b16] !border-cyan-400/25 !text-cyan-50"
                        />
                        <input
                          type="text"
                          aria-label={`${slot.label} 참조 대사`}
                          value={current.promptText}
                          onChange={e => updateEmotionRef(slot.key, "promptText", e.target.value)}
                          placeholder={`예시: ${slot.samplePrompt}`}
                          className="w-full !min-h-[34px] px-2.5 py-1 text-xs !bg-[#050b16] !border-cyan-400/25 !text-cyan-50"
                        />
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            <div className="flex items-center justify-between gap-3 pt-1">
              <label htmlFor="sovits-speed" className="text-[11px] text-cyan-200/80">
                말하기 속도 ({draft.speedFactor.toFixed(2)}x)
              </label>
              <input
                id="sovits-speed"
                type="range"
                min={0.75}
                max={1.35}
                step={0.02}
                value={draft.speedFactor}
                onChange={e => setDraft(d => ({ ...d, speedFactor: Number(e.target.value) }))}
                className="w-40 accent-cyan-400"
              />
            </div>

            <label className="flex items-center gap-2 text-xs text-cyan-100/90 cursor-pointer pt-1">
              <input
                type="checkbox"
                checked={draft.fallbackToGemini}
                onChange={e => setDraft(d => ({ ...d, fallbackToGemini: e.target.checked }))}
                className="accent-cyan-400"
              />
              <span>GPT-SoVITS가 꺼져 있으면 기본 AI 음성으로 자동 전환</span>
            </label>

            {testResult && (
              <div
                className={`p-2.5 rounded border text-xs flex items-start gap-2 ${
                  testResult.ok
                    ? "border-emerald-400/50 bg-emerald-950/50 text-emerald-100"
                    : "border-amber-400/50 bg-amber-950/50 text-amber-100"
                }`}
              >
                {testResult.ok ? (
                  <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5 text-emerald-300" />
                ) : (
                  <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-amber-300" />
                )}
                <span>{testResult.message}</span>
              </div>
            )}
          </div>
          )}

          {error && (
            <div role="alert" className="p-2.5 rounded border border-rose-400/50 bg-rose-950/60 text-rose-100 text-xs">
              {error}
            </div>
          )}

          {/* Footer actions */}
          <div className="flex justify-end gap-2 pt-1">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 rounded border border-cyan-400/30 text-xs text-cyan-200 hover:bg-cyan-400/10 cursor-pointer"
            >
              취소
            </button>
            <button
              type="submit"
              disabled={saving}
              className="px-4 py-2 rounded bg-gradient-to-b from-[#ff7a2f] to-[#e04810] text-white text-xs font-semibold border border-orange-300/50 hover:brightness-110 disabled:opacity-50 cursor-pointer"
            >
              {saving ? "저장 중..." : "설정 저장"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
