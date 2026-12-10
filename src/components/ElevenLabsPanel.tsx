import { useCallback, useEffect, useRef, useState } from "react";
import { AlertCircle, CheckCircle2, Copy, KeyRound, Loader2, Radio, RefreshCw, Wand2 } from "lucide-react";
import type { VoiceConfig } from "./VoiceConfigModal";

type ElevenVoice = { voiceId: string; name: string; category: string };

type Props = {
  draft: VoiceConfig;
  setDraft: React.Dispatch<React.SetStateAction<VoiceConfig>>;
  onConfigSaved: (next: VoiceConfig) => void;
};

const MODEL_OPTIONS = [
  { id: "eleven_flash_v2_5", label: "Flash v2.5 · 빠른 응답 (추천)" },
  { id: "eleven_multilingual_v2", label: "Multilingual v2 · 자연스러운 억양" },
  { id: "eleven_v3", label: "v3 · 감정 표현 강함 (느림)" },
];

const CLONE_FILES = [
  "rotom_ko_ref.wav",
  "rotom_ko_happy.wav",
  "rotom_ko_playful.wav",
  "rotom_ko_curious.wav",
  "rotom_ko_alert.wav",
];

const CATEGORY_LABEL: Record<string, string> = {
  cloned: "복제",
  generated: "생성",
  professional: "전문",
  premade: "기본",
};

export default function ElevenLabsPanel({ draft, setDraft, onConfigSaved }: Props) {
  const [ready, setReady] = useState<boolean | null>(null);
  const [voices, setVoices] = useState<ElevenVoice[]>([]);
  const [cloneName, setCloneName] = useState("ROTOM 로토무 (한국어)");
  const [loading, setLoading] = useState(false);
  const [cloning, setCloning] = useState(false);
  const [testing, setTesting] = useState(false);
  const [notice, setNotice] = useState<{ ok: boolean; message: string } | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  const loadVoices = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch("/api/rotom/elevenlabs/voices");
      const data = (await res.json()) as { ready?: boolean; voices?: ElevenVoice[]; cloneName?: string; error?: string };
      setReady(Boolean(data.ready));
      setVoices(data.voices ?? []);
      if (data.cloneName) setCloneName(data.cloneName);
      if (data.error) setNotice({ ok: false, message: data.error });
    } catch {
      setNotice({ ok: false, message: "ElevenLabs 목소리 목록을 불러오지 못했어요." });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadVoices();
    return () => {
      audioRef.current?.pause();
    };
  }, [loadVoices]);

  const hasRotomClone = voices.some(v => v.name === cloneName);

  const handleClone = async () => {
    setCloning(true);
    setNotice(null);
    try {
      const form = new FormData();
      for (const name of CLONE_FILES) {
        const res = await fetch(`/rotom-voice/${name}`);
        if (!res.ok) throw new Error("ref");
        form.append("files", new File([await res.blob()], name, { type: "audio/wav" }));
      }
      const res = await fetch("/api/rotom/elevenlabs/clone", { method: "POST", body: form });
      const data = (await res.json()) as { ok?: boolean; config?: VoiceConfig; message?: string; error?: string };
      if (!res.ok || !data.config) {
        setNotice({ ok: false, message: data.error || "목소리 복제를 완료하지 못했어요." });
        return;
      }
      const saved = data.config;
      setDraft(d => ({
        ...d,
        ttsEngine: "elevenlabs",
        elevenVoiceId: saved.elevenVoiceId,
        elevenVoiceName: saved.elevenVoiceName,
      }));
      onConfigSaved(saved);
      setNotice({ ok: true, message: data.message || "로토무 목소리를 만들었어요." });
      loadVoices();
    } catch {
      setNotice({ ok: false, message: "로토무 참조 음성을 보내지 못했어요. 다시 시도해 주세요." });
    } finally {
      setCloning(false);
    }
  };

  const handleTest = async () => {
    setTesting(true);
    setNotice(null);
    try {
      const res = await fetch("/api/rotom/tts/test", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ ...draft, ttsEngine: "elevenlabs" }),
      });
      const data = (await res.json()) as {
        ok?: boolean;
        message?: string;
        audioBase64?: string;
        voiceId?: string;
        voiceName?: string;
      };
      setNotice({ ok: Boolean(data.ok), message: data.message || "응답을 확인하지 못했어요." });
      if (data.ok && data.voiceId && !draft.elevenVoiceId) {
        setDraft(d => ({ ...d, elevenVoiceId: data.voiceId ?? "", elevenVoiceName: data.voiceName ?? "" }));
      }
      if (data.audioBase64) {
        audioRef.current?.pause();
        const audio = new Audio(`data:audio/mpeg;base64,${data.audioBase64}`);
        audioRef.current = audio;
        audio.play().catch(() => undefined);
      }
    } catch {
      setNotice({ ok: false, message: "연결 테스트 요청 중 오류가 발생했어요." });
    } finally {
      setTesting(false);
    }
  };

  if (ready === false) {
    return (
      <div className="rounded-md border border-violet-400/40 bg-violet-500/10 p-3.5 space-y-2">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-violet-200">
          <KeyRound className="w-3.5 h-3.5" />
          <span>ElevenLabs 키를 기다리는 중</span>
        </div>
        <p className="text-[11px] text-violet-100/80 leading-relaxed">
          키가 들어오면 이 자리에서 로토무 목소리 복제·선택·테스트를 할 수 있어요. 키는 설정 &gt; 환경 변수의
          ELEVENLABS_API_KEY에 넣으면 돼요. 그 전까지는 기본 AI 음성으로 대신 말해요.
        </p>
        <button
          type="button"
          onClick={loadVoices}
          className="px-2.5 py-1 rounded text-[11px] border border-violet-300/50 bg-violet-400/15 text-violet-100 hover:bg-violet-400/25 flex items-center gap-1 cursor-pointer"
        >
          {loading ? <Loader2 className="w-3 h-3 animate-spin" /> : <RefreshCw className="w-3 h-3" />}
          <span>다시 확인</span>
        </button>
      </div>
    );
  }

  return (
    <div className="rounded-md border border-violet-400/40 bg-[#120e2a]/80 p-3.5 space-y-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold text-violet-200">ElevenLabs 로토무 목소리</span>
        <button
          type="button"
          onClick={handleTest}
          disabled={testing || ready === null}
          className="px-2.5 py-1 rounded text-[11px] border border-violet-300/50 bg-violet-400/15 text-violet-100 hover:bg-violet-400/25 flex items-center gap-1 cursor-pointer disabled:opacity-50"
        >
          {testing ? <Loader2 className="w-3 h-3 animate-spin" /> : <Radio className="w-3 h-3" />}
          <span>들어 보기</span>
        </button>
      </div>

      <div className="rounded border border-violet-300/25 bg-[#0b0820]/70 p-2.5 flex items-center justify-between gap-3">
        <div className="min-w-0">
          <div className="text-[11px] font-semibold text-violet-100">
            {hasRotomClone ? "로토무 목소리가 이미 복제돼 있어요" : "고정 로토무 음성으로 목소리 만들기"}
          </div>
          <p className="text-[11px] text-violet-100/70 mt-0.5 leading-relaxed">
            앱에 들어 있는 한국어 로토무 클립 5개를 보내 ElevenLabs에 복제해요. Starter 이상 요금제가 필요해요.
          </p>
        </div>
        <button
          type="button"
          onClick={handleClone}
          disabled={cloning || ready === null}
          className="shrink-0 px-3 py-1.5 rounded border border-violet-300/60 bg-violet-500/25 hover:bg-violet-500/40 text-violet-50 text-xs flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
        >
          {cloning ? <Loader2 className="w-3 h-3 animate-spin" /> : hasRotomClone ? <Copy className="w-3 h-3" /> : <Wand2 className="w-3 h-3" />}
          <span>{cloning ? "복제 중..." : hasRotomClone ? "다시 복제" : "복제하기"}</span>
        </button>
      </div>

      <div>
        <div className="flex items-center justify-between mb-1">
          <label htmlFor="eleven-voice" className="block text-[11px] text-violet-100/80">
            사용할 목소리
          </label>
          <button
            type="button"
            onClick={loadVoices}
            aria-label="목소리 목록 새로고침"
            className="p-1 rounded text-violet-200/70 hover:text-violet-50 hover:bg-violet-400/10 cursor-pointer"
          >
            <RefreshCw className={`w-3 h-3 ${loading ? "animate-spin" : ""}`} />
          </button>
        </div>
        <select
          id="eleven-voice"
          value={draft.elevenVoiceId}
          onChange={e => {
            const v = voices.find(x => x.voiceId === e.target.value);
            setDraft(d => ({ ...d, elevenVoiceId: e.target.value, elevenVoiceName: v?.name ?? "" }));
          }}
          className="w-full !min-h-[38px] px-3 py-1.5 text-xs !bg-[#0b0820] !border-violet-400/30 !text-violet-50"
        >
          <option value="">자동 선택 (복제한 로토무 목소리 우선)</option>
          {draft.elevenVoiceId && !voices.some(v => v.voiceId === draft.elevenVoiceId) && (
            <option value={draft.elevenVoiceId}>{draft.elevenVoiceName || "저장된 목소리"}</option>
          )}
          {voices.map(v => (
            <option key={v.voiceId} value={v.voiceId}>
              {v.name}
              {CATEGORY_LABEL[v.category] ? ` · ${CATEGORY_LABEL[v.category]}` : ""}
            </option>
          ))}
        </select>
      </div>

      <div>
        <label htmlFor="eleven-model" className="block text-[11px] text-violet-100/80 mb-1">
          음성 모델
        </label>
        <select
          id="eleven-model"
          value={draft.elevenModel}
          onChange={e => setDraft(d => ({ ...d, elevenModel: e.target.value }))}
          className="w-full !min-h-[38px] px-3 py-1.5 text-xs !bg-[#0b0820] !border-violet-400/30 !text-violet-50"
        >
          {MODEL_OPTIONS.map(m => (
            <option key={m.id} value={m.id}>
              {m.label}
            </option>
          ))}
        </select>
      </div>

      <div className="flex items-center justify-between gap-3">
        <label htmlFor="eleven-speed" className="text-[11px] text-violet-100/80">
          말하기 속도 ({Math.min(1.2, Math.max(0.7, draft.speedFactor)).toFixed(2)}x)
        </label>
        <input
          id="eleven-speed"
          type="range"
          min={0.7}
          max={1.2}
          step={0.02}
          value={Math.min(1.2, Math.max(0.7, draft.speedFactor))}
          onChange={e => setDraft(d => ({ ...d, speedFactor: Number(e.target.value) }))}
          className="w-40 accent-violet-400"
        />
      </div>

      <label className="flex items-center gap-2 text-xs text-violet-100/90 cursor-pointer">
        <input
          type="checkbox"
          checked={draft.fallbackToGemini}
          onChange={e => setDraft(d => ({ ...d, fallbackToGemini: e.target.checked }))}
          className="accent-violet-400"
        />
        <span>ElevenLabs가 실패하면 기본 AI 음성으로 자동 전환</span>
      </label>

      {notice && (
        <div
          role="status"
          className={`p-2.5 rounded border text-xs flex items-start gap-2 ${
            notice.ok
              ? "border-emerald-400/50 bg-emerald-950/50 text-emerald-100"
              : "border-amber-400/50 bg-amber-950/50 text-amber-100"
          }`}
        >
          {notice.ok ? (
            <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5 text-emerald-300" />
          ) : (
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-amber-300" />
          )}
          <span>{notice.message}</span>
        </div>
      )}
    </div>
  );
}
