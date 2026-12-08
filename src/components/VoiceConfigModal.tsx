import { useState } from "react";
import { CheckCircle2, Loader2, Radio, Sliders, X, AlertCircle } from "lucide-react";

export type VoiceConfig = {
  sttEngine: "server" | "browser";
  ttsEngine: "gpt-sovits" | "gemini";
  gptSovitsUrl: string;
  refAudioPath: string;
  promptText: string;
  speedFactor: number;
  fallbackToGemini: boolean;
};

type Props = {
  config: VoiceConfig;
  onClose: () => void;
  onSaved: (next: VoiceConfig) => void;
};

export default function VoiceConfigModal({ config, onClose, onSaved }: Props) {
  const [draft, setDraft] = useState<VoiceConfig>(config);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<{ ok: boolean; message: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleTest = async () => {
    setTesting(true);
    setTestResult(null);
    setError(null);
    try {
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
      <div className="w-full max-w-lg rounded-lg border border-cyan-400/40 bg-[#081220] text-[#e6f4fa] shadow-[0_20px_60px_rgba(0,0,0,0.75)] overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-cyan-400/20">
          <div className="flex items-center gap-2">
            <Sliders className="w-4 h-4 text-cyan-300" />
            <h2 id="voice-config-title" className="text-sm font-semibold text-cyan-100">
              음성 파이프라인 설정 (STT → GPT-SoVITS TTS)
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
          {/* STT Mode */}
          <div>
            <label className="block text-xs font-semibold text-cyan-200 mb-2">1. 음성 인식 (STT)</label>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setDraft(d => ({ ...d, sttEngine: "server" }))}
                className={`text-left p-3 rounded border cursor-pointer ${
                  draft.sttEngine === "server"
                    ? "border-cyan-300 bg-cyan-400/15 text-cyan-50"
                    : "border-cyan-400/20 bg-[#0c1a2e]/70 text-cyan-200/75"
                }`}
              >
                <div className="text-xs font-semibold">AI 고정밀 STT (추천)</div>
                <div className="text-[11px] text-cyan-200/70 mt-0.5">마이크 녹음·오디오 파일을 한국어 AI로 정확히 변환</div>
              </button>
              <button
                type="button"
                onClick={() => setDraft(d => ({ ...d, sttEngine: "browser" }))}
                className={`text-left p-3 rounded border cursor-pointer ${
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
            <label className="block text-xs font-semibold text-cyan-200 mb-2">2. 로토무 음성 합성 (TTS)</label>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setDraft(d => ({ ...d, ttsEngine: "gpt-sovits" }))}
                className={`text-left p-3 rounded border cursor-pointer ${
                  draft.ttsEngine === "gpt-sovits"
                    ? "border-orange-400 bg-orange-500/15 text-orange-50"
                    : "border-cyan-400/20 bg-[#0c1a2e]/70 text-cyan-200/75"
                }`}
              >
                <div className="text-xs font-semibold">GPT-SoVITS (한국어 로토무)</div>
                <div className="text-[11px] text-cyan-200/70 mt-0.5">직접 학습한 한국어 로토무 목소리 서버 연동</div>
              </button>
              <button
                type="button"
                onClick={() => setDraft(d => ({ ...d, ttsEngine: "gemini" }))}
                className={`text-left p-3 rounded border cursor-pointer ${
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

          {/* GPT-SoVITS Settings */}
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
            </div>

            <div>
              <label htmlFor="sovits-ref" className="block text-[11px] text-cyan-200/80 mb-1">
                참조 로토무 음성 경로 (ref_audio_path)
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
                참조 음성 대사 (prompt_text · 한국어)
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

            <div className="flex items-center justify-between gap-3">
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

            <p className="text-[11px] text-cyan-300/70 leading-relaxed">
              한국어 로토무 목소리 학습은 GPU가 있는 내 PC에서 저장소의 <code className="text-cyan-200">gpt-sovits/</code> 안내와 스크립트로 진행한 뒤, 실행된 주소를 위에 입력하면 바로 연동돼요.
            </p>
          </div>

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
