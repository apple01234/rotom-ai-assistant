// /api 는 여기서, 나머지 화면은 정적 파일(ASSETS)이 처리한다.
import { Hono } from "hono";
import { inquiryStatus, settings } from "../src/content";
import { canMove } from "../src/lib/status";
import { type Bindings, bad, clean, describeError, ownerOnly, rateLimited } from "./lib";
import { mountSettings } from "./settings";

const app = new Hono<{ Bindings: Bindings }>().basePath("/api");

const ROTOM_MODEL = "gpt-6-luna";
const ROTOM_TTS_MODEL = "gemini-3.8-flash-tts";
const ROTOM_STT_MODEL = "stt-async-v6";
const VOICE_CONFIG_KEY = "rotom_voice_config";

type PersonaStyle = "classic" | "tech" | "cute";
type EmotionKey = "happy" | "playful" | "curious" | "alert";

type EmotionRef = {
  refAudioPath: string;
  promptText: string;
};

type TtsEngine = "elevenlabs" | "gpt-sovits" | "gemini";

type VoiceConfig = {
  personaStyle: PersonaStyle;
  sttEngine: "server" | "browser";
  ttsEngine: TtsEngine;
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

const ELEVEN_API = "https://api.elevenlabs.io";
const ELEVEN_MODELS = ["eleven_flash_v2_5", "eleven_multilingual_v2", "eleven_v3"] as const;
const ELEVEN_DEFAULT_MODEL = "eleven_flash_v2_5";
const ELEVEN_CLONE_NAME = "ROTOM 로토무 (한국어)";

// 감정마다 표현 폭을 다르게: stability가 낮을수록 감정 기복이 크고, style이 높을수록 과장된 말투
const ELEVEN_MOOD_SETTINGS: Record<string, { stability: number; style: number }> = {
  happy: { stability: 0.35, style: 0.45 },
  proud: { stability: 0.35, style: 0.45 },
  playful: { stability: 0.28, style: 0.6 },
  curious: { stability: 0.5, style: 0.3 },
  thinking: { stability: 0.55, style: 0.25 },
  alert: { stability: 0.4, style: 0.55 },
};

const PERSONA_GUIDANCE: Record<PersonaStyle, string> = {
  classic:
    "성격은 호기심 많고 장난기 넘치면서도 컴퓨터·코딩·일상 질문에 똑똑하고 친절하게 답해. 문장 끝을 주로 '~로토!', '~로토?', '~로토~'로 경쾌하게 마무리해.",
  tech:
    "성격은 침착하고 정밀한 AI 시스템 분석가 로토무야. 핵심 정보를 간결하고 논리적으로 브리핑하되, 문장 끝에 가볍게 '~로토.' 또는 '~로토!'를 붙여 개성을 유지해.",
  cute:
    "성격은 사용자를 진심으로 응원하는 다정하고 발랄한 파트너 로토무야. 따뜻하고 애교 섞인 말투로 격려하며 문장 끝을 '~로토~', '~로토!'로 부드럽게 마무리해.",
};

function buildRotomSystemPrompt(style: PersonaStyle) {
  return [
    "너는 사용자의 컴퓨터에 이식된 포켓몬 로토무 AI 데스크톱 비서 'ROTOM SYSTEM'이야.",
    PERSONA_GUIDANCE[style] ?? PERSONA_GUIDANCE.classic,
    "한국어로 자연스럽게 말하고, 지나치게 길지 않게 2~4문장으로 또렷하게 답해.",
    "마크다운 기호(**, *, #, -, 백틱, 번호 목록)는 절대 쓰지 말고, 소리 내어 읽어도 자연스러운 평문 문장으로만 답해.",
    "답변의 맨 앞에 현재 로토무의 감정을 나타내는 태그 하나만 대괄호로 붙여: [HAPPY], [PLAYFUL], [CURIOUS], [ALERT], [THINKING], [PROUD] 중 하나. 예: [HAPPY] 반갑다로토! 오늘 컴퓨터 상태는 아주 쾌적하다로토!",
    "AI 비서이므로 모르는 최신 사실이나 실시간 PC 파일 내용은 지어내지 말고, 모른다고 솔직히 말해주며 도울 수 있는 방법을 제안해.",
  ].join("\n");
}

const ALLOWED_MOODS = new Set(["happy", "playful", "curious", "alert", "thinking", "proud", "idle"]);
const EMOTION_KEYS: EmotionKey[] = ["happy", "playful", "curious", "alert"];

const PINNED_ROTOM_REF = {
  refAudioPath: "gpt-sovits/ref/rotom_ko_ref.wav",
  promptText: "자, 얘들아, 이번 포켓 문제는 바로 내가 낼 거다로토! 오늘 이야기에서 나랑 싸우는 상대는 누굴까로토?",
  previewUrl: "/rotom-ref-voice.wav",
  sourceName: "audio_vocals_.wav (한국어 로토무 고정)",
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
  } as Partial<Record<EmotionKey, EmotionRef>>,
};

function defaultVoiceConfig(env: Bindings): VoiceConfig {
  const envUrl = clean(env.GPT_SOVITS_URL, 300);
  return {
    personaStyle: "classic",
    sttEngine: "server",
    ttsEngine: "elevenlabs",
    gptSovitsUrl: envUrl || "http://127.0.0.1:9880",
    refAudioPath: clean(env.GPT_SOVITS_REF_AUDIO, 300) || PINNED_ROTOM_REF.refAudioPath,
    promptText: clean(env.GPT_SOVITS_PROMPT_TEXT, 200) || PINNED_ROTOM_REF.promptText,
    speedFactor: 1.05,
    fallbackToGemini: true,
    emotionRefs: { ...PINNED_ROTOM_REF.emotionRefs },
    elevenVoiceId: "",
    elevenVoiceName: "",
    elevenModel: ELEVEN_DEFAULT_MODEL,
  };
}

function normalizeEmotionRefs(raw: unknown, fallback: Partial<Record<EmotionKey, EmotionRef>>): Partial<Record<EmotionKey, EmotionRef>> {
  if (!raw || typeof raw !== "object") return fallback;
  const obj = raw as Record<string, unknown>;
  const out: Partial<Record<EmotionKey, EmotionRef>> = {};
  for (const key of EMOTION_KEYS) {
    const entry = obj[key];
    if (!entry || typeof entry !== "object") continue;
    const e = entry as Record<string, unknown>;
    const refAudioPath = clean(e.refAudioPath, 300);
    const promptText = clean(e.promptText, 200);
    if (refAudioPath) {
      out[key] = { refAudioPath, promptText };
    }
  }
  return out;
}

function normalizeVoiceConfig(raw: Record<string, unknown>, base: VoiceConfig): VoiceConfig {
  const personaStyle: PersonaStyle =
    raw.personaStyle === "tech" || raw.personaStyle === "cute" || raw.personaStyle === "classic"
      ? raw.personaStyle
      : base.personaStyle;
  const sttEngine = raw.sttEngine === "browser" ? "browser" : raw.sttEngine === "server" ? "server" : base.sttEngine;
  const ttsEngine: TtsEngine =
    raw.ttsEngine === "elevenlabs" || raw.ttsEngine === "gpt-sovits" || raw.ttsEngine === "gemini"
      ? raw.ttsEngine
      : base.ttsEngine;
  const elevenVoiceId =
    raw.elevenVoiceId !== undefined ? clean(raw.elevenVoiceId, 64).replace(/[^A-Za-z0-9]/g, "") : base.elevenVoiceId;
  const elevenVoiceName = raw.elevenVoiceName !== undefined ? clean(raw.elevenVoiceName, 80) : base.elevenVoiceName;
  const elevenModel = (ELEVEN_MODELS as readonly string[]).includes(String(raw.elevenModel))
    ? String(raw.elevenModel)
    : base.elevenModel || ELEVEN_DEFAULT_MODEL;
  const gptSovitsUrl = clean(raw.gptSovitsUrl, 300) || base.gptSovitsUrl;
  const refAudioPath = clean(raw.refAudioPath, 300) || base.refAudioPath;
  const promptText = clean(raw.promptText, 200) || base.promptText;
  const rawSpeed = Number(raw.speedFactor);
  const speedFactor = Number.isFinite(rawSpeed)
    ? Math.round(Math.min(1.5, Math.max(0.7, rawSpeed)) * 100) / 100
    : base.speedFactor;
  const fallbackToGemini = typeof raw.fallbackToGemini === "boolean" ? raw.fallbackToGemini : base.fallbackToGemini;
  const emotionRefs =
    raw.emotionRefs !== undefined ? normalizeEmotionRefs(raw.emotionRefs, {}) : base.emotionRefs;

  return {
    personaStyle,
    sttEngine,
    ttsEngine,
    gptSovitsUrl,
    refAudioPath,
    promptText,
    speedFactor,
    fallbackToGemini,
    emotionRefs,
    elevenVoiceId,
    elevenVoiceName,
    elevenModel,
  };
}

function resolveEmotionRef(cfg: VoiceConfig, moodRaw: string): { refAudioPath: string; promptText: string; matchedMood: string } {
  const normalized = moodRaw === "proud" ? "happy" : moodRaw === "thinking" ? "curious" : moodRaw;
  if (EMOTION_KEYS.includes(normalized as EmotionKey)) {
    const custom = cfg.emotionRefs[normalized as EmotionKey];
    if (custom?.refAudioPath) {
      return {
        refAudioPath: custom.refAudioPath,
        promptText: custom.promptText || cfg.promptText,
        matchedMood: normalized,
      };
    }
  }
  return {
    refAudioPath: cfg.refAudioPath,
    promptText: cfg.promptText,
    matchedMood: "default",
  };
}

async function ensureRotomTables(db: D1Database) {
  await db
    .prepare(
      `CREATE TABLE IF NOT EXISTS rotom_messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        role TEXT NOT NULL,
        content TEXT NOT NULL,
        mood TEXT NOT NULL DEFAULT 'idle',
        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
      )`
    )
    .run();
  await db
    .prepare(
      `CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL,
        updated_at TEXT
      )`
    )
    .run();
}

async function loadVoiceConfig(env: Bindings): Promise<VoiceConfig> {
  const base = defaultVoiceConfig(env);
  try {
    await ensureRotomTables(env.DB);
    const row = await env.DB.prepare("SELECT value FROM settings WHERE key = ?")
      .bind(VOICE_CONFIG_KEY)
      .first<{ value: string }>();
    if (!row) return base;
    const parsed = JSON.parse(row.value) as Record<string, unknown>;
    // ElevenLabs 이전에 저장된 설정은 한 번 ElevenLabs로 옮긴다 (웹에서 바로 말하도록)
    if (parsed.elevenModel === undefined) parsed.ttsEngine = "elevenlabs";
    return normalizeVoiceConfig(parsed, base);
  } catch {
    return base;
  }
}

function isValidHttpUrl(url: string): boolean {
  try {
    const u = new URL(url);
    return u.protocol === "http:" || u.protocol === "https:";
  } catch {
    return false;
  }
}

function wrapPcm24kMonoToWav(pcm: Uint8Array): Uint8Array {
  const sampleRate = 24000;
  const numChannels = 1;
  const bitsPerSample = 16;
  const byteRate = (sampleRate * numChannels * bitsPerSample) / 8;
  const blockAlign = (numChannels * bitsPerSample) / 8;
  const header = new ArrayBuffer(44);
  const view = new DataView(header);
  const writeStr = (off: number, s: string) => {
    for (let i = 0; i < s.length; i++) view.setUint8(off + i, s.charCodeAt(i));
  };
  writeStr(0, "RIFF");
  view.setUint32(4, 36 + pcm.byteLength, true);
  writeStr(8, "WAVE");
  writeStr(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, numChannels, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, byteRate, true);
  view.setUint16(32, blockAlign, true);
  view.setUint16(34, bitsPerSample, true);
  writeStr(36, "data");
  view.setUint32(40, pcm.byteLength, true);
  const out = new Uint8Array(44 + pcm.byteLength);
  out.set(new Uint8Array(header), 0);
  out.set(pcm, 44);
  return out;
}

function gatewayUrl(base: string, path: string) {
  return `${base.replace(/\/+$/, "")}/${path.replace(/^\/+/, "")}`;
}

async function callGptSovits(
  cfg: VoiceConfig,
  text: string,
  mood = "idle",
  timeoutMs = 12000
): Promise<{ res: Response; matchedMood: string }> {
  if (!isValidHttpUrl(cfg.gptSovitsUrl)) {
    throw new Error("GPT-SoVITS 주소 형식이 올바르지 않아요");
  }
  const ref = resolveEmotionRef(cfg, mood);
  const endpoint = `${cfg.gptSovitsUrl.replace(/\/+$/, "")}/tts`;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(endpoint, {
      method: "POST",
      headers: { "content-type": "application/json" },
      signal: controller.signal,
      body: JSON.stringify({
        text,
        text_lang: "ko",
        ref_audio_path: ref.refAudioPath,
        prompt_lang: "ko",
        prompt_text: ref.promptText,
        text_split_method: "cut5",
        batch_size: 1,
        media_type: "wav",
        streaming_mode: false,
        speed_factor: cfg.speedFactor,
      }),
    });
    return { res, matchedMood: ref.matchedMood };
  } finally {
    clearTimeout(timer);
  }
}

async function saveVoiceConfig(env: Bindings, cfg: VoiceConfig) {
  await ensureRotomTables(env.DB);
  await env.DB.prepare(
    "INSERT INTO settings (key, value, updated_at) VALUES (?, ?, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')) ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at"
  )
    .bind(VOICE_CONFIG_KEY, JSON.stringify(cfg))
    .run();
}

class ElevenError extends Error {
  constructor(public status: number, public code: string, message: string) {
    super(message);
  }
}

// ElevenLabs 오류를 사용자가 할 수 있는 일로 바꿔 말한다 (원문 응답은 로그에만)
async function elevenError(res: Response, action: string): Promise<ElevenError> {
  let code = "";
  let raw = "";
  try {
    const data = (await res.json()) as { detail?: { status?: string; message?: string } | unknown };
    const detail = data.detail as { status?: string; message?: string } | undefined;
    code = typeof detail?.status === "string" ? detail.status : "";
    raw = typeof detail?.message === "string" ? detail.message : JSON.stringify(data.detail ?? "").slice(0, 200);
  } catch {
    // 본문이 JSON이 아니면 상태 코드만으로 판단
  }
  console.error(`[api] elevenlabs ${action} ${res.status} ${code} ${raw.slice(0, 200)}`);
  const low = `${code} ${raw}`.toLowerCase();
  let message = "ElevenLabs 요청을 완료하지 못했어요. 잠시 뒤 다시 시도해 주세요.";
  if (res.status === 401 || low.includes("invalid_api_key") || low.includes("api key")) {
    message = "ElevenLabs API 키가 올바르지 않아요. 설정 > 환경 변수의 ELEVENLABS_API_KEY를 확인해 주세요.";
  } else if (low.includes("missing_permissions") || low.includes("permission")) {
    message = "ElevenLabs 키에 필요한 권한이 없어요. 키를 만들 때 Text to Speech와 Voices 권한을 켜 주세요.";
  } else if (low.includes("quota") || low.includes("credits") || res.status === 402) {
    message = "이번 달 ElevenLabs 사용량을 다 썼어요. ElevenLabs 요금제를 확인해 주세요.";
  } else if (
    low.includes("can_not_use_instant_voice_cloning") ||
    low.includes("voice cloning") ||
    low.includes("subscription") ||
    low.includes("upgrade")
  ) {
    message = "목소리 복제는 ElevenLabs Starter 이상 요금제에서만 돼요. 지금은 기본 목소리를 골라 써 주세요.";
  } else if (low.includes("voice_limit") || low.includes("maximum amount of custom voices")) {
    message = "ElevenLabs에 만들 수 있는 목소리 개수를 다 채웠어요. ElevenLabs에서 안 쓰는 목소리를 지운 뒤 다시 시도해 주세요.";
  } else if (low.includes("voice_not_found") || res.status === 404) {
    message = "선택한 ElevenLabs 목소리를 찾지 못했어요. 설정에서 목소리를 다시 골라 주세요.";
  } else if (res.status === 429 || low.includes("too_many")) {
    message = "ElevenLabs 요청이 몰려 있어요. 잠시 뒤 다시 시도해 주세요.";
  }
  return new ElevenError(res.status, code, message);
}

type ElevenVoice = { voiceId: string; name: string; category: string };

async function listElevenVoices(apiKey: string): Promise<ElevenVoice[]> {
  const res = await fetch(`${ELEVEN_API}/v1/voices`, { headers: { "xi-api-key": apiKey } });
  if (!res.ok) throw await elevenError(res, "voices");
  const data = (await res.json()) as { voices?: Array<{ voice_id?: string; name?: string; category?: string }> };
  return (data.voices ?? [])
    .filter(v => typeof v.voice_id === "string" && v.voice_id)
    .map(v => ({ voiceId: v.voice_id as string, name: v.name ?? "이름 없음", category: v.category ?? "" }));
}

// 목소리를 아직 고르지 않았으면: 복제한 로토무 목소리 → 직접 만든 목소리 → 기본 목소리 순으로 골라 저장
async function ensureElevenVoice(env: Bindings, cfg: VoiceConfig): Promise<VoiceConfig> {
  if (cfg.elevenVoiceId) return cfg;
  const apiKey = env.ELEVENLABS_API_KEY as string;
  const voices = await listElevenVoices(apiKey);
  const pick =
    voices.find(v => v.name === ELEVEN_CLONE_NAME) ??
    voices.find(v => v.category === "cloned") ??
    voices.find(v => v.category === "premade") ??
    voices[0];
  if (!pick) throw new ElevenError(404, "no_voice", "ElevenLabs 계정에서 쓸 수 있는 목소리를 찾지 못했어요.");
  const next = { ...cfg, elevenVoiceId: pick.voiceId, elevenVoiceName: pick.name };
  await saveVoiceConfig(env, next);
  return next;
}

async function callElevenLabs(env: Bindings, cfgIn: VoiceConfig, text: string, mood = "idle"): Promise<{ audio: Uint8Array; cfg: VoiceConfig }> {
  const apiKey = env.ELEVENLABS_API_KEY;
  if (!apiKey) throw new ElevenError(503, "no_key", "ElevenLabs 키가 아직 없어요.");
  const cfg = await ensureElevenVoice(env, cfgIn);
  const tone = ELEVEN_MOOD_SETTINGS[mood] ?? { stability: 0.45, style: 0.35 };
  const model = cfg.elevenModel || ELEVEN_DEFAULT_MODEL;
  const body: Record<string, unknown> = {
    text,
    model_id: model,
    voice_settings: {
      stability: tone.stability,
      similarity_boost: 0.85,
      style: tone.style,
      use_speaker_boost: true,
      speed: Math.round(Math.min(1.2, Math.max(0.7, cfg.speedFactor)) * 100) / 100,
    },
  };
  // multilingual_v2는 language_code를 받지 않는다
  if (model !== "eleven_multilingual_v2") body.language_code = "ko";

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 25000);
  try {
    const res = await fetch(
      `${ELEVEN_API}/v1/text-to-speech/${encodeURIComponent(cfg.elevenVoiceId)}?output_format=mp3_44100_128`,
      {
        method: "POST",
        headers: { "xi-api-key": apiKey, "content-type": "application/json", accept: "audio/mpeg" },
        body: JSON.stringify(body),
        signal: controller.signal,
      }
    );
    if (!res.ok) throw await elevenError(res, "tts");
    const audio = new Uint8Array(await res.arrayBuffer());
    if (audio.byteLength < 100) throw new ElevenError(502, "empty", "ElevenLabs가 빈 음성을 돌려줬어요.");
    return { audio, cfg };
  } finally {
    clearTimeout(timer);
  }
}

app.use("*", async (c, next) => {
  await next();
  c.header("cache-control", "no-store");
  c.header("x-robots-tag", "noindex");
});

app.get("/health", c => c.json({ ok: true }));

app.get("/rotom/status", async c => {
  const ready = Boolean(c.env.BAZE_API_KEY && c.env.BAZE_API_BASE);
  const cfg = await loadVoiceConfig(c.env);
  return c.json({
    online: true,
    aiReady: ready,
    neuralCore: "GPT-6 · LUNA",
    personaStyle: cfg.personaStyle,
    sttEngine: cfg.sttEngine,
    ttsEngine: cfg.ttsEngine,
    voiceSynth:
      cfg.ttsEngine === "elevenlabs" ? "ROTOM · ELEVEN" : cfg.ttsEngine === "gpt-sovits" ? "ROTOM · SOVITS" : "GEMINI · TTS",
    elevenReady: Boolean(c.env.ELEVENLABS_API_KEY),
    pinnedVoice: {
      name: PINNED_ROTOM_REF.sourceName,
      previewUrl: PINNED_ROTOM_REF.previewUrl,
      refAudioPath: cfg.refAudioPath,
    },
  });
});

app.get("/rotom/voice-config", async c => {
  const config = await loadVoiceConfig(c.env);
  return c.json({
    config,
    pinnedVoice: {
      name: PINNED_ROTOM_REF.sourceName,
      previewUrl: PINNED_ROTOM_REF.previewUrl,
    },
  });
});

app.put("/rotom/voice-config", async c => {
  const body = (await c.req.json().catch(() => ({}))) as Record<string, unknown>;
  const current = await loadVoiceConfig(c.env);
  const next = normalizeVoiceConfig(body, current);
  if (next.ttsEngine === "gpt-sovits" && !isValidHttpUrl(next.gptSovitsUrl)) {
    return bad(c, "GPT-SoVITS 서버 주소는 http:// 또는 https://로 시작해야 해요");
  }
  await saveVoiceConfig(c.env, next);
  return c.json({ config: next });
});

app.get("/rotom/elevenlabs/voices", async c => {
  const apiKey = c.env.ELEVENLABS_API_KEY;
  if (!apiKey) return c.json({ ready: false, voices: [] });
  try {
    const voices = await listElevenVoices(apiKey);
    const order = (v: ElevenVoice) => (v.name === ELEVEN_CLONE_NAME ? 0 : v.category === "cloned" ? 1 : 2);
    voices.sort((a, b) => order(a) - order(b) || a.name.localeCompare(b.name));
    return c.json({ ready: true, voices, cloneName: ELEVEN_CLONE_NAME });
  } catch (err) {
    const message = err instanceof ElevenError ? err.message : "ElevenLabs 목소리 목록을 불러오지 못했어요.";
    return c.json({ ready: true, voices: [], error: message }, 502);
  }
});

// 브라우저가 보낸 고정 로토무 참조 클립으로 ElevenLabs 즉석 목소리 복제(IVC)를 만들고 바로 기본 목소리로 저장
app.post("/rotom/elevenlabs/clone", async c => {
  const apiKey = c.env.ELEVENLABS_API_KEY;
  if (!apiKey) return c.json({ error: "ElevenLabs 키가 아직 없어요. 설정 > 환경 변수에 ELEVENLABS_API_KEY를 넣어 주세요." }, 503);
  if (await rateLimited(c, "eleven-clone", 3, 3600)) {
    return bad(c, "목소리 복제는 한 시간에 세 번까지 할 수 있어요. 잠시 뒤 다시 시도해 주세요.", 429);
  }

  const form = await c.req.formData().catch(() => null);
  const files = (form?.getAll("files") ?? []).filter((f): f is File => typeof f !== "string");
  if (!files.length) return bad(c, "복제할 로토무 음성 파일이 없어요.");
  if (files.length > 6) return bad(c, "음성 파일은 6개까지 보낼 수 있어요.");
  const total = files.reduce((sum, f) => sum + f.size, 0);
  if (total > 10 * 1024 * 1024) return bad(c, "음성 파일이 너무 커요. 합쳐서 10MB 이하로 보내 주세요.");

  const upstreamForm = new FormData();
  upstreamForm.append("name", ELEVEN_CLONE_NAME);
  upstreamForm.append("description", "ROTOM SYSTEM 한국어 로토무 고정 목소리 (개인 비서용)");
  upstreamForm.append("labels", JSON.stringify({ language: "ko" }));
  for (const f of files) upstreamForm.append("files", f, f.name || "rotom.wav");

  try {
    const res = await fetch(`${ELEVEN_API}/v1/voices/add`, {
      method: "POST",
      headers: { "xi-api-key": apiKey },
      body: upstreamForm,
    });
    if (!res.ok) throw await elevenError(res, "clone");
    const data = (await res.json()) as { voice_id?: string; requires_verification?: boolean };
    if (!data.voice_id) return c.json({ error: "ElevenLabs가 목소리 ID를 돌려주지 않았어요." }, 502);

    const current = await loadVoiceConfig(c.env);
    const next: VoiceConfig = {
      ...current,
      ttsEngine: "elevenlabs",
      elevenVoiceId: data.voice_id,
      elevenVoiceName: ELEVEN_CLONE_NAME,
    };
    await saveVoiceConfig(c.env, next);
    return c.json({
      ok: true,
      config: next,
      requiresVerification: Boolean(data.requires_verification),
      message: data.requires_verification
        ? "목소리를 만들었지만 ElevenLabs에서 본인 확인을 마쳐야 쓸 수 있어요. ElevenLabs 사이트의 Voices 메뉴를 확인해 주세요."
        : "로토무 목소리를 ElevenLabs에 복제해서 기본 목소리로 저장했어요.",
    });
  } catch (err) {
    const message = err instanceof ElevenError ? err.message : "목소리 복제를 완료하지 못했어요. 다시 시도해 주세요.";
    if (!(err instanceof ElevenError)) console.error(`[api] elevenlabs clone ${describeError(err)}`);
    return c.json({ error: message }, 502);
  }
});

app.post("/rotom/tts/test", async c => {
  const body = (await c.req.json().catch(() => ({}))) as Record<string, unknown>;
  const current = await loadVoiceConfig(c.env);
  const cfg = normalizeVoiceConfig(body, current);
  const testMood = clean(body.mood, 20) || "happy";

  if (cfg.ttsEngine === "elevenlabs") {
    if (!c.env.ELEVENLABS_API_KEY) {
      return c.json({ ok: false, message: "ElevenLabs 키가 아직 없어요. 설정 > 환경 변수에 ELEVENLABS_API_KEY를 넣어 주세요." });
    }
    const started = Date.now();
    try {
      const { audio, cfg: used } = await callElevenLabs(c.env, cfg, "안녕하다로토! 음성 연결 테스트다로토!", testMood);
      const latencyMs = Date.now() - started;
      let bin = "";
      for (let i = 0; i < audio.length; i += 0x8000) bin += String.fromCharCode(...audio.subarray(i, i + 0x8000));
      return c.json({
        ok: true,
        latencyMs,
        bytes: audio.byteLength,
        voiceId: used.elevenVoiceId,
        voiceName: used.elevenVoiceName,
        audioBase64: btoa(bin),
        message: `ElevenLabs 연결 성공! (${latencyMs}ms · 목소리: ${used.elevenVoiceName || used.elevenVoiceId})`,
      });
    } catch (err) {
      const message = err instanceof ElevenError ? err.message : "ElevenLabs에 연결하지 못했어요. 다시 시도해 주세요.";
      if (!(err instanceof ElevenError)) console.error(`[api] elevenlabs test ${describeError(err)}`);
      return c.json({ ok: false, latencyMs: Date.now() - started, message });
    }
  }

  if (!isValidHttpUrl(cfg.gptSovitsUrl)) {
    return c.json({ ok: false, message: "올바른 http:// 또는 https:// 주소를 입력해 주세요." }, 400);
  }
  const started = Date.now();
  try {
    const { res, matchedMood } = await callGptSovits(cfg, "안녕하다로토! 음성 연결 테스트다로토!", testMood, 8000);
    const latencyMs = Date.now() - started;
    if (!res.ok) {
      return c.json({
        ok: false,
        latencyMs,
        message: `GPT-SoVITS 응답 오류 (${res.status}). 참조 음성 경로(ref_audio_path)와 가중치 로드를 확인해 주세요.`,
      });
    }
    const bytes = (await res.arrayBuffer()).byteLength;
    return c.json({
      ok: bytes > 100,
      latencyMs,
      bytes,
      matchedMood,
      message:
        bytes > 100
          ? `GPT-SoVITS 연결 성공! (${latencyMs}ms · ${(bytes / 1024).toFixed(1)} KB WAV · 프로필: ${matchedMood})`
          : "응답은 왔지만 오디오 데이터가 비어 있어요.",
    });
  } catch {
    return c.json({
      ok: false,
      latencyMs: Date.now() - started,
      message:
        "GPT-SoVITS 서버에 닿지 않았어요. 내 PC에서 api_v2.py가 실행 중인지(외부 미리보기에서는 터널 HTTPS 주소 필요) 확인해 주세요.",
    });
  }
});

app.post("/rotom/stt", async c => {
  if (await rateLimited(c, "rotom_stt", 30, 600)) {
    return bad(c, "음성 인식 요청이 너무 많아요. 잠시 뒤에 다시 시도해 주세요.", 429);
  }
  const apiKey = c.env.BAZE_API_KEY;
  const apiBase = c.env.BAZE_API_BASE;
  if (!apiKey || !apiBase) {
    return c.json({ error: "AI 키가 아직 연결되지 않았어요." }, 503);
  }

  const form = await c.req.formData().catch(() => null);
  const audio = form?.get("audio");
  if (!audio || !(audio instanceof File) || audio.size === 0) {
    return bad(c, "음성 파일이 비어 있어요. 다시 녹음하거나 오디오 파일을 올려 주세요.");
  }
  if (audio.size > 15 * 1024 * 1024) {
    return bad(c, "음성 파일이 너무 커요. 15MB 이하로 올려 주세요.");
  }

  const started = Date.now();
  const upstreamForm = new FormData();
  upstreamForm.append("file", audio, audio.name || "voice.webm");
  upstreamForm.append("model", ROTOM_STT_MODEL);
  upstreamForm.append("language_hints", "ko");

  const initRes = await fetch(gatewayUrl(apiBase, "audio/transcriptions/"), {
    method: "POST",
    headers: { authorization: `Bearer ${apiKey}` },
    body: upstreamForm,
  });

  if (!initRes.ok) {
    console.error(`[api] rotom/stt init ${initRes.status}`);
    return c.json({ error: "음성 인식 요청을 시작하지 못했어요. 다시 시도해 주세요." }, 502);
  }

  const initJson = (await initRes.json().catch(() => ({}))) as {
    operation_id?: string;
    id?: string;
    text?: string;
    status?: string;
    duration_seconds?: number;
  };

  if (initJson.text && (!initJson.operation_id || initJson.status === "completed")) {
    return c.json({
      text: initJson.text.trim(),
      durationSeconds: initJson.duration_seconds ?? 0,
      latencyMs: Date.now() - started,
      model: ROTOM_STT_MODEL,
    });
  }

  const opId = initJson.operation_id || initJson.id;
  if (!opId) {
    return c.json({ error: "음성 인식 작업 번호를 받지 못했어요." }, 502);
  }

  for (let attempt = 0; attempt < 24; attempt++) {
    await new Promise(r => setTimeout(r, 750));
    const pollRes = await fetch(gatewayUrl(apiBase, `audio/transcriptions/${encodeURIComponent(opId)}/`), {
      headers: { authorization: `Bearer ${apiKey}` },
    });
    if (!pollRes.ok) continue;
    const pollJson = (await pollRes.json().catch(() => ({}))) as {
      status?: string;
      text?: string;
      duration_seconds?: number;
    };
    if (pollJson.status === "completed" || pollJson.status === "succeeded") {
      return c.json({
        text: (pollJson.text ?? "").trim(),
        durationSeconds: pollJson.duration_seconds ?? 0,
        latencyMs: Date.now() - started,
        model: ROTOM_STT_MODEL,
      });
    }
    if (pollJson.status === "failed") {
      return c.json({ error: "음성을 텍스트로 바꾸지 못했어요. 조금 더 또렷하게 말해 주세요." }, 502);
    }
  }

  return c.json({ error: "음성 인식 시간이 초과됐어요. 짧게 다시 말씀해 주세요." }, 504);
});

app.get("/rotom/messages", async c => {
  await ensureRotomTables(c.env.DB);
  const { results } = await c.env.DB.prepare(
    "SELECT id, role, content, mood, created_at FROM rotom_messages ORDER BY id DESC LIMIT 40"
  ).all();
  return c.json({ messages: [...results].reverse() });
});

app.delete("/rotom/messages", async c => {
  await ensureRotomTables(c.env.DB);
  await c.env.DB.prepare("DELETE FROM rotom_messages").run();
  return c.json({ ok: true });
});

app.post("/rotom/chat", async c => {
  const body = (await c.req.json().catch(() => ({}))) as Record<string, unknown>;
  const message = clean(body.message, 800);
  if (!message) return bad(c, "로토무에게 보낼 메시지를 입력해 주세요");
  if (await rateLimited(c, "rotom_chat", 40, 600)) {
    return bad(c, "요청이 너무 빠르다로토! 잠시 뒤에 다시 말해 달라로토", 429);
  }
  const apiKey = c.env.BAZE_API_KEY;
  const apiBase = c.env.BAZE_API_BASE;
  if (!apiKey || !apiBase) {
    return c.json({ error: "AI 키가 아직 연결되지 않았어요. 잠시 뒤 다시 시도해 주세요." }, 503);
  }

  const cfg = await loadVoiceConfig(c.env);
  await ensureRotomTables(c.env.DB);
  const { results: recent } = await c.env.DB.prepare(
    "SELECT role, content FROM rotom_messages ORDER BY id DESC LIMIT 12"
  ).all<{ role: string; content: string }>();

  await c.env.DB.prepare("INSERT INTO rotom_messages (role, content, mood) VALUES ('user', ?, 'idle')")
    .bind(message)
    .run();

  const history = [...recent].reverse().map(r => ({
    role: r.role === "assistant" ? ("assistant" as const) : ("user" as const),
    content: r.content,
  }));

  const upstream = await fetch(gatewayUrl(apiBase, "chat/completions"), {
    method: "POST",
    headers: {
      authorization: `Bearer ${apiKey}`,
      "content-type": "application/json",
    },
    body: JSON.stringify({
      model: ROTOM_MODEL,
      stream: true,
      max_tokens: 450,
      temperature: cfg.personaStyle === "tech" ? 0.6 : 0.85,
      messages: [
        { role: "system", content: buildRotomSystemPrompt(cfg.personaStyle) },
        ...history,
        { role: "user", content: message },
      ],
    }),
  });

  if (!upstream.ok || !upstream.body) {
    console.error(`[api] rotom/chat upstream ${upstream.status}`);
    return c.json(
      { error: "AI 요청을 완료하지 못했어요. 다시 시도해 주세요. 계속되면 앱 관리자에게 알려 주세요." },
      502
    );
  }

  const encoder = new TextEncoder();
  const decoder = new TextDecoder();
  const db = c.env.DB;
  const upstreamBody = upstream.body;

  const stream = new ReadableStream<Uint8Array>({
    async start(controller) {
      const send = (payload: Record<string, unknown>) => {
        controller.enqueue(encoder.encode(`data: ${JSON.stringify(payload)}\n\n`));
      };

      let sseBuffer = "";
      let prefixBuf = "";
      let prefixDone = false;
      let detectedMood = "happy";
      let fullReply = "";

      const emitChunk = (chunk: string) => {
        if (!chunk) return;
        if (!prefixDone) {
          prefixBuf += chunk;
          const m = prefixBuf.match(/^\s*\[([A-Za-z]+)\]\s*/);
          if (m) {
            const candidate = m[1].toLowerCase();
            if (ALLOWED_MOODS.has(candidate)) detectedMood = candidate;
            send({ mood: detectedMood });
            const rest = prefixBuf.slice(m[0].length);
            prefixDone = true;
            if (rest) {
              fullReply += rest;
              send({ delta: rest });
            }
          } else if (prefixBuf.length > 16 || (prefixBuf.length > 0 && !prefixBuf.trimStart().startsWith("["))) {
            prefixDone = true;
            send({ mood: detectedMood });
            fullReply += prefixBuf;
            send({ delta: prefixBuf });
          }
          return;
        }
        fullReply += chunk;
        send({ delta: chunk });
      };

      const reader = upstreamBody.getReader();
      try {
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          sseBuffer += decoder.decode(value, { stream: true });
          const lines = sseBuffer.split("\n");
          sseBuffer = lines.pop() ?? "";
          for (const rawLine of lines) {
            const line = rawLine.trim();
            if (!line.startsWith("data:")) continue;
            const payload = line.slice(5).trim();
            if (!payload || payload === "[DONE]") continue;
            try {
              const parsed = JSON.parse(payload) as {
                choices?: Array<{ delta?: { content?: string } }>;
              };
              const delta = parsed.choices?.[0]?.delta?.content;
              if (delta) emitChunk(delta);
            } catch {
              // ignore malformed partial SSE frames
            }
          }
        }
        if (!prefixDone && prefixBuf) {
          send({ mood: detectedMood });
          fullReply += prefixBuf;
          send({ delta: prefixBuf });
        }
        const cleaned = fullReply.replace(/[*#`]/g, "").trim();
        if (cleaned) {
          await db
            .prepare("INSERT INTO rotom_messages (role, content, mood) VALUES ('assistant', ?, ?)")
            .bind(cleaned, detectedMood)
            .run();
        }
        send({ done: true, mood: detectedMood });
      } catch (err) {
        console.error(`[api] rotom/chat stream error\n${describeError(err)}`);
        send({ error: "응답 중 연결이 끊어졌어요. 다시 시도해 주세요." });
      } finally {
        reader.releaseLock();
        controller.close();
      }
    },
  });

  return new Response(stream, {
    headers: {
      "content-type": "text/event-stream; charset=utf-8",
      "cache-control": "no-store",
    },
  });
});

app.post("/rotom/tts", async c => {
  const body = (await c.req.json().catch(() => ({}))) as Record<string, unknown>;
  const text = clean(body.text, 500);
  const mood = clean(body.mood, 20) || "idle";
  const forceGemini = body.forceGemini === true;
  if (!text) return bad(c, "읽을 내용이 비어 있어요");

  const cfg = await loadVoiceConfig(c.env);
  let usedFallback = forceGemini;

  // 0. ElevenLabs: 웹에서 바로 되는 로토무 목소리 (PC 프로그램 없이)
  if (!forceGemini && cfg.ttsEngine === "elevenlabs") {
    if (await rateLimited(c, "rotom_tts_eleven", 40, 600)) {
      return bad(c, "음성 합성 요청이 너무 많아요. 잠시 뒤에 다시 시도해 주세요.", 429);
    }
    try {
      const { audio } = await callElevenLabs(c.env, cfg, text, mood);
      return new Response(audio, {
        headers: {
          "content-type": "audio/mpeg",
          "cache-control": "no-store",
          "x-rotom-tts-engine": "elevenlabs",
          "x-rotom-tts-mood": mood,
        },
      });
    } catch (err) {
      if (!(err instanceof ElevenError)) console.error(`[api] elevenlabs tts ${describeError(err)}`);
      if (!cfg.fallbackToGemini) {
        const message = err instanceof ElevenError ? err.message : "ElevenLabs 음성 합성에 실패했어요.";
        return c.json({ error: message }, 502);
      }
      usedFallback = true;
    }
  }

  // 1. Primary custom Korean Rotom voice via GPT-SoVITS v2 API (emotion-aware reference audio)
  //    (브라우저가 이미 로컬 127.0.0.1 GPT-SoVITS를 시도하고 실패해 forceGemini=true로 넘어온 경우 바로 Gemini로 전환)
  if (!forceGemini && cfg.ttsEngine === "gpt-sovits" && isValidHttpUrl(cfg.gptSovitsUrl)) {
    try {
      const { res: sovitsRes, matchedMood } = await callGptSovits(cfg, text, mood, 15000);
      if (sovitsRes.ok) {
        const audioBytes = new Uint8Array(await sovitsRes.arrayBuffer());
        if (audioBytes.byteLength > 100) {
          return new Response(audioBytes, {
            headers: {
              "content-type": sovitsRes.headers.get("content-type") || "audio/wav",
              "cache-control": "no-store",
              "x-rotom-tts-engine": "gpt-sovits",
              "x-rotom-tts-mood": matchedMood,
            },
          });
        }
      }
      console.error(`[api] gpt-sovits non-ok status=${sovitsRes.status}`);
    } catch (err) {
      console.error(`[api] gpt-sovits unreachable: ${describeError(err)}`);
    }
    if (!cfg.fallbackToGemini) {
      return c.json({ error: "GPT-SoVITS 서버에 연결하지 못했어요. 음성 설정에서 서버 상태를 확인해 주세요." }, 502);
    }
    usedFallback = true;
  }

  // 2. Gemini TTS (default or automatic fallback when GPT-SoVITS is offline)
  const apiKey = c.env.BAZE_API_KEY;
  const apiBase = c.env.BAZE_API_BASE;
  if (!apiKey || !apiBase) {
    return c.json({ error: "음성 합성을 사용할 수 없어요" }, 503);
  }

  const upstream = await fetch(gatewayUrl(apiBase, "audio/speech/"), {
    method: "POST",
    headers: {
      authorization: `Bearer ${apiKey}`,
      "content-type": "application/json",
    },
    body: JSON.stringify({
      model: ROTOM_TTS_MODEL,
      input: text,
      voice: "Puck",
    }),
  });

  if (!upstream.ok) {
    console.error(`[api] rotom/tts upstream ${upstream.status}`);
    return c.json({ error: "음성 합성에 실패했어요" }, 502);
  }

  const raw = new Uint8Array(await upstream.arrayBuffer());
  const ct = (upstream.headers.get("content-type") ?? "").toLowerCase();
  const isWav = raw.length >= 4 && raw[0] === 0x52 && raw[1] === 0x49 && raw[2] === 0x46 && raw[3] === 0x46;
  const isMp3 =
    ct.includes("mpeg") ||
    ct.includes("mp3") ||
    (raw.length >= 3 && raw[0] === 0x49 && raw[1] === 0x44 && raw[2] === 0x33) ||
    (raw.length >= 2 && raw[0] === 0xff && (raw[1] & 0xe0) === 0xe0);

  const engineHeader = usedFallback ? "gemini-fallback" : "gemini";
  if (isWav) {
    return new Response(raw, {
      headers: {
        "content-type": "audio/wav",
        "cache-control": "no-store",
        "x-rotom-tts-engine": engineHeader,
        "x-rotom-tts-mood": mood,
      },
    });
  }
  if (isMp3) {
    return new Response(raw, {
      headers: {
        "content-type": "audio/mpeg",
        "cache-control": "no-store",
        "x-rotom-tts-engine": engineHeader,
        "x-rotom-tts-mood": mood,
      },
    });
  }
  const wav = wrapPcm24kMonoToWav(raw);
  return new Response(wav, {
    headers: {
      "content-type": "audio/wav",
      "cache-control": "no-store",
      "x-rotom-tts-engine": engineHeader,
      "x-rotom-tts-mood": mood,
    },
  });
});

app.get("/admin/summary", ownerOnly, c => c.json({ ok: true }));

mountSettings(app, settings);

const code6 = () =>
  [...crypto.getRandomValues(new Uint8Array(6))]
    .map(b => "ABCDEFGHJKMNPQRSTUVWXYZ23456789"[b % 31])
    .join("");

app.post("/inquiries", async c => {
  const b = (await c.req.json().catch(() => ({}))) as Record<string, unknown>;
  const name = clean(b.name, 40),
    contact = clean(b.contact, 80),
    message = clean(b.message, 1000);
  if (!name || !contact || !message) return bad(c, "이름·연락처·내용을 모두 적어 주세요");
  if (await rateLimited(c, "inquiry", 10, 600)) return bad(c, "잠시 뒤 다시 보내 주세요", 429);
  const code = code6();
  await c.env.DB.prepare("INSERT INTO inquiry (code, name, contact, message) VALUES (?, ?, ?, ?)")
    .bind(code, name, contact, message)
    .run();
  return c.json({ code }, 201);
});

app.get("/admin/inquiries", ownerOnly, async c => {
  const { results } = await c.env.DB.prepare("SELECT * FROM inquiry ORDER BY id DESC LIMIT 1000").all();
  return c.json({ rows: results });
});

app.patch("/admin/inquiries/:id", ownerOnly, async c => {
  const id = Number(c.req.param("id"));
  const row = await c.env.DB.prepare("SELECT * FROM inquiry WHERE id = ?")
    .bind(id)
    .first<{ status: string; assignee: string }>();
  if (!row) return bad(c, "없는 문의예요", 404);
  const b = (await c.req.json().catch(() => ({}))) as Record<string, unknown>;
  const status = b.status === undefined ? row.status : String(b.status);
  if (status !== row.status && !canMove(inquiryStatus, row.status, status))
    return bad(c, "지금 상태에서는 바꿀 수 없어요", 409);
  const assignee = b.assignee === undefined ? row.assignee : clean(b.assignee, 40);
  await c.env.DB.prepare("UPDATE inquiry SET status = ?, assignee = ? WHERE id = ?")
    .bind(status, assignee, id)
    .run();
  return c.json({ row: await c.env.DB.prepare("SELECT * FROM inquiry WHERE id = ?").bind(id).first() });
});

app.notFound(c => c.json({ error: "not found" }, 404));
app.onError((err, c) => {
  console.error(`[api] ${c.req.method} ${c.req.path} 500\n${describeError(err)}`);
  return c.json({ error: "잠시 뒤 다시 시도해 주세요" }, 500);
});

export default app;
