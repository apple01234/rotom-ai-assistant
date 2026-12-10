import type { EmotionKey, VoiceConfig } from "../components/VoiceConfigModal";
import type { RotomMood } from "../components/RotomCore";

const EMOTION_KEYS: EmotionKey[] = ["happy", "playful", "curious", "alert"];

export function isLocalSovitsUrl(rawUrl: string): boolean {
  try {
    const u = new URL(rawUrl.trim());
    const host = u.hostname.toLowerCase();
    return (
      host === "127.0.0.1" ||
      host === "localhost" ||
      host === "::1" ||
      host === "0.0.0.0" ||
      host.startsWith("192.168.") ||
      host.startsWith("10.")
    );
  } catch {
    return false;
  }
}

function resolveEmotionRef(cfg: VoiceConfig, mood: RotomMood | string) {
  const norm = mood === "proud" ? "happy" : mood === "thinking" ? "curious" : mood;
  if (EMOTION_KEYS.includes(norm as EmotionKey)) {
    const entry = cfg.emotionRefs?.[norm as EmotionKey];
    if (entry?.refAudioPath) {
      return {
        refAudioPath: entry.refAudioPath,
        promptText: entry.promptText || cfg.promptText,
      };
    }
  }
  return {
    refAudioPath: cfg.refAudioPath,
    promptText: cfg.promptText,
  };
}

export async function callLocalGptSovits(
  cfg: VoiceConfig,
  text: string,
  mood: RotomMood | string = "happy",
  timeoutMs = 25000
): Promise<Blob> {
  const endpoint = `${cfg.gptSovitsUrl.trim().replace(/\/+$/, "")}/tts`;
  const ref = resolveEmotionRef(cfg, mood);
  const initialSpeed = cfg.speedFactor ?? 1.05;

  const runOnce = async (speedFactor: number) => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), timeoutMs);
    try {
      const res = await fetch(endpoint, {
        method: "POST",
        mode: "cors",
        headers: { "content-type": "application/json" },
        signal: controller.signal,
        body: JSON.stringify({
          text: text.slice(0, 450),
          text_lang: "ko",
          ref_audio_path: ref.refAudioPath,
          prompt_lang: "ko",
          prompt_text: ref.promptText,
          text_split_method: "cut5",
          batch_size: 1,
          media_type: "wav",
          streaming_mode: false,
          speed_factor: speedFactor,
        }),
      });
      if (!res.ok) {
        let reason = `HTTP ${res.status}`;
        try {
          const errJson = (await res.json()) as { Exception?: string; message?: string };
          reason = errJson.Exception || errJson.message || reason;
        } catch {
          // ignore parse error
        }
        throw new Error(reason);
      }
      const blob = await res.blob();
      if (blob.size < 100) {
        throw new Error("생성된 오디오 데이터가 비어 있어요.");
      }
      return blob;
    } finally {
      window.clearTimeout(timer);
    }
  };

  try {
    return await runOnce(initialSpeed);
  } catch (err) {
    const msg = err instanceof Error ? err.message.toLowerCase() : "";
    if (initialSpeed !== 1.0 && (msg.includes("ffmpeg") || msg.includes("winerror 2") || msg.includes("atempo"))) {
      return await runOnce(1.0);
    }
    throw err;
  }
}
