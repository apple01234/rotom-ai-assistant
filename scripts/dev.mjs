// 미리보기: 화면(vite, 5173)을 바로 띄우고, 로컬 D1 준비 → wrangler dev(8787, /api)는 그 뒤에 병렬로.
import { execFileSync, spawn } from "node:child_process";
import { chmodSync, existsSync, mkdirSync, rmSync, statSync, unwatchFile, watchFile, writeFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join } from "node:path";

const SECRETS = process.env.BAZE_SECRETS_FILE ?? join(homedir(), ".config/factchat/project.env");
const WORKER_ENV = join(tmpdir(), `baze-worker-env-${process.pid}.env`);

mkdirSync("dist", { recursive: true });
const procs = new Set();
const run = (cmd, args) => {
  const p = spawn(cmd, args, { stdio: "inherit" });
  procs.add(p);
  p.on("exit", () => procs.delete(p));
  return p;
};

function projectSecrets() {
  const vars = {};
  for (const key of [
    "BAZE_API_BASE",
    "BAZE_API_KEY",
    "GPT_SOVITS_URL",
    "GPT_SOVITS_REF_AUDIO",
    "GPT_SOVITS_PROMPT_TEXT",
  ]) {
    if (process.env[key]) vars[key] = process.env[key];
  }
  if (!existsSync(SECRETS)) return vars;
  const out = execFileSync("bash", ["-c", 'set -a; . "$0" >/dev/null 2>&1; env -0', SECRETS], { env: {} });
  for (const entry of out.toString("utf8").split("\0")) {
    const i = entry.indexOf("=");
    if (i <= 0) continue;
    const name = entry.slice(0, i);
    if (["PWD", "SHLVL", "_", "OLDPWD"].includes(name)) continue;
    vars[name] = entry.slice(i + 1);
  }
  return vars;
}

const quote = value => {
  for (const q of ["'", '"', "`"]) if (!value.includes(q)) return q + value + q;
  return JSON.stringify(value);
};

function envFileArgs() {
  const lines = Object.entries(projectSecrets()).map(([k, v]) => `${k}=${quote(v)}`);
  writeFileSync(WORKER_ENV, lines.join("\n") + "\n", { mode: 0o600 });
  chmodSync(WORKER_ENV, 0o600);
  return [".env", ".dev.vars", WORKER_ENV].filter(f => existsSync(f)).flatMap(f => ["--env-file", f]);
}

let api = null;
let stopping = false;
const startApi = () => {
  api = run(process.execPath, [
    "node_modules/wrangler/bin/wrangler.js", "dev", "--ip", "0.0.0.0", "--port", "8787", ...envFileArgs(),
  ]);
  const self = api;
  self.on("exit", () => { if (self === api) api = null; });
};
const restartApi = () => {
  if (stopping) return;
  const old = api;
  if (!old) return startApi();
  api = null;
  old.once("exit", () => { if (!stopping) startApi(); });
  old.kill("SIGTERM");
};

run(process.execPath, ["node_modules/vite/bin/vite.js", "--strictPort"]);
run(process.execPath, ["scripts/db-init.mjs"]).on("exit", code => {
  if (code) console.error(`db-init exited ${code}; starting the API anyway`);
  startApi();
  const stamp = () => (existsSync(SECRETS) ? statSync(SECRETS).mtimeMs : 0);
  let seen = stamp();
  watchFile(SECRETS, { interval: 1000 }, () => {
    const now = stamp();
    if (now === seen) return;
    seen = now;
    console.log("[dev] 환경 변수가 바뀌어 API 를 다시 띄웁니다");
    restartApi();
  });
});
const stop = () => {
  stopping = true;
  unwatchFile(SECRETS);
  for (const p of procs) p.kill("SIGTERM");
  rmSync(WORKER_ENV, { force: true });
  process.exit(0);
};
process.on("SIGINT", stop);
process.on("SIGTERM", stop);
