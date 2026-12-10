import { useCallback, useEffect, useRef, useState } from "react";
import { Activity, Grid2X2, Image as ImageIcon, Sliders, Smile } from "lucide-react";
import HudBackdrop from "../components/HudBackdrop";
import RotomConsole, { type ChatMessage } from "../components/RotomConsole";
import RotomCore, { type RotomMood, type RotomStatus } from "../components/RotomCore";
import TelemetryPanel, { type TelemetrySnapshot } from "../components/TelemetryPanel";
import VoiceConfigModal, { type VoiceConfig } from "../components/VoiceConfigModal";
import VoicePipelineBar, { type PipelineMetrics, type PipelineStage } from "../components/VoicePipelineBar";
import { callLocalGptSovits, isLocalSovitsUrl } from "../lib/localSovits";

type SpeechRecCtor = new () => {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((e: { results: ArrayLike<{ isFinal?: boolean; 0: { transcript: string } }> }) => void) | null;
  onerror: ((e: { error?: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
};

const MOOD_PRESETS: Array<{ mood: RotomMood; label: string; line: string }> = [
  { mood: "happy", label: "신남", line: "기분 최고다로토! 뭐든 시켜 보라로토~" },
  { mood: "curious", label: "집중", line: "듣고 있다로토... 무엇이 궁금한가로토?" },
  { mood: "playful", label: "장난", line: "히히, 내 전기 장난 한 번 볼래로토?" },
  { mood: "alert", label: "충격", line: "찌릿! 지금 CPU가 깜짝 놀랐다로토!!" },
];

const POKE_LINES = [
  "찌릿! 간지럽다로토!",
  "로토무 코어에 전기 충전 완료로토!",
  "부른 거냐로토? 언제든 준비돼 있다로토!",
  "오옷, 화면 터치 감지됐다로토!",
];

const DEFAULT_VOICE_CONFIG: VoiceConfig = {
  personaStyle: "classic",
  sttEngine: "server",
  ttsEngine: "elevenlabs",
  gptSovitsUrl: "http://127.0.0.1:9880",
  refAudioPath: "gpt-sovits/ref/rotom_ko_ref.wav",
  promptText: "자, 얘들아, 이번 포켓 문제는 바로 내가 낼 거다로토! 오늘 이야기에서 나랑 싸우는 상대는 누굴까로토?",
  speedFactor: 1.05,
  fallbackToGemini: true,
  emotionRefs: {
    happy: {
      refAudioPath: "gpt-sovits/ref/rotom_ko_happy.wav",
      promptText: "자, 얘들아, 이번 포켓 문제는 바로 내가 낼 거다로토!",
    },
    curious: {
      refAudioPath: "gpt-sovits/ref/rotom_ko_curious.wav",
      promptText: "오늘 이야기에서 나랑 싸우는 상대는 누굴까로토?",
    },
    playful: {
      refAudioPath: "gpt-sovits/ref/rotom_ko_playful.wav",
      promptText: "지우, 키아웨, 나몰빼미, 피카츄. 정답은 마지막에 알려 줄게로토!",
    },
    alert: {
      refAudioPath: "gpt-sovits/ref/rotom_ko_alert.wav",
      promptText: "난 잘못한 거 없다로토! 두 번째 시즌 제6화, 인어 목걸이 사건에선",
    },
  },
  elevenVoiceId: "",
  elevenVoiceName: "",
  elevenModel: "eleven_flash_v2_5",
};

export default function Home() {
  const [now, setNow] = useState(() => new Date());
  const [theme, setTheme] = useState<"pixel" | "grid">("pixel");
  const [showMobileHud, setShowMobileHud] = useState(false);
  const [showVoiceModal, setShowVoiceModal] = useState(false);

  const [status, setStatus] = useState<RotomStatus>("listening");
  const [micActive, setMicActive] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [mood, setMood] = useState<RotomMood>("idle");
  const [subtitle, setSubtitle] = useState("듣고 있다로토...");
  const [audioLevel, setAudioLevel] = useState(0);

  const [pipelineStage, setPipelineStage] = useState<PipelineStage>("idle");
  const [pipelineMetrics, setPipelineMetrics] = useState<PipelineMetrics>({
    sttMs: null,
    llmMs: null,
    ttsMs: null,
    ttsUsed: null,
  });

  const [voiceConfig, setVoiceConfig] = useState<VoiceConfig>(DEFAULT_VOICE_CONFIG);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [voiceEnabled, setVoiceEnabled] = useState(true);
  const [neuralCore, setNeuralCore] = useState("GPT-6 · LUNA");

  const [telemetry, setTelemetry] = useState<TelemetrySnapshot>({
    cpu: 24,
    memory: 46,
    gpu: 31,
    vram: 2.8,
    temp: 55,
    disk: 69,
    netDown: 42.4,
    netUp: 8.6,
    cpuHistory: [18, 22, 20, 26, 24, 30, 27, 25, 23, 24, 28, 24],
    netHistory: [12, 16, 14, 22, 18, 28, 15, 24, 19, 26, 20, 22],
  });

  const statusRef = useRef<RotomStatus>(status);
  statusRef.current = status;

  const recRef = useRef<InstanceType<SpeechRecCtor> | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const recordedChunksRef = useRef<Blob[]>([]);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const micStreamRef = useRef<MediaStream | null>(null);
  const meterRafRef = useRef<number>(0);

  const speechCtor: SpeechRecCtor | undefined =
    typeof window !== "undefined"
      ? ((window as unknown as { SpeechRecognition?: SpeechRecCtor; webkitSpeechRecognition?: SpeechRecCtor })
          .SpeechRecognition ??
          (window as unknown as { webkitSpeechRecognition?: SpeechRecCtor }).webkitSpeechRecognition)
      : undefined;

  // Clock + realistic live telemetry tick reacting to Rotom's state
  useEffect(() => {
    const id = window.setInterval(() => {
      setNow(new Date());
      setTelemetry(prev => {
        const st = statusRef.current;
        const cpuTarget = st === "thinking" ? 68 : st === "speaking" ? 48 : st === "listening" ? 32 : 22;
        const gpuTarget = st === "thinking" ? 62 : st === "speaking" ? 56 : 30;
        const jitter = () => (Math.random() - 0.5) * 8;
        const nextCpu = Math.round(Math.min(96, Math.max(12, prev.cpu * 0.55 + cpuTarget * 0.45 + jitter())));
        const nextGpu = Math.round(Math.min(94, Math.max(14, prev.gpu * 0.6 + gpuTarget * 0.4 + jitter())));
        const nextMem = Math.round(Math.min(82, Math.max(38, prev.memory + (Math.random() - 0.5) * 2)));
        const nextNet = Math.max(4, Math.min(92, (st === "thinking" ? 55 : 22) + (Math.random() - 0.4) * 24));
        return {
          ...prev,
          cpu: nextCpu,
          memory: nextMem,
          gpu: nextGpu,
          vram: Number(Math.min(7.2, Math.max(2.2, 2.6 + nextGpu * 0.025)).toFixed(1)),
          temp: Math.round(48 + nextGpu * 0.28),
          netDown: Number((nextNet * 1.4).toFixed(1)),
          netUp: Number((nextNet * 0.32).toFixed(1)),
          cpuHistory: [...prev.cpuHistory.slice(1), nextCpu],
          netHistory: [...prev.netHistory.slice(1), Math.round(nextNet)],
        };
      });
    }, 1000);
    return () => clearInterval(id);
  }, []);

  // Load initial status, voice config, and saved conversation
  useEffect(() => {
    let active = true;
    fetch("/api/rotom/status")
      .then(r => (r.ok ? r.json() : null))
      .then((d: { neuralCore?: string } | null) => {
        if (!active || !d) return;
        if (d.neuralCore) setNeuralCore(d.neuralCore);
      })
      .catch(() => {});

    fetch("/api/rotom/voice-config")
      .then(r => (r.ok ? r.json() : null))
      .then((d: { config?: VoiceConfig } | null) => {
        if (!active || !d?.config) return;
        setVoiceConfig(d.config);
      })
      .catch(() => {});

    fetch("/api/rotom/messages")
      .then(r => (r.ok ? r.json() : null))
      .then((d: { messages?: ChatMessage[] } | null) => {
        if (!active || !d?.messages) return;
        setMessages(d.messages);
        const lastBot = [...d.messages].reverse().find(m => m.role === "assistant");
        if (lastBot) {
          setSubtitle(lastBot.content);
          if (lastBot.mood) setMood(lastBot.mood);
          setStatus("idle");
        }
      })
      .catch(() => {});

    return () => {
      active = false;
    };
  }, []);

  const stopMeter = useCallback(() => {
    cancelAnimationFrame(meterRafRef.current);
    setAudioLevel(0);
    if (micStreamRef.current) {
      micStreamRef.current.getTracks().forEach(t => t.stop());
      micStreamRef.current = null;
    }
  }, []);

  const stopAudioPlayback = useCallback(() => {
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current = null;
    }
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    cancelAnimationFrame(meterRafRef.current);
    setAudioLevel(0);
  }, []);

  const speakBrowserFallback = useCallback((text: string) => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) {
      setStatus("idle");
      setPipelineStage("idle");
      return;
    }
    window.speechSynthesis.cancel();
    const utt = new SpeechSynthesisUtterance(text);
    utt.lang = "ko-KR";
    utt.pitch = 1.25;
    utt.rate = 1.08;
    let fakeRaf = 0;
    const pulse = () => {
      setAudioLevel(0.35 + Math.random() * 0.45);
      fakeRaf = requestAnimationFrame(pulse);
    };
    utt.onstart = () => {
      setStatus("speaking");
      setPipelineStage("tts");
      setPipelineMetrics(prev => ({ ...prev, ttsUsed: "browser" }));
      fakeRaf = requestAnimationFrame(pulse);
    };
    utt.onend = () => {
      cancelAnimationFrame(fakeRaf);
      setAudioLevel(0);
      setStatus("idle");
      setPipelineStage("idle");
    };
    utt.onerror = () => {
      cancelAnimationFrame(fakeRaf);
      setAudioLevel(0);
      setStatus("idle");
      setPipelineStage("idle");
    };
    window.speechSynthesis.speak(utt);
  }, []);

  const speakReply = useCallback(
    async (text: string, replyMood: RotomMood = "happy") => {
      if (!voiceEnabled || !text.trim()) {
        setStatus("idle");
        setPipelineStage("idle");
        return;
      }
      stopAudioPlayback();
      setStatus("speaking");
      setPipelineStage("tts");
      const ttsStart = performance.now();
      try {
        let blob: Blob | null = null;
        let usedEngine: PipelineMetrics["ttsUsed"] = voiceConfig.ttsEngine;
        let localSovitsFailed = false;

        // 내 PC 로컬 GPT-SoVITS(127.0.0.1 / localhost)는 브라우저에서 직접 연결 (클라우드에서 127.0.0.1 접근 불가 해결)
        if (voiceConfig.ttsEngine === "gpt-sovits" && isLocalSovitsUrl(voiceConfig.gptSovitsUrl)) {
          try {
            blob = await callLocalGptSovits(voiceConfig, text, replyMood, 25000);
            usedEngine = "gpt-sovits";
          } catch {
            localSovitsFailed = true;
            if (!voiceConfig.fallbackToGemini) {
              speakBrowserFallback(text);
              return;
            }
          }
        }

        if (!blob) {
          const res = await fetch("/api/rotom/tts", {
            method: "POST",
            headers: { "content-type": "application/json" },
            body: JSON.stringify({
              text: text.slice(0, 450),
              mood: replyMood,
              forceGemini: localSovitsFailed,
            }),
          });
          if (!res.ok) {
            speakBrowserFallback(text);
            return;
          }
          const usedHeader = res.headers.get("x-rotom-tts-engine") as PipelineMetrics["ttsUsed"] | null;
          usedEngine = usedHeader || (localSovitsFailed ? "gemini-fallback" : usedEngine);
          blob = await res.blob();
        }

        const ttsElapsed = Math.round(performance.now() - ttsStart);
        setPipelineMetrics(prev => ({
          ...prev,
          ttsMs: ttsElapsed,
          ttsUsed: usedEngine,
        }));

        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        audioRef.current = audio;

        const Ctx =
          window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
        if (Ctx) {
          if (!audioCtxRef.current) audioCtxRef.current = new Ctx();
          const ctx = audioCtxRef.current;
          if (ctx.state === "suspended") await ctx.resume();
          const src = ctx.createMediaElementSource(audio);
          const analyser = ctx.createAnalyser();
          analyser.fftSize = 128;
          src.connect(analyser);
          analyser.connect(ctx.destination);
          const buf = new Uint8Array(analyser.frequencyBinCount);
          const tick = () => {
            if (!audioRef.current || audioRef.current.paused) return;
            analyser.getByteFrequencyData(buf);
            let sum = 0;
            for (let i = 0; i < buf.length; i++) sum += buf[i];
            setAudioLevel(Math.min(1, sum / (buf.length * 110)));
            meterRafRef.current = requestAnimationFrame(tick);
          };
          audio.onplay = () => {
            meterRafRef.current = requestAnimationFrame(tick);
          };
        }

        audio.onended = () => {
          URL.revokeObjectURL(url);
          cancelAnimationFrame(meterRafRef.current);
          setAudioLevel(0);
          setStatus("idle");
          setPipelineStage("idle");
        };
        audio.onerror = () => {
          URL.revokeObjectURL(url);
          speakBrowserFallback(text);
        };
        await audio.play().catch(() => {
          URL.revokeObjectURL(url);
          speakBrowserFallback(text);
        });
      } catch {
        speakBrowserFallback(text);
      }
    },
    [voiceEnabled, voiceConfig.ttsEngine, stopAudioPlayback, speakBrowserFallback]
  );

  const sendMessage = useCallback(
    async (overrideText?: string, sttDurationMs?: number | null) => {
      const text = (overrideText ?? input).trim();
      if (!text) return;

      stopAudioPlayback();
      setError(null);
      if (!overrideText) setInput("");

      const userMsg: ChatMessage = { id: `u-${Date.now()}`, role: "user", content: text };
      const botId = `a-${Date.now()}`;
      setMessages(prev => [...prev, userMsg, { id: botId, role: "assistant", content: "" }]);
      setStatus("thinking");
      setPipelineStage("llm");
      setPipelineMetrics({
        sttMs: sttDurationMs ?? null,
        llmMs: null,
        ttsMs: null,
        ttsUsed: null,
      });
      setMood("thinking");
      setSubtitle("신경망 분석 중이다로토...");

      const llmStart = performance.now();
      try {
        const res = await fetch("/api/rotom/chat", {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ message: text }),
        });

        if (!res.ok || !res.body) {
          const data = (await res.json().catch(() => ({}))) as { error?: string };
          throw new Error(
            data.error || "AI 요청을 완료하지 못했어요. 다시 시도해 주세요. 계속되면 앱 관리자에게 알려 주세요."
          );
        }

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        let assembled = "";
        let replyMood: RotomMood = "happy";

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const frames = buffer.split("\n\n");
          buffer = frames.pop() ?? "";
          for (const frame of frames) {
            const line = frame.trim();
            if (!line.startsWith("data:")) continue;
            const raw = line.slice(5).trim();
            if (!raw) continue;
            try {
              const evt = JSON.parse(raw) as { mood?: RotomMood; delta?: string; done?: boolean; error?: string };
              if (evt.error) throw new Error(evt.error);
              if (evt.mood) {
                replyMood = evt.mood;
                setMood(evt.mood);
              }
              if (evt.delta) {
                assembled += evt.delta;
                setSubtitle(assembled);
                setMessages(prev => prev.map(m => (m.id === botId ? { ...m, content: assembled } : m)));
              }
            } catch (e) {
              if (e instanceof Error && e.message.includes("연결")) throw e;
            }
          }
        }

        const llmElapsed = Math.round(performance.now() - llmStart);
        setPipelineMetrics(prev => ({ ...prev, llmMs: llmElapsed }));

        if (assembled.trim()) {
          await speakReply(assembled.trim(), replyMood);
        } else {
          setStatus("idle");
          setPipelineStage("idle");
        }
      } catch (err) {
        const msg =
          err instanceof Error
            ? err.message
            : "AI 요청을 완료하지 못했어요. 다시 시도해 주세요. 계속되면 앱 관리자에게 알려 주세요.";
        setError(msg);
        setInput(text);
        setMessages(prev => prev.filter(m => m.id !== botId && m.id !== userMsg.id));
        setMood("alert");
        setStatus("idle");
        setPipelineStage("idle");
        setSubtitle("통신에 잠깐 노이즈가 끼었다로토...");
      }
    },
    [input, stopAudioPlayback, speakReply]
  );

  // Send recorded/uploaded audio file to Server STT -> LLM -> TTS
  const transcribeAndSend = useCallback(
    async (audioBlob: Blob, filename: string) => {
      setTranscribing(true);
      setPipelineStage("stt");
      setStatus("thinking");
      setMood("curious");
      setSubtitle("음성 신호를 텍스트로 변환 중이다로토...");
      setError(null);

      const sttStart = performance.now();
      try {
        const fd = new FormData();
        fd.append("audio", audioBlob, filename);
        const res = await fetch("/api/rotom/stt", { method: "POST", body: fd });
        const data = (await res.json().catch(() => ({}))) as { text?: string; latencyMs?: number; error?: string };
        if (!res.ok) {
          throw new Error(data.error || "음성 인식에 실패했어요. 다시 시도해 주세요.");
        }
        const transcript = (data.text ?? "").trim();
        const elapsed = data.latencyMs ?? Math.round(performance.now() - sttStart);
        if (!transcript) {
          setError("음성에서 말을 찾지 못했어요. 조금 더 크게 말해 주세요.");
          setStatus("idle");
          setPipelineStage("idle");
          setSubtitle("목소리가 잘 안 들렸다로토...");
          return;
        }
        setSubtitle(`"${transcript}"`);
        setTranscribing(false);
        await sendMessage(transcript, elapsed);
      } catch (err) {
        setError(err instanceof Error ? err.message : "음성 인식 중 오류가 발생했어요.");
        setStatus("idle");
        setPipelineStage("idle");
        setSubtitle("음성 분석에 잠깐 문제가 생겼다로토...");
      } finally {
        setTranscribing(false);
      }
    },
    [sendMessage]
  );

  const startAudioMeter = useCallback(async (stream: MediaStream) => {
    const Ctx =
      window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!Ctx) return;
    if (!audioCtxRef.current) audioCtxRef.current = new Ctx();
    const ctx = audioCtxRef.current;
    if (ctx.state === "suspended") await ctx.resume();
    const src = ctx.createMediaStreamSource(stream);
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 128;
    src.connect(analyser);
    const buf = new Uint8Array(analyser.frequencyBinCount);
    const tick = () => {
      if (!micStreamRef.current) return;
      analyser.getByteFrequencyData(buf);
      let sum = 0;
      for (let i = 0; i < buf.length; i++) sum += buf[i];
      setAudioLevel(Math.min(1, sum / (buf.length * 80)));
      meterRafRef.current = requestAnimationFrame(tick);
    };
    meterRafRef.current = requestAnimationFrame(tick);
  }, []);

  const toggleMic = useCallback(async () => {
    // 1. Stop active recording / recognition
    if (micActive) {
      if (recorderRef.current && recorderRef.current.state !== "inactive") {
        recorderRef.current.stop();
        return;
      }
      if (recRef.current) {
        recRef.current.stop();
        recRef.current = null;
      }
      stopMeter();
      setMicActive(false);
      setStatus("idle");
      setPipelineStage("idle");
      setSubtitle("대기 중이다로토~");
      return;
    }

    stopAudioPlayback();
    setError(null);

    // 2. High-precision Server STT (MediaRecorder -> /api/rotom/stt -> LLM -> TTS)
    if (voiceConfig.sttEngine === "server") {
      if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
        setError("이 브라우저에서는 마이크 녹음을 지원하지 않아요. 음성 파일 첨부나 브라우저 음성인식을 이용해 주세요.");
        return;
      }
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        micStreamRef.current = stream;
        await startAudioMeter(stream);

        const mime = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
          ? "audio/webm;codecs=opus"
          : MediaRecorder.isTypeSupported("audio/webm")
          ? "audio/webm"
          : "";
        const recorder = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream);
        recordedChunksRef.current = [];
        recorderRef.current = recorder;

        recorder.ondataavailable = e => {
          if (e.data && e.data.size > 0) recordedChunksRef.current.push(e.data);
        };
        recorder.onstop = async () => {
          const chunks = recordedChunksRef.current;
          recordedChunksRef.current = [];
          recorderRef.current = null;
          stopMeter();
          setMicActive(false);
          const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
          if (blob.size < 200) {
            setStatus("idle");
            setPipelineStage("idle");
            setSubtitle("녹음이 너무 짧았다로토~");
            return;
          }
          const ext = blob.type.includes("ogg") ? "ogg" : blob.type.includes("wav") ? "wav" : "webm";
          await transcribeAndSend(blob, `rotom-mic.${ext}`);
        };

        setMicActive(true);
        setStatus("listening");
        setPipelineStage("recording");
        setMood("curious");
        setSubtitle("녹음 중이다로토! 다 말하면 마이크 버튼을 다시 눌러 달라로토!");
        recorder.start();
      } catch {
        stopMeter();
        setMicActive(false);
        setError("마이크 권한이 거부됐거나 연결된 마이크가 없어요. 브라우저 권한을 확인하거나 음성 파일을 올려 주세요.");
      }
      return;
    }

    // 3. Browser fast SpeechRecognition mode
    if (!speechCtor) {
      setError("이 브라우저에서는 브라우저 음성 인식을 지원하지 않아요. 음성 설정에서 AI 고정밀 STT로 바꿔 주세요.");
      return;
    }

    setMicActive(true);
    setStatus("listening");
    setPipelineStage("stt");
    setMood("curious");
    setSubtitle("듣고 있다로토... 편하게 말해 보라로토!");
    const browserSttStart = performance.now();

    try {
      if (navigator.mediaDevices?.getUserMedia) {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        micStreamRef.current = stream;
        await startAudioMeter(stream);
      }
    } catch {
      // SpeechRecognition can still work without meter
    }

    const rec = new speechCtor();
    rec.lang = "ko-KR";
    rec.interimResults = true;
    rec.continuous = false;
    recRef.current = rec;

    let finalTranscript = "";
    rec.onresult = e => {
      let interim = "";
      for (let i = 0; i < e.results.length; i++) {
        const chunk = e.results[i][0].transcript;
        if (e.results[i].isFinal) finalTranscript += chunk;
        else interim += chunk;
      }
      const preview = (finalTranscript || interim).trim();
      if (preview) {
        setInput(preview);
        setSubtitle(`"${preview}"`);
      }
    };
    rec.onerror = e => {
      stopMeter();
      recRef.current = null;
      setMicActive(false);
      setStatus("idle");
      setPipelineStage("idle");
      if (e.error === "not-allowed") {
        setError("마이크 권한이 거부됐어요. 브라우저 주소창에서 마이크를 허용해 주세요.");
      } else if (e.error !== "no-speech") {
        setError("음성을 인식하지 못했어요. 다시 한 번 말씀해 주세요.");
      }
    };
    rec.onend = () => {
      stopMeter();
      recRef.current = null;
      setMicActive(false);
      const text = finalTranscript.trim();
      if (text) {
        sendMessage(text, Math.round(performance.now() - browserSttStart));
      } else if (statusRef.current === "listening") {
        setStatus("idle");
        setPipelineStage("idle");
        setSubtitle("대기 중이다로토~");
      }
    };
    rec.start();
  }, [
    micActive,
    voiceConfig.sttEngine,
    speechCtor,
    stopMeter,
    stopAudioPlayback,
    startAudioMeter,
    transcribeAndSend,
    sendMessage,
  ]);

  const handleUploadAudio = useCallback(
    async (file: File) => {
      stopAudioPlayback();
      await transcribeAndSend(file, file.name);
    },
    [stopAudioPlayback, transcribeAndSend]
  );

  const handleClear = useCallback(async () => {
    stopAudioPlayback();
    await fetch("/api/rotom/messages", { method: "DELETE" }).catch(() => {});
    setMessages([]);
    setMood("happy");
    setStatus("listening");
    setPipelineStage("idle");
    setPipelineMetrics({ sttMs: null, llmMs: null, ttsMs: null, ttsUsed: null });
    setSubtitle("대화 기록을 깔끔하게 비웠다로토! 새로 시작하자로토~");
  }, [stopAudioPlayback]);

  const handlePoke = useCallback(() => {
    const line = POKE_LINES[Math.floor(Math.random() * POKE_LINES.length)];
    setMood("playful");
    setSubtitle(line);
  }, []);

  const voiceSynthLabel = !voiceEnabled
    ? "VOICE · MUTED"
    : voiceConfig.ttsEngine === "elevenlabs"
    ? "ROTOM · ELEVEN"
    : voiceConfig.ttsEngine === "gpt-sovits"
    ? "ROTOM · SOVITS"
    : "GEMINI · TTS";

  return (
    <div className="min-h-screen bg-[#080d16] text-[#e6f4fa] relative overflow-x-hidden flex flex-col">
      <HudBackdrop theme={theme} />

      {/* Top HUD Header */}
      <header className="relative z-10 flex flex-wrap items-center justify-between gap-2 px-4 md:px-6 pt-4 pb-2 max-w-[1480px] w-full mx-auto">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setTheme(t => (t === "pixel" ? "grid" : "pixel"))}
            className="px-2.5 py-1.5 rounded border border-cyan-400/30 bg-[#081220]/75 hover:border-cyan-300 text-xs text-cyan-200 flex items-center gap-1.5 backdrop-blur-md cursor-pointer"
          >
            {theme === "pixel" ? <Grid2X2 className="w-3.5 h-3.5" /> : <ImageIcon className="w-3.5 h-3.5" />}
            <span>{theme === "pixel" ? "사이버 그리드" : "픽셀 월드"}</span>
          </button>

          <button
            type="button"
            onClick={() => setShowVoiceModal(true)}
            className={`px-2.5 py-1.5 rounded border text-xs flex items-center gap-1.5 backdrop-blur-md cursor-pointer ${
              voiceConfig.ttsEngine === "elevenlabs"
                ? "border-violet-400/60 bg-violet-500/15 text-violet-100"
                : voiceConfig.ttsEngine === "gpt-sovits"
                ? "border-orange-400/60 bg-orange-500/15 text-orange-100"
                : "border-cyan-400/30 bg-[#081220]/75 text-cyan-200 hover:border-cyan-300"
            }`}
          >
            <Sliders className="w-3.5 h-3.5" />
            <span>음성 설정</span>
          </button>

          <button
            type="button"
            onClick={() => setShowMobileHud(v => !v)}
            className="lg:hidden px-2.5 py-1.5 rounded border border-cyan-400/30 bg-[#081220]/75 text-xs text-cyan-200 flex items-center gap-1.5 backdrop-blur-md cursor-pointer"
          >
            <Activity className="w-3.5 h-3.5" />
            <span>{showMobileHud ? "HUD 숨기기" : "시스템 HUD"}</span>
          </button>
        </div>

        {/* Center Title */}
        <div className="text-center order-first w-full sm:w-auto sm:order-none">
          <h1
            className="text-lg sm:text-xl md:text-2xl tracking-[0.28em] font-bold text-[#c7fbff] drop-shadow-[0_0_12px_rgba(56,242,255,0.45)]"
            style={{ fontFamily: "'Orbitron', sans-serif" }}
          >
            ROTOM SYSTEM
          </h1>
          <p
            className="text-[10px] sm:text-[11px] tracking-[0.2em] text-[#7ad5e6] mt-0.5 flex items-center justify-center gap-2"
            style={{ fontFamily: "'JetBrains Mono', monospace" }}
          >
            <span>PERSONAL DESKTOP ASSISTANT</span>
            <span className="inline-flex items-center gap-1 text-[#4ade80]">
              <span className="w-1.5 h-1.5 rounded-full bg-[#4ade80] animate-pulse" />
              ONLINE
            </span>
          </p>
        </div>

        {/* Expression quick switcher */}
        <div className="hidden sm:flex items-center gap-1 rounded border border-cyan-400/25 bg-[#081220]/75 p-1 backdrop-blur-md">
          <Smile className="w-3.5 h-3.5 text-cyan-300/75 mx-1.5" />
          {MOOD_PRESETS.map(p => (
            <button
              key={p.mood}
              type="button"
              onClick={() => {
                setMood(p.mood);
                setSubtitle(p.line);
                if (status === "idle") setStatus("listening");
              }}
              className={`px-2 py-1 rounded text-[11px] cursor-pointer ${
                mood === p.mood
                  ? "bg-cyan-400/25 text-cyan-50 border border-cyan-300/50"
                  : "text-cyan-200/70 hover:text-cyan-50"
              }`}
            >
              {p.label}
            </button>
          ))}
        </div>
      </header>

      {/* Main 3-column Desktop HUD */}
      <main className="relative z-10 flex-1 grid grid-cols-1 lg:grid-cols-[268px_1fr_346px] gap-4 px-4 md:px-6 py-2 pb-6 items-center max-w-[1480px] w-full mx-auto">
        {/* Left: Telemetry HUD */}
        <div className={`${showMobileHud ? "block" : "hidden"} lg:block order-3 lg:order-1`}>
          <TelemetryPanel now={now} telemetry={telemetry} status={status} audioLevel={audioLevel} />
        </div>

        {/* Center: Rotom Core & STT -> AI -> TTS Pipeline */}
        <section className="order-1 lg:order-2 flex flex-col items-center justify-center">
          <RotomCore
            status={status}
            mood={mood}
            subtitle={subtitle}
            audioLevel={audioLevel}
            cpu={telemetry.cpu}
            gpu={telemetry.gpu}
            neuralCore={neuralCore}
            voiceLabel={voiceSynthLabel}
            onPoke={handlePoke}
          />
          <VoicePipelineBar
            stage={pipelineStage}
            metrics={pipelineMetrics}
            sttEngine={voiceConfig.sttEngine}
            ttsEngine={voiceConfig.ttsEngine}
          />
        </section>

        {/* Right: Interactive AI Console */}
        <div className="order-2 lg:order-3 w-full">
          <RotomConsole
            messages={messages}
            input={input}
            onInputChange={setInput}
            onSend={text => sendMessage(text)}
            onToggleMic={toggleMic}
            onUploadAudio={handleUploadAudio}
            onToggleVoice={() => {
              stopAudioPlayback();
              setVoiceEnabled(v => !v);
            }}
            onOpenVoiceConfig={() => setShowVoiceModal(true)}
            onClear={handleClear}
            status={status}
            micActive={micActive}
            transcribing={transcribing}
            voiceEnabled={voiceEnabled}
            sttEngine={voiceConfig.sttEngine}
            ttsEngine={voiceConfig.ttsEngine}
            error={error}
          />
        </div>
      </main>

      {showVoiceModal && (
        <VoiceConfigModal
          config={voiceConfig}
          onClose={() => setShowVoiceModal(false)}
          onSaved={next => {
            setVoiceConfig(next);
            setSubtitle(
              next.ttsEngine === "elevenlabs"
                ? "ElevenLabs 로토무 목소리로 전환했다로토!"
                : next.ttsEngine === "gpt-sovits"
                ? "GPT-SoVITS 한국어 로토무 음성 엔진으로 전환했다로토!"
                : "기본 AI 음성 엔진으로 전환했다로토!"
            );
          }}
        />
      )}
    </div>
  );
}
