import { useEffect, useRef } from "react";
import { Mic, MicOff, Paperclip, Send, Sliders, Sparkles, Trash2, Volume2, VolumeX } from "lucide-react";
import type { RotomMood, RotomStatus } from "./RotomCore";

export type ChatMessage = {
  id: number | string;
  role: "user" | "assistant";
  content: string;
  mood?: RotomMood;
};

type Props = {
  messages: ChatMessage[];
  input: string;
  onInputChange: (v: string) => void;
  onSend: (text?: string) => void;
  onToggleMic: () => void;
  onUploadAudio: (file: File) => void;
  onToggleVoice: () => void;
  onOpenVoiceConfig: () => void;
  onClear: () => void;
  status: RotomStatus;
  micActive: boolean;
  transcribing: boolean;
  voiceEnabled: boolean;
  sttEngine: "server" | "browser";
  ttsEngine: "elevenlabs" | "gpt-sovits" | "gemini";
  error: string | null;
};

const QUICK_PROMPTS = [
  "내 컴퓨터 상태 좀 봐줘!",
  "집중해서 코딩할 팁 알려줘",
  "로토무 자기소개 해줘",
  "오늘 기분 전환할 아이디어?",
];

export default function RotomConsole({
  messages,
  input,
  onInputChange,
  onSend,
  onToggleMic,
  onUploadAudio,
  onToggleVoice,
  onOpenVoiceConfig,
  onClear,
  status,
  micActive,
  transcribing,
  voiceEnabled,
  sttEngine,
  ttsEngine,
  error,
}: Props) {
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, status]);

  const busy = status === "thinking" || transcribing;

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || busy) return;
    onSend();
  };

  return (
    <aside className="rounded-md border border-cyan-400/30 bg-[#081220]/82 backdrop-blur-md flex flex-col h-[440px] lg:h-[600px] shadow-[inset_0_0_28px_rgba(56,242,255,0.06)] overflow-hidden">
      {/* Header bar */}
      <div className="flex items-center justify-between px-3.5 py-2.5 border-b border-cyan-400/20">
        <div className="flex items-center gap-2">
          <Sparkles className="w-3.5 h-3.5 text-cyan-300" />
          <span
            className="text-[11px] font-semibold tracking-[0.16em] text-cyan-200"
            style={{ fontFamily: "'JetBrains Mono', monospace" }}
          >
            ROTOM CONSOLE
          </span>
        </div>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={onOpenVoiceConfig}
            aria-label="음성 설정"
            title="음성 엔진 설정 (STT / TTS)"
            className={`px-2 py-1 rounded text-[11px] border flex items-center gap-1 cursor-pointer ${
              ttsEngine === "elevenlabs"
                ? "border-violet-400/60 bg-violet-500/15 text-violet-100"
                : ttsEngine === "gpt-sovits"
                ? "border-orange-400/60 bg-orange-500/15 text-orange-100"
                : "border-cyan-400/30 bg-cyan-950/40 text-cyan-200 hover:border-cyan-300"
            }`}
          >
            <Sliders className="w-3 h-3" />
            <span>{ttsEngine === "elevenlabs" ? "Eleven" : ttsEngine === "gpt-sovits" ? "SoVITS" : "엔진"}</span>
          </button>
          <button
            type="button"
            onClick={onToggleVoice}
            aria-label={voiceEnabled ? "로토무 음성 출력 끄기" : "로토무 음성 출력 켜기"}
            title={voiceEnabled ? "음성 출력 켜짐" : "음성 출력 꺼짐"}
            className={`px-2 py-1 rounded text-[11px] border flex items-center gap-1 cursor-pointer ${
              voiceEnabled
                ? "border-cyan-400/50 bg-cyan-400/15 text-cyan-100"
                : "border-cyan-400/20 bg-transparent text-cyan-300/60 hover:text-cyan-100"
            }`}
          >
            {voiceEnabled ? <Volume2 className="w-3.5 h-3.5" /> : <VolumeX className="w-3.5 h-3.5" />}
            <span>음성</span>
          </button>
          {messages.length > 0 && (
            <button
              type="button"
              onClick={onClear}
              aria-label="대화 기록 비우기"
              title="대화 기록 비우기"
              className="p-1.5 rounded border border-cyan-400/20 text-cyan-300/65 hover:text-rose-300 hover:border-rose-400/40 cursor-pointer"
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>

      {/* Message stream */}
      <div
        ref={scrollRef}
        className="flex-1 overflow-y-auto px-3.5 py-3 space-y-2.5 text-[13.5px] leading-[1.65]"
        style={{ wordBreak: "keep-all" }}
      >
        {messages.length === 0 ? (
          <div className="h-full flex flex-col justify-between py-1">
            <div className="rounded border border-cyan-400/25 bg-cyan-950/35 px-3 py-2.5 text-cyan-50/90">
              <div className="text-[11px] font-semibold text-orange-300 mb-1">ROTOM</div>
              안녕하다로토! 네 컴퓨터에 이식된 로토무 시스템이다로토! 마이크나 음성 파일로 말하면 STT→AI→TTS로 바로 답해 줄게로토~
            </div>
            <div>
              <div className="text-[11px] text-cyan-300/75 mb-2">바로 물어보기</div>
              <div className="grid grid-cols-1 gap-1.5">
                {QUICK_PROMPTS.map(prompt => (
                  <button
                    key={prompt}
                    type="button"
                    onClick={() => onSend(prompt)}
                    disabled={busy}
                    className="text-left px-3 py-2 rounded border border-cyan-400/25 bg-[#0c1a2e]/80 hover:bg-cyan-400/15 hover:border-cyan-300/60 text-cyan-100 text-xs cursor-pointer disabled:opacity-50"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
          </div>
        ) : (
          <>
            {messages.map(m => (
              <div
                key={m.id}
                className={`flex flex-col ${m.role === "user" ? "items-end" : "items-start"}`}
              >
                <span className="text-[10px] mb-0.5 px-1 text-cyan-300/65">
                  {m.role === "user" ? "나" : "ROTOM"}
                </span>
                <div
                  className={`max-w-[90%] rounded-md px-3 py-2 border ${
                    m.role === "user"
                      ? "bg-cyan-400/15 border-cyan-300/40 text-cyan-50"
                      : "bg-[#0e1b30]/90 border-orange-400/30 text-[#eef8ff]"
                  }`}
                >
                  {m.content || (
                    <span className="text-cyan-300/75 animate-pulse">생각하고 있다로토...</span>
                  )}
                </div>
              </div>
            ))}
          </>
        )}
      </div>

      {/* Error banner */}
      {error && (
        <div
          role="alert"
          className="mx-3 mb-2 px-3 py-2 rounded border border-rose-400/50 bg-rose-950/60 text-rose-100 text-xs"
          style={{ wordBreak: "keep-all" }}
        >
          {error}
        </div>
      )}

      {/* Input & Voice Controls */}
      <form onSubmit={handleSubmit} className="p-3 border-t border-cyan-400/20 bg-[#060d18]/75">
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={onToggleMic}
            disabled={transcribing}
            aria-label={micActive ? "녹음 중지하고 STT 전송" : "마이크로 말하기"}
            title={
              micActive
                ? "눌러서 녹음 종료 및 STT 변환"
                : sttEngine === "server"
                ? "마이크 녹음 → AI STT 변환"
                : "브라우저 실시간 음성인식"
            }
            className={`shrink-0 w-10 h-10 rounded-md border flex items-center justify-center cursor-pointer disabled:opacity-50 ${
              micActive
                ? "border-emerald-400 bg-emerald-500/25 text-emerald-200 shadow-[0_0_16px_rgba(74,222,128,0.45)] animate-pulse"
                : "border-cyan-400/35 bg-[#0c1a2e] text-cyan-200 hover:border-cyan-300 hover:bg-cyan-400/15"
            }`}
          >
            {micActive ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
          </button>

          {/* Audio file upload for STT -> TTS testing */}
          <input
            ref={fileRef}
            type="file"
            aria-label="음성 파일 업로드"
            accept="audio/*,.wav,.mp3,.webm,.m4a,.ogg"
            className="hidden"
            onChange={e => {
              const file = e.target.files?.[0];
              if (file) onUploadAudio(file);
              e.target.value = "";
            }}
          />
          <button
            type="button"
            onClick={() => fileRef.current?.click()}
            disabled={busy || micActive}
            aria-label="음성 파일 올려서 STT 실행"
            title="음성 파일(.wav/.mp3)로 STT→TTS 실행"
            className="shrink-0 w-10 h-10 rounded-md border border-cyan-400/30 bg-[#0c1a2e] text-cyan-200/85 hover:border-cyan-300 hover:bg-cyan-400/15 flex items-center justify-center cursor-pointer disabled:opacity-40"
          >
            <Paperclip className="w-4 h-4" />
          </button>

          <label htmlFor="rotom-input" className="sr-only">
            로토무에게 보낼 메시지
          </label>
          <input
            id="rotom-input"
            type="text"
            value={input}
            onChange={e => onInputChange(e.target.value)}
            placeholder={
              transcribing
                ? "음성을 글자로 바꾸는 중..."
                : micActive
                ? "녹음 중... 다시 누르면 전송"
                : "로토무에게 말 걸기..."
            }
            disabled={busy}
            className="flex-1 min-w-0 !min-h-[40px] px-3 py-2 rounded-md !bg-[#0c1a2e] !border-cyan-400/30 !text-cyan-50 placeholder:!text-cyan-300/45 text-sm focus-visible:!border-cyan-300"
          />

          <button
            type="submit"
            disabled={busy || !input.trim()}
            aria-label="메시지 보내기"
            className="shrink-0 w-10 h-10 rounded-md bg-gradient-to-b from-[#ff7a2f] to-[#e04810] text-white border border-orange-300/50 flex items-center justify-center hover:brightness-110 disabled:opacity-40 cursor-pointer"
          >
            <Send className="w-4 h-4" />
          </button>
        </div>
        <div className="mt-1.5 flex items-center justify-between text-[10px] text-cyan-300/55">
          <span>AI가 답해요. 틀릴 수 있어요.</span>
          {transcribing ? (
            <span className="text-cyan-300">AI STT 변환 중...</span>
          ) : micActive ? (
            <span className="text-emerald-300">녹음 중 · 다시 누르면 전송</span>
          ) : null}
        </div>
      </form>
    </aside>
  );
}
