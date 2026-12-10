"""ROTOM SYSTEM 핵심 엔진: GPT-SoVITS 자동 다운로드(진행바·이어받기)·실행 및 BAZE AI API 연동."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Callable

IS_WINDOWS = os.name == "nt"

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 9880
DEFAULT_BAZE_APP_URL = "https://rotomoo.baze.cloud"
HTTP_USER_AGENT = "RotomSystemLauncher/2.0"

# RVC-Boss/GPT-SoVITS 공식 Windows 통합 팩 (runtime/python.exe + 사전학습 모델 포함)
GPT_SOVITS_WIN_PKG_URL = (
    "https://huggingface.co/lj1995/GPT-SoVITS-windows-package/resolve/main/"
    "GPT-SoVITS-v3lora-20250228.7z?download=true"
)
SEVEN_ZR_URL = "https://www.7-zip.org/a/7zr.exe"

BAZE_LLM_MODELS = [
    ("gpt-6-luna", "GPT-6 Luna (빠른 대화 · 추천)"),
    ("gpt-6.1-sol", "GPT-6.1 Sol (고품질 응답)"),
    ("claude-sonnet-5-5", "Claude Sonnet 5.5 (자연스러운 한국어)"),
]
BAZE_STT_MODEL = "stt-async-v6"

PINNED_EMOTIONS: dict[str, dict[str, str]] = {
    "default": {
        "label": "기본 로토무",
        "file": "rotom_ko_ref.wav",
        "prompt": "자, 얘들아, 이번 포켓 문제는 바로 내가 낼 거다로토! 오늘 이야기에서 나랑 싸우는 상대는 누굴까로토?",
    },
    "happy": {
        "label": "신남",
        "file": "rotom_ko_happy.wav",
        "prompt": "자, 얘들아, 이번 포켓 문제는 바로 내가 낼 거다로토!",
    },
    "curious": {
        "label": "집중",
        "file": "rotom_ko_curious.wav",
        "prompt": "오늘 이야기에서 나랑 싸우는 상대는 누굴까로토?",
    },
    "playful": {
        "label": "장난",
        "file": "rotom_ko_playful.wav",
        "prompt": "지우, 키아웨, 나몰빼미, 피카츄. 정답은 마지막에 알려 줄게로토!",
    },
    "alert": {
        "label": "긴급",
        "file": "rotom_ko_alert.wav",
        "prompt": "난 잘못한 거 없다로토! 두 번째 시즌 제6화, 인어 목걸이 사건에선",
    },
}

PERSONA_GUIDANCE: dict[str, tuple[str, str]] = {
    "classic": (
        "기본 장난꾸러기",
        "성격은 호기심 많고 장난기 넘치면서도 컴퓨터·코딩·일상 질문에 똑똑하고 친절하게 답해. 문장 끝을 주로 '~로토!', '~로토?', '~로토~'로 경쾌하게 마무리해.",
    ),
    "tech": (
        "시스템 분석가",
        "성격은 침착하고 정밀한 AI 시스템 분석가 로토무야. 핵심 정보를 간결하고 논리적으로 브리핑하되, 문장 끝에 가볍게 '~로토.' 또는 '~로토!'를 붙여 개성을 유지해.",
    ),
    "cute": (
        "다정한 파트너",
        "성격은 사용자를 진심으로 응원하는 다정하고 발랄한 파트너 로토무야. 따뜻하고 애교 섞인 말투로 격려하며 문장 끝을 '~로토~', '~로토!'로 부드럽게 마무리해.",
    ),
}


def build_rotom_system_prompt(style: str) -> str:
    _, guidance = PERSONA_GUIDANCE.get(style, PERSONA_GUIDANCE["classic"])
    return "\n".join(
        [
            "너는 사용자의 컴퓨터에 이식된 포켓몬 로토무 AI 데스크톱 비서 'ROTOM SYSTEM'이야.",
            guidance,
            "한국어로 자연스럽게 말하고, 소리 내어 읽기 좋게 1~3문장으로 또렷하게 답해.",
            "마크다운 기호(**, *, #, -, 백틱, 번호 목록)는 절대 쓰지 말고 평문으로만 답해.",
            "답변 맨 앞에 감정을 나타내는 태그 하나만 대괄호로 붙여: [HAPPY], [PLAYFUL], [CURIOUS], [ALERT] 중 하나.",
            "예시: [HAPPY] 반갑다로토! 오늘도 컴퓨터 상태는 아주 쾌적하다로토!",
        ]
    )


def parse_emotion_and_text(raw: str) -> tuple[str, str]:
    text = (raw or "").strip()
    m = re.match(r"^\s*\[([A-Za-z]+)\]\s*", text)
    mood = "happy"
    if m:
        cand = m.group(1).lower()
        if cand in ("happy", "proud"):
            mood = "happy"
        elif cand in ("curious", "thinking"):
            mood = "curious"
        elif cand == "playful":
            mood = "playful"
        elif cand == "alert":
            mood = "alert"
        text = text[m.end() :].strip()
    text = re.sub(r"[*#`]", "", text).strip()
    return mood, text


def get_app_data_dir() -> Path:
    if IS_WINDOWS:
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    d = base / "RotomSystem"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_bundle_base() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(getattr(sys, "_MEIPASS"))
    return Path(__file__).resolve().parent.parent


def get_runtime_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def find_project_root() -> Path | None:
    for c in (get_runtime_dir(), get_runtime_dir().parent, Path.cwd(), Path.cwd().parent):
        if (c / "package.json").exists() and (c / "gpt-sovits").exists():
            return c.resolve()
    return None


def ensure_pinned_refs(project_root: Path | None) -> Path:
    if project_root and (project_root / "gpt-sovits" / "ref" / "rotom_ko_ref.wav").exists():
        return (project_root / "gpt-sovits" / "ref").resolve()

    target_dir = get_app_data_dir() / "ref"
    target_dir.mkdir(parents=True, exist_ok=True)
    for src_dir in (
        get_bundle_base() / "rotom_ref",
        get_bundle_base() / "gpt-sovits" / "ref",
        get_runtime_dir() / "gpt-sovits" / "ref",
    ):
        if not src_dir.exists():
            continue
        for wav in src_dir.glob("rotom_ko_*.wav"):
            dst = target_dir / wav.name
            if not dst.exists() or dst.stat().st_size != wav.stat().st_size:
                shutil.copy2(wav, dst)
        if (target_dir / "rotom_ko_ref.wav").exists():
            break
    return target_dir.resolve()


def find_api_v2_inside(root: Path) -> Path | None:
    if not root.exists():
        return None
    if (root / "api_v2.py").exists():
        return root.resolve()
    try:
        for child in root.iterdir():
            if child.is_dir() and (child / "api_v2.py").exists():
                return child.resolve()
            if child.is_dir():
                for sub in child.iterdir():
                    if sub.is_dir() and (sub / "api_v2.py").exists():
                        return sub.resolve()
    except OSError:
        pass
    return None


def detect_gpt_sovits_dir(project_root: Path | None) -> str:
    managed = get_app_data_dir() / "GPT-SoVITS"
    found_managed = find_api_v2_inside(managed)
    if found_managed:
        return str(found_managed)

    search_roots: list[Path] = []
    if project_root:
        search_roots.extend([project_root, project_root.parent])
    search_roots.extend([get_runtime_dir(), get_runtime_dir().parent, Path.home()])
    for sub in ("Desktop", "Downloads", "Documents", "AI", "Projects"):
        p = Path.home() / sub
        if p.exists():
            search_roots.append(p)
    if IS_WINDOWS:
        for drive in ("C:\\", "D:\\", "E:\\"):
            dp = Path(drive)
            if dp.exists():
                search_roots.append(dp)

    seen: set[str] = set()
    for root in search_roots:
        for direct in (root, root / "GPT-SoVITS"):
            key = str(direct).lower()
            if key in seen:
                continue
            seen.add(key)
            if (direct / "api_v2.py").exists():
                return str(direct.resolve())
        try:
            for child in root.iterdir():
                if not child.is_dir():
                    continue
                if "sovits" in child.name.lower():
                    hit = find_api_v2_inside(child)
                    if hit:
                        return str(hit)
        except OSError:
            continue
    return ""


def detect_sovits_python(sovits_dir: str) -> str:
    if sovits_dir:
        base = Path(sovits_dir)
        for c in (
            base / "runtime" / "python.exe",
            base / "venv" / "Scripts" / "python.exe",
            base / ".venv" / "Scripts" / "python.exe",
            base / "runtime" / "bin" / "python",
            base / "venv" / "bin" / "python",
        ):
            if c.exists():
                return str(c.resolve())
    found = shutil.which("python") or shutil.which("python3")
    if found:
        return found
    return sys.executable if not getattr(sys, "frozen", False) else "python"


def detect_rotom_weights(sovits_dir: str) -> tuple[str, str]:
    if not sovits_dir:
        return "", ""
    base = Path(sovits_dir)
    gpt_w, sovits_w = "", ""
    for folder in ("GPT_weights_v2", "GPT_weights_v2Pro", "GPT_weights_v3", "GPT_weights"):
        d = base / folder
        if d.exists():
            matches = sorted(d.glob("*rotom*.ckpt"), key=lambda p: p.stat().st_mtime, reverse=True)
            if matches:
                gpt_w = str(matches[0].relative_to(base))
                break
    for folder in ("SoVITS_weights_v2", "SoVITS_weights_v2Pro", "SoVITS_weights_v3", "SoVITS_weights"):
        d = base / folder
        if d.exists():
            matches = sorted(d.glob("*rotom*.pth"), key=lambda p: p.stat().st_mtime, reverse=True)
            if matches:
                sovits_w = str(matches[0].relative_to(base))
                break
    return gpt_w, sovits_w


def get_config_path(project_root: Path | None) -> Path:
    if project_root and (project_root / "gpt-sovits").exists():
        return project_root / "gpt-sovits" / "rotom_tts_config.json"
    return get_app_data_dir() / "rotom_tts_config.json"


def save_config(cfg_path: Path, cfg: dict) -> None:
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_or_init_config(project_root: Path | None, ref_dir: Path) -> dict:
    cfg_path = get_config_path(project_root)
    cfg: dict = {}
    if cfg_path.exists():
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        except Exception:
            cfg = {}

    detected_dir = cfg.get("gpt_sovits_dir", "")
    if not detected_dir or detected_dir.startswith("/path/to/") or not (Path(detected_dir) / "api_v2.py").exists():
        detected_dir = detect_gpt_sovits_dir(project_root)

    py_bin = cfg.get("python_bin", "")
    if not py_bin or py_bin == "python" or (detected_dir and not Path(py_bin).exists()):
        py_bin = detect_sovits_python(detected_dir)

    gpt_w = cfg.get("gpt_weights", "")
    sovits_w = cfg.get("sovits_weights", "")
    if detected_dir:
        auto_g, auto_s = detect_rotom_weights(detected_dir)
        if not gpt_w or not (Path(detected_dir) / gpt_w).exists():
            gpt_w = auto_g
        if not sovits_w or not (Path(detected_dir) / sovits_w).exists():
            sovits_w = auto_s

    default_ref = str((ref_dir / "rotom_ko_ref.wav").resolve())
    emotion_refs = {
        key: {
            "ref_audio_path": str((ref_dir / PINNED_EMOTIONS[key]["file"]).resolve()),
            "prompt_text": PINNED_EMOTIONS[key]["prompt"],
        }
        for key in ("happy", "curious", "playful", "alert")
    }

    # BAZE AI 연결 기본값 (배포된 ROTOM SYSTEM 앱에 자동 연결 · 로컬 LLM 미사용)
    baze_base = cfg.get("baze_api_base") or os.environ.get("BAZE_API_BASE", "")
    baze_key = cfg.get("baze_api_key") or os.environ.get("BAZE_API_KEY", "")
    baze_model = cfg.get("baze_model") or "gpt-6-luna"
    baze_app_url = (cfg.get("baze_app_url") or "").strip() or DEFAULT_BAZE_APP_URL

    baze_mode = cfg.get("baze_mode", "app")
    if baze_mode not in ("direct", "app"):
        baze_mode = "app"
    # 이전 버전 기본값(direct + 키 미입력)은 게시된 앱 연결로 자동 전환
    if baze_mode == "direct" and (not baze_base or not baze_key):
        baze_mode = "app"

    merged = {
        "gpt_sovits_dir": detected_dir,
        "python_bin": py_bin,
        "host": cfg.get("host", DEFAULT_HOST),
        "port": int(cfg.get("port", DEFAULT_PORT)),
        "gpt_weights": gpt_w,
        "sovits_weights": sovits_w,
        "ref_audio_path": default_ref,
        "prompt_text": PINNED_EMOTIONS["default"]["prompt"],
        "emotion_refs": emotion_refs,
        "prompt_lang": "ko",
        "text_lang": "ko",
        "speed_factor": float(cfg.get("speed_factor", 1.05)),
        "persona_style": cfg.get("persona_style", "classic"),
        "baze_mode": baze_mode,  # "direct" (BAZE AI API 직접 연결) | "app" (배포된 BAZE 앱 주소)
        "baze_api_base": baze_base,
        "baze_api_key": baze_key,
        "baze_model": baze_model,
        "baze_app_url": baze_app_url,
        "stt_mode": cfg.get("stt_mode", "baze"),  # "baze" (stt-async-v6) | "windows"
        "auto_speak_replies": bool(cfg.get("auto_speak_replies", True)),
        "download_url": cfg.get("download_url") or GPT_SOVITS_WIN_PKG_URL,
    }
    save_config(cfg_path, merged)
    return merged


def http_get(url: str, headers: dict[str, str] | None = None, timeout: float = 15.0) -> tuple[int, bytes]:
    req_headers = {"User-Agent": HTTP_USER_AGENT}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, method="GET", headers=req_headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read()


def http_post_json(
    url: str,
    payload: dict,
    headers: dict[str, str] | None = None,
    timeout: float = 60.0,
) -> tuple[int, bytes]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req_headers = {
        "Content-Type": "application/json; charset=utf-8",
        "User-Agent": HTTP_USER_AGENT,
    }
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=data, method="POST", headers=req_headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read()


def http_post_multipart(
    url: str,
    fields: dict[str, str],
    file_field: str,
    file_path: Path,
    mime_type: str = "audio/wav",
    headers: dict[str, str] | None = None,
    timeout: float = 60.0,
) -> tuple[int, bytes]:
    boundary = f"----RotomBoundary{uuid.uuid4().hex}"
    chunks: list[bytes] = []
    for key, val in fields.items():
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode("utf-8"))
        chunks.append(f"{val}\r\n".encode("utf-8"))

    file_bytes = file_path.read_bytes()
    chunks.append(f"--{boundary}\r\n".encode("utf-8"))
    chunks.append(
        f'Content-Disposition: form-data; name="{file_field}"; filename="{file_path.name}"\r\n'.encode("utf-8")
    )
    chunks.append(f"Content-Type: {mime_type}\r\n\r\n".encode("utf-8"))
    chunks.append(file_bytes)
    chunks.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(chunks)

    req_headers = {
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "User-Agent": HTTP_USER_AGENT,
    }
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=body, method="POST", headers=req_headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read()


def _extract_http_error_message(exc: urllib.error.HTTPError, fallback: str) -> str:
    try:
        raw = exc.read().decode("utf-8", errors="replace")
        parsed = json.loads(raw)
        if isinstance(parsed, dict) and parsed.get("error"):
            return str(parsed["error"])
    except Exception:
        pass
    return fallback


def check_baze_app_status(app_url: str) -> dict:
    base = (app_url or "").strip().rstrip("/")
    if not base:
        raise RuntimeError("BAZE 앱 주소를 입력해 주세요.")
    status, body = http_get(f"{base}/api/rotom/status", timeout=10.0)
    if status >= 400:
        raise RuntimeError("BAZE 앱 상태 확인에 실패했어요.")
    return json.loads(body.decode("utf-8", errors="replace"))


def is_http_alive(base_url: str) -> bool:
    try:
        http_get(f"{base_url}/", timeout=1.5)
        return True
    except urllib.error.HTTPError:
        return True
    except Exception:
        return False


def download_file_with_resume(
    url: str,
    dest: Path,
    progress_cb: Callable[[int, int, float], None] | None = None,
    cancel_event: threading.Event | None = None,
    chunk_size: int = 512 * 1024,
) -> Path:
    """대용량 파일을 이어받기(HTTP Range)와 실시간 진행률 콜백으로 내려받는다."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    existing = part.stat().st_size if part.exists() else 0

    headers = {"User-Agent": "RotomSystemLauncher/2.0"}
    if existing > 0:
        headers["Range"] = f"bytes={existing}-"

    req = urllib.request.Request(url, headers=headers)
    try:
        resp = urllib.request.urlopen(req, timeout=45)
    except urllib.error.HTTPError as e:
        if e.code == 416 and existing > 0:
            part.replace(dest)
            if progress_cb:
                progress_cb(existing, existing, 0.0)
            return dest
        raise

    with resp:
        status = getattr(resp, "status", 200)
        content_len = int(resp.headers.get("Content-Length") or 0)
        if status == 206 and existing > 0:
            total = existing + content_len if content_len else 0
            mode = "ab"
            downloaded = existing
        else:
            total = content_len
            mode = "wb"
            downloaded = 0

        start_t = time.monotonic()
        start_bytes = downloaded
        last_report = 0.0

        with open(part, mode) as fh:
            while True:
                if cancel_event and cancel_event.is_set():
                    raise RuntimeError("다운로드가 사용자에 의해 취소됐어요.")
                buf = resp.read(chunk_size)
                if not buf:
                    break
                fh.write(buf)
                downloaded += len(buf)
                now = time.monotonic()
                if progress_cb and (now - last_report >= 0.15 or (total and downloaded >= total)):
                    elapsed = max(0.05, now - start_t)
                    speed_bps = (downloaded - start_bytes) / elapsed
                    progress_cb(downloaded, total, speed_bps)
                    last_report = now

    if total and downloaded < total:
        raise RuntimeError(f"다운로드가 중간에 끊어졌어요 ({downloaded}/{total} bytes). 다시 시도하면 이어서 받아요.")

    part.replace(dest)
    if progress_cb:
        progress_cb(downloaded, total or downloaded, 0.0)
    return dest


def find_or_download_7z(tools_dir: Path, cancel_event: threading.Event | None = None) -> str:
    for candidate in (
        shutil.which("7z"),
        shutil.which("7za"),
        shutil.which("7zr"),
        r"C:\Program Files\7-Zip\7z.exe",
        r"C:\Program Files (x86)\7-Zip\7z.exe",
        str(tools_dir / "7zr.exe"),
    ):
        if candidate and Path(candidate).exists():
            return str(candidate)
    if not IS_WINDOWS:
        raise RuntimeError("7z 압축 해제 도구가 필요해요.")
    target = tools_dir / "7zr.exe"
    download_file_with_resume(SEVEN_ZR_URL, target, cancel_event=cancel_event)
    return str(target)


def extract_7z_with_progress(
    seven_z_bin: str,
    archive_path: Path,
    dest_dir: Path,
    progress_cb: Callable[[float, str], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> Path:
    """7z/7zr로 압축을 풀며 진행률(%)을 실시간으로 알린다."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    cmd = [seven_z_bin, "x", str(archive_path), f"-o{dest_dir}", "-y", "-bsp1"]
    creationflags = 0x08000000 if IS_WINDOWS else 0
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=creationflags,
    )
    last_pct = 0.0
    if proc.stdout:
        buf = ""
        while True:
            if cancel_event and cancel_event.is_set():
                terminate_process_tree(proc)
                raise RuntimeError("압축 해제가 취소됐어요.")
            ch = proc.stdout.read(1)
            if not ch:
                break
            if ch in ("\r", "\n"):
                m = re.search(r"(\d{1,3})%", buf)
                if m:
                    pct = min(100.0, float(m.group(1)))
                    if pct >= last_pct:
                        last_pct = pct
                        if progress_cb:
                            progress_cb(pct, f"GPT-SoVITS 압축 해제 중... {pct:.0f}%")
                buf = ""
            else:
                buf += ch

    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"GPT-SoVITS 압축 해제 중 오류가 발생했어요 (코드 {rc}). 디스크 여유 공간(약 15GB 이상)을 확인해 주세요.")
    if progress_cb:
        progress_cb(100.0, "GPT-SoVITS 설치 완료!")
    return dest_dir


def terminate_process_tree(proc: subprocess.Popen | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        if IS_WINDOWS:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        else:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
    except Exception:
        pass


def play_wav_file(wav_path: Path) -> None:
    if IS_WINDOWS:
        import winsound

        winsound.PlaySound(str(wav_path), winsound.SND_FILENAME | winsound.SND_ASYNC)
        return
    for cmd in (["aplay", str(wav_path)], ["paplay", str(wav_path)], ["afplay", str(wav_path)]):
        if shutil.which(cmd[0]):
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return


def get_system_memory_percent() -> int:
    if IS_WINDOWS:
        try:
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
            return int(stat.dwMemoryLoad)
        except Exception:
            return 42
    return 42


def get_startup_bat_path() -> Path | None:
    if not IS_WINDOWS:
        return None
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return None
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "RotomGPTSoVITS_AutoStart.bat"


def toggle_windows_startup(enable: bool) -> tuple[bool, str]:
    bat_path = get_startup_bat_path()
    if bat_path is None:
        return False, "Windows 환경에서만 시작 프로그램 등록을 지원해요."
    if not enable:
        if bat_path.exists():
            bat_path.unlink()
        return True, "Windows 시작 시 자동 실행을 해제했어요."
    if getattr(sys, "frozen", False):
        cmd_line = f'start "" "{sys.executable}"'
    else:
        cmd_line = f'start "" "{sys.executable}" "{Path(__file__).resolve().parent / "rotom_launcher.py"}"'
    bat_path.parent.mkdir(parents=True, exist_ok=True)
    bat_path.write_text(f"@echo off\r\nchcp 65001 >nul\r\n{cmd_line}\r\n", encoding="utf-8")
    return True, "Windows 부팅 시 자동 실행에 등록했어요."


class WindowsMicRecorder:
    """Windows 기본 내장 winmm.dll(MCI)로 추가 설치 없이 16kHz 모노 WAV 마이크 녹음."""

    def __init__(self) -> None:
        self.recording = False
        self._alias = "rotom_mic_rec"

    def _mci(self, cmd: str) -> None:
        if not IS_WINDOWS:
            raise RuntimeError("마이크 직접 녹음은 Windows EXE에서 동작해요.")
        import ctypes

        winmm = ctypes.windll.winmm
        buf = ctypes.create_unicode_buffer(512)
        err = winmm.mciSendStringW(cmd, buf, 512, 0)
        if err != 0:
            err_buf = ctypes.create_unicode_buffer(512)
            winmm.mciGetErrorStringW(err, err_buf, 512)
            raise RuntimeError(err_buf.value or f"마이크 오류 (코드 {err})")

    def start(self) -> None:
        if self.recording:
            return
        try:
            self._mci(f"close {self._alias}")
        except Exception:
            pass
        self._mci(f"open new type waveaudio alias {self._alias}")
        self._mci(f"set {self._alias} time format ms bitspersample 16 channels 1 samplespersec 16000")
        self._mci(f"record {self._alias}")
        self.recording = True

    def stop_and_save(self, out_path: Path) -> Path:
        if not self.recording:
            raise RuntimeError("녹음 중이 아니에요.")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        if out_path.exists():
            out_path.unlink()
        try:
            self._mci(f"stop {self._alias}")
            self._mci(f'save {self._alias} "{out_path}"')
        finally:
            try:
                self._mci(f"close {self._alias}")
            except Exception:
                pass
            self.recording = False
        if not out_path.exists() or out_path.stat().st_size < 200:
            raise RuntimeError("녹음된 소리가 너무 짧아요. 마이크가 켜져 있는지 확인해 주세요.")
        return out_path


def windows_speech_recognize_once(timeout_sec: int = 12) -> str:
    if not IS_WINDOWS:
        raise RuntimeError("Windows 내장 음성 인식은 Windows PC에서만 동작해요.")
    ps_script = (
        "Add-Type -AssemblyName System.Speech; "
        "$rec = New-Object System.Speech.Recognition.SpeechRecognitionEngine; "
        "$rec.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar)); "
        "$rec.SetInputToDefaultAudioDevice(); "
        "$res = $rec.Recognize([TimeSpan]::FromSeconds(" + str(timeout_sec) + ")); "
        "if ($res -ne $null) { [Console]::OutputEncoding = [Text.Encoding]::UTF8; Write-Output $res.Text }"
    )
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps_script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_sec + 8,
        creationflags=0x08000000,
        check=False,
    )
    text = (proc.stdout or "").strip()
    if not text:
        raise RuntimeError("Windows 내장 음성 인식에서 문장을 받지 못했어요. BAZE AI 음성 인식을 사용해 주세요.")
    return text


class RotomServiceController:
    def __init__(self, log_fn: Callable[[str], None]):
        self.log = log_fn
        self.sovits_proc: subprocess.Popen | None = None
        self.chat_history: list[dict[str, str]] = []

    def _pipe_logs(self, prefix: str, proc: subprocess.Popen) -> None:
        if proc.stdout is None:
            return
        for raw in proc.stdout:
            line = raw.rstrip()
            if line:
                self.log(f"[{prefix}] {line}")

    def start_sovits(
        self,
        cfg: dict,
        progress_cb: Callable[[float, str], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> bool:
        host = cfg.get("host", DEFAULT_HOST)
        port = int(cfg.get("port", DEFAULT_PORT))
        base_url = f"http://{host}:{port}"

        if is_http_alive(base_url):
            self.log(f"GPT-SoVITS 서버가 이미 켜져 있어요 ({base_url}).")
            if progress_cb:
                progress_cb(94.0, "이미 실행 중인 GPT-SoVITS에 연결 중...")
        else:
            sovits_dir = Path(cfg.get("gpt_sovits_dir", "")).expanduser()
            api_script = sovits_dir / "api_v2.py"
            if not cfg.get("gpt_sovits_dir") or not api_script.exists():
                self.log("[오류] GPT-SoVITS(api_v2.py)를 찾지 못했어요.")
                return False

            py_bin = cfg.get("python_bin") or detect_sovits_python(str(sovits_dir))
            cmd = [py_bin, str(api_script), "-a", host, "-p", str(port)]
            self.log(f"GPT-SoVITS 엔진 기동: {' '.join(cmd)}")
            creationflags = 0x08000000 if IS_WINDOWS else 0
            self.sovits_proc = subprocess.Popen(
                cmd,
                cwd=str(sovits_dir),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=creationflags,
            )
            threading.Thread(target=self._pipe_logs, args=("SoVITS", self.sovits_proc), daemon=True).start()

            for i in range(120):
                if cancel_event and cancel_event.is_set():
                    self.stop_all()
                    return False
                if self.sovits_proc.poll() is not None:
                    self.log("[오류] GPT-SoVITS가 부팅 중 종료됐어요.")
                    return False
                if is_http_alive(base_url):
                    break
                if progress_cb:
                    pct = min(96.0, 90.0 + (i / 120.0) * 6.0)
                    progress_cb(pct, f"GPT-SoVITS 음성 엔진 부팅 중... ({i + 1}초)")
                time.sleep(1.0)
            else:
                self.log("[오류] 120초 안에 GPT-SoVITS 응답이 오지 않았어요.")
                return False

        if progress_cb:
            progress_cb(98.0, "고정 로토무 목소리 모델 연결 중...")

        gpt_w = (cfg.get("gpt_weights") or "").strip()
        sovits_w = (cfg.get("sovits_weights") or "").strip()
        if gpt_w:
            try:
                q = urllib.parse.urlencode({"weights_path": gpt_w})
                http_get(f"{base_url}/set_gpt_weights?{q}", timeout=30.0)
                self.log(f"GPT 로토무 가중치 로드 완료: {gpt_w}")
            except Exception as exc:
                self.log(f"[참고] GPT 가중치 생략 (기본 모델 + 고정 참조 음성 사용): {exc}")
        if sovits_w:
            try:
                q = urllib.parse.urlencode({"weights_path": sovits_w})
                http_get(f"{base_url}/set_sovits_weights?{q}", timeout=30.0)
                self.log(f"SoVITS 로토무 가중치 로드 완료: {sovits_w}")
            except Exception as exc:
                self.log(f"[참고] SoVITS 가중치 생략 (기본 모델 + 고정 참조 음성 사용): {exc}")

        if progress_cb:
            progress_cb(100.0, "GPT-SoVITS 준비 완료! ROTOM SYSTEM을 엽니다...")
        return True

    def transcribe_audio_baze(self, cfg: dict, wav_path: Path) -> str:
        """BAZE AI API(stt-async-v6) 또는 BAZE 배포 앱(/api/rotom/stt)으로 한국어 음성 인식."""
        mode = cfg.get("baze_mode", "app")
        if mode == "app":
            app_url = (cfg.get("baze_app_url") or DEFAULT_BAZE_APP_URL).strip().rstrip("/")
            if not app_url:
                raise RuntimeError("⚙ BAZE AI 설정에서 BAZE 앱 주소를 먼저 입력해 주세요.")
            try:
                status, body = http_post_multipart(
                    f"{app_url}/api/rotom/stt",
                    fields={},
                    file_field="audio",
                    file_path=wav_path,
                    timeout=60.0,
                )
            except urllib.error.HTTPError as e:
                raise RuntimeError(
                    _extract_http_error_message(e, "음성 인식 요청을 완료하지 못했어요. 잠시 뒤 다시 시도해 주세요.")
                ) from e
            except Exception as e:
                raise RuntimeError("BAZE 앱에 연결하지 못했어요. 인터넷 연결과 앱 주소를 확인해 주세요.") from e
            data = json.loads(body.decode("utf-8", errors="replace"))
            if status >= 400 or not data.get("text"):
                raise RuntimeError(data.get("error") or "음성을 텍스트로 바꾸지 못했어요.")
            return str(data["text"]).strip()

        base = (cfg.get("baze_api_base") or "").strip().rstrip("/")
        key = (cfg.get("baze_api_key") or "").strip()
        if not base or not key:
            raise RuntimeError("⚙ BAZE AI 설정에서 BAZE API 주소와 API 키를 먼저 입력해 주세요.")

        headers = {"Authorization": f"Bearer {key}"}
        status, body = http_post_multipart(
            f"{base}/audio/transcriptions/",
            fields={"model": BAZE_STT_MODEL, "language_hints": "ko"},
            file_field="file",
            file_path=wav_path,
            headers=headers,
            timeout=45.0,
        )
        if status >= 400:
            raise RuntimeError("BAZE 음성 인식 요청을 시작하지 못했어요. API 키와 주소를 확인해 주세요.")

        init_json = json.loads(body.decode("utf-8", errors="replace"))
        if init_json.get("text") and (not init_json.get("operation_id") or init_json.get("status") == "completed"):
            return str(init_json["text"]).strip()

        op_id = init_json.get("operation_id") or init_json.get("id")
        if not op_id:
            raise RuntimeError("음성 인식 작업 번호를 받지 못했어요.")

        for _ in range(25):
            time.sleep(0.75)
            p_status, p_body = http_get(
                f"{base}/audio/transcriptions/{urllib.parse.quote(str(op_id), safe='')}/",
                headers=headers,
                timeout=20.0,
            )
            if p_status >= 400:
                continue
            poll = json.loads(p_body.decode("utf-8", errors="replace"))
            st = poll.get("status")
            if st in ("completed", "succeeded"):
                txt = str(poll.get("text") or "").strip()
                if txt:
                    return txt
                raise RuntimeError("인식된 문장이 비어 있어요. 조금 더 또렷하게 말해 주세요.")
            if st == "failed":
                raise RuntimeError("음성 인식에 실패했어요. 다시 시도해 주세요.")

        raise RuntimeError("음성 인식 시간이 초과됐어요. 짧게 다시 말씀해 주세요.")

    def ask_rotom_baze(self, cfg: dict, user_message: str) -> tuple[str, str]:
        """BAZE AI API(직접 연결 또는 BAZE 앱 연결)로 로토무 답변과 감정을 받아온다."""
        mode = cfg.get("baze_mode", "app")
        if mode == "app":
            app_url = (cfg.get("baze_app_url") or DEFAULT_BAZE_APP_URL).strip().rstrip("/")
            if not app_url:
                raise RuntimeError("⚙ BAZE AI 설정에서 BAZE 앱 주소를 먼저 입력해 주세요.")
            try:
                status, body = http_post_json(f"{app_url}/api/rotom/chat", {"message": user_message}, timeout=60.0)
            except urllib.error.HTTPError as e:
                raise RuntimeError(
                    _extract_http_error_message(e, "BAZE 앱과 통신하지 못했어요. 잠시 뒤 다시 시도해 주세요.")
                ) from e
            except Exception as e:
                raise RuntimeError("BAZE 앱에 연결하지 못했어요. 인터넷 연결과 앱 주소를 확인해 주세요.") from e
            if status >= 400:
                raise RuntimeError("BAZE 앱과 통신하지 못했어요. 앱 주소를 확인해 주세요.")
            mood = "happy"
            assembled = ""
            for line in body.decode("utf-8", errors="replace").splitlines():
                line = line.strip()
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if not payload or payload == "[DONE]":
                    continue
                try:
                    evt = json.loads(payload)
                    if evt.get("error"):
                        raise RuntimeError(evt["error"])
                    if evt.get("mood"):
                        mood = str(evt["mood"]).lower()
                    if evt.get("delta"):
                        assembled += str(evt["delta"])
                except json.JSONDecodeError:
                    continue
            if not assembled.strip():
                raise RuntimeError("BAZE 앱에서 빈 답변이 왔어요.")
            return mood, assembled.strip()

        base = (cfg.get("baze_api_base") or "").strip().rstrip("/")
        key = (cfg.get("baze_api_key") or "").strip()
        model = (cfg.get("baze_model") or "gpt-6-luna").strip()
        if not base or not key:
            raise RuntimeError("⚙ BAZE AI 설정에서 BAZE API 주소와 API 키를 입력해 주세요.")

        style = cfg.get("persona_style", "classic")
        messages = [
            {"role": "system", "content": build_rotom_system_prompt(style)},
            *self.chat_history[-12:],
            {"role": "user", "content": user_message},
        ]
        try:
            status, body = http_post_json(
                f"{base}/chat/completions",
                {
                    "model": model,
                    "messages": messages,
                    "temperature": 0.6 if style == "tech" else 0.85,
                    "max_tokens": 350,
                    "stream": False,
                },
                headers={"Authorization": f"Bearer {key}"},
                timeout=60.0,
            )
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise RuntimeError("BAZE API 키 인증에 실패했어요. ⚙ BAZE AI 설정에서 키를 다시 확인해 주세요.") from e
            raise RuntimeError("AI 요청을 완료하지 못했어요. 잠시 뒤 다시 시도해 주세요.") from e
        except Exception as e:
            raise RuntimeError("BAZE AI에 연결하지 못했어요. 인터넷 연결과 API 주소를 확인해 주세요.") from e

        if status >= 400:
            raise RuntimeError("AI 요청을 완료하지 못했어요. 잠시 뒤 다시 시도해 주세요.")

        data = json.loads(body.decode("utf-8", errors="replace"))
        raw_reply = str(data.get("choices", [{}])[0].get("message", {}).get("content", "")).strip()
        if not raw_reply:
            raise RuntimeError("AI가 빈 답변을 돌려줬어요.")
        mood, reply_text = parse_emotion_and_text(raw_reply)
        self.chat_history.append({"role": "user", "content": user_message})
        self.chat_history.append({"role": "assistant", "content": reply_text})
        self.chat_history = self.chat_history[-20:]
        return mood, reply_text

    def synthesize(self, cfg: dict, text: str, emotion: str = "default") -> Path:
        host = cfg.get("host", DEFAULT_HOST)
        port = int(cfg.get("port", DEFAULT_PORT))
        base_url = f"http://{host}:{port}"

        ref_path = cfg["ref_audio_path"]
        prompt_text = cfg["prompt_text"]
        norm = "happy" if emotion == "proud" else "curious" if emotion == "thinking" else emotion
        if norm in cfg.get("emotion_refs", {}):
            er = cfg["emotion_refs"][norm]
            if er.get("ref_audio_path"):
                ref_path = er["ref_audio_path"]
                prompt_text = er.get("prompt_text") or prompt_text

        payload = {
            "text": text.strip(),
            "text_lang": cfg.get("text_lang", "ko"),
            "ref_audio_path": ref_path,
            "prompt_lang": cfg.get("prompt_lang", "ko"),
            "prompt_text": prompt_text,
            "text_split_method": "cut5",
            "batch_size": 1,
            "media_type": "wav",
            "streaming_mode": False,
            "speed_factor": float(cfg.get("speed_factor", 1.05)),
        }
        status, wav_bytes = http_post_json(f"{base_url}/tts", payload, timeout=60.0)
        if status != 200 or len(wav_bytes) < 100:
            raise RuntimeError(f"GPT-SoVITS 음성 합성 오류 (HTTP {status})")

        out_dir = get_app_data_dir() / "outputs"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / "rotom_latest.wav"
        out_path.write_bytes(wav_bytes)
        return out_path

    def stop_all(self) -> None:
        if self.sovits_proc:
            self.log("GPT-SoVITS 엔진을 안전하게 종료하는 중...")
            terminate_process_tree(self.sovits_proc)
            self.sovits_proc = None
