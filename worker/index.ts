// /api 는 여기서, 나머지 화면은 정적 파일(ASSETS)이 처리한다.
import { Hono } from "hono";
import { inquiryStatus, settings } from "../src/content";
import { canMove } from "../src/lib/status";
import { type Bindings, bad, clean, describeError, ownerOnly, rateLimited } from "./lib";
import { mountSettings } from "./settings";

const app = new Hono<{ Bindings: Bindings }>().basePath("/api");

const ROTOM_MODEL = "gpt-6-luna";
const ROTOM_TTS_MODEL = "gemini-3.8-flash-tts";

const ROTOM_SYSTEM_PROMPT = [
  "너는 사용자의 컴퓨터에 이식된 포켓몬 로토무 AI 데스크톱 비서 'ROTOM SYSTEM'이야.",
  "성격은 호기심 많고 장난기 있으면서도 컴퓨터·코딩·일상 질문에 똑똑하고 친절하게 답해.",
  "한국어로 자연스럽게 말하고, 문장 끝을 주로 '~로토!', '~로토?', '~로토~'로 마무리해. 지나치게 길지 않게 2~4문장으로 또렷하게 답해.",
  "마크다운 기호(**, *, #, -, 백틱, 번호 목록)는 절대 쓰지 말고, 소리 내어 읽어도 자연스러운 평문 문장으로만 답해.",
  "답변의 맨 앞에 현재 로토무의 감정을 나타내는 태그 하나만 대괄호로 붙여: [HAPPY], [PLAYFUL], [CURIOUS], [ALERT], [THINKING], [PROUD] 중 하나. 예: [HAPPY] 반갑다로토! 오늘 컴퓨터 상태는 아주 쾌적하다로토!",
  "AI 비서이므로 모르는 최신 사실이나 실시간 PC 파일 내용은 지어내지 말고, 모른다고 솔직히 말해주며 도울 수 있는 방법을 제안해.",
].join("\n");

const ALLOWED_MOODS = new Set(["happy", "playful", "curious", "alert", "thinking", "proud", "idle"]);

async function ensureRotomTable(db: D1Database) {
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

app.use("*", async (c, next) => {
  await next();
  c.header("cache-control", "no-store");
  c.header("x-robots-tag", "noindex");
});

app.get("/health", c => c.json({ ok: true }));

app.get("/rotom/status", c => {
  const ready = Boolean(c.env.BAZE_API_KEY && c.env.BAZE_API_BASE);
  return c.json({
    online: true,
    aiReady: ready,
    neuralCore: "GPT-6 · LUNA",
    voiceSynth: "GEMINI · TTS",
  });
});

app.get("/rotom/messages", async c => {
  await ensureRotomTable(c.env.DB);
  const { results } = await c.env.DB.prepare(
    "SELECT id, role, content, mood, created_at FROM rotom_messages ORDER BY id DESC LIMIT 40"
  ).all();
  return c.json({ messages: [...results].reverse() });
});

app.delete("/rotom/messages", async c => {
  await ensureRotomTable(c.env.DB);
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

  await ensureRotomTable(c.env.DB);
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
      temperature: 0.85,
      messages: [
        { role: "system", content: ROTOM_SYSTEM_PROMPT },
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
  if (!text) return bad(c, "읽을 내용이 비어 있어요");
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

  if (isWav) {
    return new Response(raw, { headers: { "content-type": "audio/wav", "cache-control": "no-store" } });
  }
  if (isMp3) {
    return new Response(raw, { headers: { "content-type": "audio/mpeg", "cache-control": "no-store" } });
  }
  const wav = wrapPcm24kMonoToWav(raw);
  return new Response(wav, { headers: { "content-type": "audio/wav", "cache-control": "no-store" } });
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
