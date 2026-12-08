#!/usr/bin/env python3
"""
ROTOM SYSTEM — GPT-SoVITS 자동 실행 & 로토무 AI 음성 비서 데스크톱 런처
- Windows EXE(PyInstaller) 또는 Python 스크립트로 바로 실행 가능
- 내 PC의 GPT-SoVITS 폴더와 runtime/python.exe를 자동 탐색해 api_v2.py 자동 기동
- 첨부한 한국어 로토무 고정 참조 음성(기본 + 감정 4종) 내장 및 자동 연결
- 웹 브라우저 없이 EXE 안에서 마이크 음성 질문(STT) / 채팅 → 로토무 AI 응답 → 감정별 GPT-SoVITS 발화까지 원스톱 실행
- 로컬 Ollama(무료·키 없음) 또는 OpenAI 호환 AI API 선택 지원
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import webbrowser
from pathlib import Path
from typing import Callable

IS_WINDOWS = os.name == "nt"

APP_NAME = "ROTOM SYSTEM · 데스크톱 AI 음성 비서"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 9880
HUD_PORT = 5173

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
        "label": "호기심",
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

AI_PRESETS: dict[str, dict[str, str]] = {
    "ollama": {
        "label": "로컬 Ollama (무료·키 불필요)",
        "base_url": "http://127.0.0.1:11434/v1",
        "model": "qwen2.5:7b",
        "stt_url": "",
        "stt_model": "whisper-1",
    },
    "openai": {
        "label": "OpenAI (GPT + Whisper STT)",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "stt_url": "https://api.openai.com/v1",
        "stt_model": "whisper-1",
    },
    "gemini": {
        "label": "Google Gemini (OpenAI 호환)",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "model": "gemini-2.5-flash",
        "stt_url": "",
        "stt_model": "whisper-1",
    },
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
    mood = "default"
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
    candidates = [
        get_runtime_dir(),
        get_runtime_dir().parent,
        Path.cwd(),
        Path.cwd().parent,
    ]
    for c in candidates:
        if (c / "package.json").exists() and (c / "gpt-sovits").exists():
            return c.resolve()
    return None


def ensure_pinned_refs(project_root: Path | None) -> Path:
    """고정 로토무 참조 음성 폴더를 확보한다 (저장소 내 폴더 우선, 없으면 EXE 내장 파일 추출)."""
    if project_root and (project_root / "gpt-sovits" / "ref" / "rotom_ko_ref.wav").exists():
        return (project_root / "gpt-sovits" / "ref").resolve()

    target_dir = get_app_data_dir() / "ref"
    target_dir.mkdir(parents=True, exist_ok=True)

    bundle_sources = [
        get_bundle_base() / "rotom_ref",
        get_bundle_base() / "gpt-sovits" / "ref",
        get_runtime_dir() / "gpt-sovits" / "ref",
    ]
    for src_dir in bundle_sources:
        if not src_dir.exists():
            continue
        for wav in src_dir.glob("rotom_ko_*.wav"):
            dst = target_dir / wav.name
            if not dst.exists() or dst.stat().st_size != wav.stat().st_size:
                shutil.copy2(wav, dst)
        if (target_dir / "rotom_ko_ref.wav").exists():
            break

    return target_dir.resolve()


def detect_gpt_sovits_dir(project_root: Path | None) -> str:
    """내 PC에 설치된 GPT-SoVITS 폴더(api_v2.py 포함)를 자동으로 탐색한다."""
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
                name_low = child.name.lower()
                if "gpt-sovits" in name_low or "gptsovits" in name_low or "sovits" in name_low:
                    if (child / "api_v2.py").exists():
                        return str(child.resolve())
                    nested = child / "GPT-SoVITS"
                    if (nested / "api_v2.py").exists():
                        return str(nested.resolve())
        except OSError:
            continue
    return ""


def detect_sovits_python(sovits_dir: str) -> str:
    """GPT-SoVITS 통합 팩의 내장 runtime/python.exe 또는 가상환경 python을 찾는다."""
    if sovits_dir:
        base = Path(sovits_dir)
        candidates = [
            base / "runtime" / "python.exe",
            base / "venv" / "Scripts" / "python.exe",
            base / ".venv" / "Scripts" / "python.exe",
            base / "conda" / "python.exe",
            base / "runtime" / "bin" / "python",
            base / "venv" / "bin" / "python",
            base / ".venv" / "bin" / "python",
        ]
        for c in candidates:
            if c.exists():
                return str(c.resolve())
    found = shutil.which("python") or shutil.which("python3")
    if found:
        return found
    return sys.executable if not getattr(sys, "frozen", False) else "python"


def detect_rotom_weights(sovits_dir: str) -> tuple[str, str]:
    """GPT-SoVITS 폴더 안에 학습된 로토무 가중치(rotom*.ckpt / .pth)가 있으면 자동 선택한다."""
    if not sovits_dir:
        return "", ""
    base = Path(sovits_dir)
    gpt_w = ""
    sovits_w = ""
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


def load_or_init_config(project_root: Path | None, ref_dir: Path) -> dict:
    cfg_path = get_config_path(project_root)
    cfg: dict = {}
    if cfg_path.exists():
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        except Exception:
            cfg = {}

    detected_dir = cfg.get("gpt_sovits_dir", "")
    if not detected_dir or detected_dir.startswith("/path/to/") or not Path(detected_dir).exists():
        detected_dir = detect_gpt_sovits_dir(project_root)

    py_bin = cfg.get("python_bin", "")
    if not py_bin or py_bin == "python":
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
    emotion_refs = {}
    for key in ("happy", "curious", "playful", "alert"):
        meta = PINNED_EMOTIONS[key]
        emotion_refs[key] = {
            "ref_audio_path": str((ref_dir / meta["file"]).resolve()),
            "prompt_text": meta["prompt"],
        }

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
        "auto_start_on_open": bool(cfg.get("auto_start_on_open", True)),
        "launch_hud_app": bool(cfg.get("launch_hud_app", False)),
        # AI Chat + STT settings (saved only on user's local PC)
        "persona_style": cfg.get("persona_style", "classic"),
        "ai_base_url": cfg.get("ai_base_url", AI_PRESETS["ollama"]["base_url"]),
        "ai_api_key": cfg.get("ai_api_key", ""),
        "ai_model": cfg.get("ai_model", AI_PRESETS["ollama"]["model"]),
        "stt_mode": cfg.get("stt_mode", "api"),  # "api" (Whisper OpenAI-compatible) | "windows"
        "stt_base_url": cfg.get("stt_base_url", ""),
        "stt_model": cfg.get("stt_model", "whisper-1"),
        "auto_speak_replies": bool(cfg.get("auto_speak_replies", True)),
    }
    save_config(cfg_path, merged)
    return merged


def save_config(cfg_path: Path, cfg: dict) -> None:
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def http_get(url: str, timeout: float = 10.0) -> tuple[int, bytes]:
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read()


def http_post_json(
    url: str,
    payload: dict,
    headers: dict[str, str] | None = None,
    timeout: float = 45.0,
) -> tuple[int, bytes]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req_headers = {"Content-Type": "application/json; charset=utf-8"}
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
    timeout: float = 45.0,
) -> tuple[int, bytes]:
    """외부 패키지 없이 순수 표준 라이브러리로 multipart/form-data WAV 업로드를 보낸다."""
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

    req_headers = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=body, method="POST", headers=req_headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read()


def is_http_alive(base_url: str) -> bool:
    try:
        http_get(f"{base_url}/", timeout=1.5)
        return True
    except urllib.error.HTTPError:
        return True
    except Exception:
        return False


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


def open_desktop_app_window(url: str) -> None:
    if IS_WINDOWS:
        candidates = [
            Path(os.environ.get("PROGRAMFILES(X86)", "")) / "Microsoft/Edge/Application/msedge.exe",
            Path(os.environ.get("PROGRAMFILES", "")) / "Microsoft/Edge/Application/msedge.exe",
            Path(os.environ.get("PROGRAMFILES", "")) / "Google/Chrome/Application/chrome.exe",
            Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe",
        ]
        for exe in candidates:
            if exe.exists():
                subprocess.Popen([str(exe), f"--app={url}", "--window-size=1400,880"])
                return
    webbrowser.open(url)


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
        cmd_line = f'start "" "{sys.executable}" --auto'
    else:
        cmd_line = f'start "" "{sys.executable}" "{Path(__file__).resolve()}" --auto'

    bat_path.parent.mkdir(parents=True, exist_ok=True)
    bat_path.write_text(f"@echo off\r\nchcp 65001 >nul\r\n{cmd_line}\r\n", encoding="utf-8")
    return True, f"Windows 시작 시 자동 실행에 등록했어요: {bat_path.name}"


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
            raise RuntimeError(err_buf.value or f"MCI 오류 코드 {err}")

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
            raise RuntimeError("녹음된 소리가 너무 짧아요. 마이크가 연결돼 있는지 확인해 주세요.")
        return out_path


def windows_speech_recognize_once(timeout_sec: int = 12) -> str:
    """Windows 기본 Speech Recognition으로 한 문장을 인식한다 (API 키 없을 때 폴백)."""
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
        err = (proc.stderr or "").strip()
        raise RuntimeError(
            "Windows 내장 음성 인식에서 문장을 받지 못했어요. 한국어 음성 팩이 없다면 설정에서 Whisper STT 주소를 사용해 주세요."
            + (f" ({err[:120]})" if err else "")
        )
    return text


class RotomServiceController:
    def __init__(self, log_fn: Callable[[str], None]):
        self.log = log_fn
        self.sovits_proc: subprocess.Popen | None = None
        self.hud_proc: subprocess.Popen | None = None
        self.chat_history: list[dict[str, str]] = []

    def _pipe_logs(self, prefix: str, proc: subprocess.Popen) -> None:
        if proc.stdout is None:
            return
        for raw in proc.stdout:
            line = raw.rstrip()
            if line:
                self.log(f"[{prefix}] {line}")

    def start_sovits(self, cfg: dict) -> bool:
        host = cfg.get("host", DEFAULT_HOST)
        port = int(cfg.get("port", DEFAULT_PORT))
        base_url = f"http://{host}:{port}"

        if is_http_alive(base_url):
            self.log(f"GPT-SoVITS 서버가 이미 실행 중이에요 ({base_url}). 바로 연결할게요.")
        else:
            sovits_dir = Path(cfg.get("gpt_sovits_dir", "")).expanduser()
            api_script = sovits_dir / "api_v2.py"
            if not cfg.get("gpt_sovits_dir") or not api_script.exists():
                self.log("[안내] GPT-SoVITS 폴더(api_v2.py)를 설정 탭에서 먼저 지정해 주세요.")
                return False

            py_bin = cfg.get("python_bin") or detect_sovits_python(str(sovits_dir))
            cmd = [py_bin, str(api_script), "-a", host, "-p", str(port)]
            self.log(f"GPT-SoVITS 자동 실행 중: {' '.join(cmd)}")

            creationflags = 0x08000000 if IS_WINDOWS else 0
            try:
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
            except Exception as exc:
                self.log(f"[오류] GPT-SoVITS 실행 실패: {exc}")
                return False

            threading.Thread(
                target=self._pipe_logs,
                args=("SoVITS", self.sovits_proc),
                daemon=True,
            ).start()

            self.log("GPT-SoVITS 서버가 열리기를 기다리는 중... (최대 90초)")
            for _ in range(90):
                if self.sovits_proc.poll() is not None:
                    self.log("[오류] GPT-SoVITS가 준비 전에 종료됐어요. 로그를 확인해 주세요.")
                    return False
                if is_http_alive(base_url):
                    break
                time.sleep(1.0)
            else:
                self.log("[오류] 90초 안에 GPT-SoVITS 응답이 오지 않았어요.")
                return False

            self.log(f"GPT-SoVITS 서버 준비 완료! ({base_url})")

        gpt_w = (cfg.get("gpt_weights") or "").strip()
        sovits_w = (cfg.get("sovits_weights") or "").strip()
        if gpt_w:
            try:
                q = urllib.parse.urlencode({"weights_path": gpt_w})
                status, _ = http_get(f"{base_url}/set_gpt_weights?{q}", timeout=30.0)
                self.log(f"GPT 로토무 가중치 적용 완료 ({status}): {gpt_w}")
            except Exception as exc:
                self.log(f"[참고] GPT 가중치 적용 건너뜀 (기본 v2 + 고정 참조 음성 사용): {exc}")
        if sovits_w:
            try:
                q = urllib.parse.urlencode({"weights_path": sovits_w})
                status, _ = http_get(f"{base_url}/set_sovits_weights?{q}", timeout=30.0)
                self.log(f"SoVITS 로토무 가중치 적용 완료 ({status}): {sovits_w}")
            except Exception as exc:
                self.log(f"[참고] SoVITS 가중치 적용 건너뜀 (기본 v2 + 고정 참조 음성 사용): {exc}")

        return True

    def transcribe_audio(self, cfg: dict, wav_path: Path) -> str:
        """녹음된 WAV를 OpenAI 호환 Whisper STT 엔드포인트로 텍스트 변환한다."""
        stt_base = (cfg.get("stt_base_url") or cfg.get("ai_base_url") or "").strip().rstrip("/")
        if not stt_base:
            raise RuntimeError("음성 인식(STT) 주소가 비어 있어요. 설정 탭에서 확인해 주세요.")

        endpoint = stt_base if stt_base.endswith("/audio/transcriptions") else f"{stt_base}/audio/transcriptions"
        headers: dict[str, str] = {}
        api_key = (cfg.get("ai_api_key") or "").strip()
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        status, body = http_post_multipart(
            endpoint,
            fields={
                "model": (cfg.get("stt_model") or "whisper-1").strip(),
                "language": "ko",
            },
            file_field="file",
            file_path=wav_path,
            headers=headers,
            timeout=45.0,
        )
        if status >= 400:
            raise RuntimeError(f"STT 요청 오류 (HTTP {status})")
        parsed = json.loads(body.decode("utf-8", errors="replace"))
        text = (parsed.get("text") or "").strip()
        if not text:
            raise RuntimeError("음성을 글자로 바꾸지 못했어요. 조금 더 또렷하게 말해 주세요.")
        return text

    def ask_rotom_ai(self, cfg: dict, user_message: str) -> tuple[str, str]:
        """OpenAI 호환 AI(Ollama 로컬 / OpenAI / Gemini)에 질문하고 (감정, 로토무 대사)를 받는다."""
        base = (cfg.get("ai_base_url") or "").strip().rstrip("/")
        model = (cfg.get("ai_model") or "").strip()
        if not base or not model:
            raise RuntimeError("AI 주소와 모델 이름을 설정 탭에서 먼저 입력해 주세요.")

        endpoint = base if base.endswith("/chat/completions") else f"{base}/chat/completions"
        headers: dict[str, str] = {}
        api_key = (cfg.get("ai_api_key") or "").strip()
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        style = cfg.get("persona_style", "classic")
        messages = [
            {"role": "system", "content": build_rotom_system_prompt(style)},
            *self.chat_history[-12:],
            {"role": "user", "content": user_message},
        ]

        try:
            status, body = http_post_json(
                endpoint,
                {
                    "model": model,
                    "messages": messages,
                    "temperature": 0.6 if style == "tech" else 0.85,
                    "max_tokens": 350,
                    "stream": False,
                },
                headers=headers,
                timeout=60.0,
            )
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")[:180]
            raise RuntimeError(f"AI 응답 오류 (HTTP {e.code}): {detail}") from e
        except Exception as e:
            raise RuntimeError(
                f"AI 서버({base})에 연결하지 못했어요. Ollama가 켜져 있는지 또는 API 키·주소를 확인해 주세요. ({e})"
            ) from e

        if status >= 400:
            raise RuntimeError(f"AI 요청 실패 (HTTP {status})")

        data = json.loads(body.decode("utf-8", errors="replace"))
        raw_reply = (
            data.get("choices", [{}])[0]
            .get("message", {})
            .get("content", "")
            .strip()
        )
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
        if emotion != "default" and emotion in cfg.get("emotion_refs", {}):
            er = cfg["emotion_refs"][emotion]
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
            raise RuntimeError(f"음성 합성 응답 오류 (HTTP {status}, {len(wav_bytes)} bytes)")

        out_dir = get_app_data_dir() / "outputs"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / "rotom_latest.wav"
        out_path.write_bytes(wav_bytes)
        return out_path

    def start_hud_app(self, project_root: Path | None) -> bool:
        hud_url = f"http://127.0.0.1:{HUD_PORT}"
        if is_http_alive(hud_url):
            self.log(f"ROTOM HUD 앱이 이미 켜져 있어요 ({hud_url}). 창을 열게요.")
            open_desktop_app_window(hud_url)
            return True

        if not project_root or not (project_root / "package.json").exists():
            self.log("[안내] 현재 폴더에 ROTOM HUD 프로젝트(package.json)가 없어 단독 데스크톱 모드로 동작해요.")
            return False

        npm_bin = shutil.which("npm.cmd" if IS_WINDOWS else "npm") or "npm"
        creationflags = 0x08000000 if IS_WINDOWS else 0
        if not (project_root / "node_modules").exists():
            self.log("처음 실행이라 ROTOM HUD 패키지를 설치하고 있어요...")
            subprocess.run([npm_bin, "install"], cwd=str(project_root), creationflags=creationflags, check=False)

        self.log("ROTOM HUD 데스크톱 창을 준비하는 중...")
        self.hud_proc = subprocess.Popen(
            [npm_bin, "run", "dev"],
            cwd=str(project_root),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=creationflags,
        )
        threading.Thread(target=self._pipe_logs, args=("HUD", self.hud_proc), daemon=True).start()

        for _ in range(45):
            if is_http_alive(hud_url):
                self.log(f"ROTOM HUD 준비 완료! 데스크톱 앱 창을 열어요 ({hud_url})")
                open_desktop_app_window(hud_url)
                return True
            time.sleep(1.0)
        self.log("[오류] ROTOM HUD 앱이 45초 안에 열리지 않았어요.")
        return False

    def stop_all(self) -> None:
        if self.sovits_proc:
            self.log("GPT-SoVITS 서버를 안전하게 종료하는 중...")
            terminate_process_tree(self.sovits_proc)
            self.sovits_proc = None
        if self.hud_proc:
            self.log("ROTOM HUD 앱을 종료하는 중...")
            terminate_process_tree(self.hud_proc)
            self.hud_proc = None


def run_gui(auto_start_cli: bool = False) -> int:
    import tkinter as tk
    from tkinter import filedialog, messagebox, scrolledtext, ttk

    project_root = find_project_root()
    ref_dir = ensure_pinned_refs(project_root)
    cfg_path = get_config_path(project_root)
    cfg = load_or_init_config(project_root, ref_dir)

    root = tk.Tk()
    root.title(APP_NAME)
    root.geometry("880x760")
    root.minsize(780, 660)
    root.configure(bg="#06101d")

    font_family = "Malgun Gothic" if IS_WINDOWS else "Sans"

    style = ttk.Style()
    try:
        style.theme_use("clam")
    except Exception:
        pass
    style.configure("TNotebook", background="#06101d", borderwidth=0)
    style.configure(
        "TNotebook.Tab",
        background="#0d1d33",
        foreground="#94a3b8",
        padding=(14, 7),
        font=(font_family, 9, "bold"),
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", "#133252")],
        foreground=[("selected", "#67e8f9")],
    )

    # Top Header Bar
    header = tk.Frame(root, bg="#0a182b", highlightthickness=1, highlightbackground="#1d4d6b")
    header.pack(fill="x", padx=14, pady=(12, 6))

    tk.Label(
        header,
        text="⚡ ROTOM SYSTEM · AI 음성 비서 & GPT-SoVITS 자동 실행기",
        bg="#0a182b",
        fg="#67e8f9",
        font=(font_family, 12, "bold"),
    ).pack(side="left", padx=12, pady=9)

    status_var = tk.StringVar(value="대기 중")
    status_lbl = tk.Label(
        header,
        textvariable=status_var,
        bg="#112740",
        fg="#fde68a",
        font=(font_family, 9, "bold"),
        padx=10,
        pady=4,
    )
    status_lbl.pack(side="right", padx=12, pady=7)

    # Pinned Voice Banner + Quick Start Controls
    top_strip = tk.Frame(root, bg="#22140b", highlightthickness=1, highlightbackground="#c2571a")
    top_strip.pack(fill="x", padx=14, pady=(0, 8))

    tk.Label(
        top_strip,
        text="🔒 고정 한국어 로토무 목소리 탑재됨 (기본 + 감정 4종)",
        bg="#22140b",
        fg="#fed7aa",
        font=(font_family, 9, "bold"),
    ).pack(side="left", padx=10, pady=6)

    # Shared state variables for settings
    dir_var = tk.StringVar(value=cfg.get("gpt_sovits_dir", ""))
    py_var = tk.StringVar(value=cfg.get("python_bin", ""))
    port_var = tk.StringVar(value=str(cfg.get("port", DEFAULT_PORT)))
    gpt_w_var = tk.StringVar(value=cfg.get("gpt_weights", ""))
    sovits_w_var = tk.StringVar(value=cfg.get("sovits_weights", ""))
    auto_open_var = tk.BooleanVar(value=bool(cfg.get("auto_start_on_open", True)))
    launch_hud_var = tk.BooleanVar(value=bool(cfg.get("launch_hud_app", False)))
    startup_bat = get_startup_bat_path()
    win_startup_var = tk.BooleanVar(value=bool(startup_bat and startup_bat.exists()))

    persona_var = tk.StringVar(value=cfg.get("persona_style", "classic"))
    ai_url_var = tk.StringVar(value=cfg.get("ai_base_url", AI_PRESETS["ollama"]["base_url"]))
    ai_key_var = tk.StringVar(value=cfg.get("ai_api_key", ""))
    ai_model_var = tk.StringVar(value=cfg.get("ai_model", AI_PRESETS["ollama"]["model"]))
    stt_mode_var = tk.StringVar(value=cfg.get("stt_mode", "api"))
    stt_url_var = tk.StringVar(value=cfg.get("stt_base_url", ""))
    stt_model_var = tk.StringVar(value=cfg.get("stt_model", "whisper-1"))
    auto_speak_var = tk.BooleanVar(value=bool(cfg.get("auto_speak_replies", True)))

    def collect_cfg() -> dict:
        cfg["gpt_sovits_dir"] = dir_var.get().strip()
        cfg["python_bin"] = py_var.get().strip() or detect_sovits_python(cfg["gpt_sovits_dir"])
        try:
            cfg["port"] = int(port_var.get().strip())
        except ValueError:
            cfg["port"] = DEFAULT_PORT
        cfg["gpt_weights"] = gpt_w_var.get().strip()
        cfg["sovits_weights"] = sovits_w_var.get().strip()
        cfg["auto_start_on_open"] = bool(auto_open_var.get())
        cfg["launch_hud_app"] = bool(launch_hud_var.get())
        cfg["persona_style"] = persona_var.get()
        cfg["ai_base_url"] = ai_url_var.get().strip()
        cfg["ai_api_key"] = ai_key_var.get().strip()
        cfg["ai_model"] = ai_model_var.get().strip()
        cfg["stt_mode"] = stt_mode_var.get()
        cfg["stt_base_url"] = stt_url_var.get().strip()
        cfg["stt_model"] = stt_model_var.get().strip() or "whisper-1"
        cfg["auto_speak_replies"] = bool(auto_speak_var.get())
        save_config(cfg_path, cfg)
        return cfg

    # Tabs container
    notebook = ttk.Notebook(root)
    notebook.pack(fill="both", expand=True, padx=14, pady=(0, 8))

    tab_chat = tk.Frame(notebook, bg="#071324")
    tab_tts = tk.Frame(notebook, bg="#071324")
    tab_cfg = tk.Frame(notebook, bg="#071324")
    notebook.add(tab_chat, text=" 💬 로토무 AI 대화 (음성/채팅) ")
    notebook.add(tab_tts, text=" 🔊 문장 그대로 읽기 ")
    notebook.add(tab_cfg, text=" ⚙ GPT-SoVITS · AI 설정 ")

    # Bottom collapsible/compact system log
    log_frame = tk.LabelFrame(
        root,
        text=" 실행 로그 ",
        bg="#0a182b",
        fg="#7dd3fc",
        font=(font_family, 8, "bold"),
        bd=1,
        relief="groove",
        padx=8,
        pady=4,
    )
    log_frame.pack(fill="x", padx=14, pady=(0, 10))

    log_box = scrolledtext.ScrolledText(
        log_frame,
        height=6,
        bg="#040a14",
        fg="#a5f3fc",
        relief="flat",
        font=("Consolas" if IS_WINDOWS else "Monospace", 8),
        state="disabled",
    )
    log_box.pack(fill="x")

    def append_log(msg: str) -> None:
        stamp = time.strftime("%H:%M:%S")

        def _do() -> None:
            log_box.configure(state="normal")
            log_box.insert("end", f"[{stamp}] {msg}\n")
            log_box.see("end")
            log_box.configure(state="disabled")

        root.after(0, _do)

    def set_status(text: str, fg: str = "#fde68a") -> None:
        root.after(0, lambda: (status_var.set(text), status_lbl.configure(fg=fg)))

    controller = RotomServiceController(append_log)
    recorder = WindowsMicRecorder()

    def start_sequence() -> None:
        current = collect_cfg()
        set_status("GPT-SoVITS 기동 중...", "#38bdf8")

        def _worker() -> None:
            ok = controller.start_sovits(current)
            if ok:
                set_status(f"GPT-SoVITS 실행 중 · :{current['port']}", "#4ade80")
                if current.get("launch_hud_app"):
                    controller.start_hud_app(project_root)
            else:
                set_status("GPT-SoVITS 폴더 확인 필요", "#fb7185")

        threading.Thread(target=_worker, daemon=True).start()

    def stop_sequence() -> None:
        controller.stop_all()
        set_status("중지됨", "#cbd5e1")

    def preview_pinned_ref() -> None:
        p = Path(cfg["ref_audio_path"])
        if p.exists():
            play_wav_file(p)
            append_log(f"고정 로토무 원본 목소리 재생: {p.name}")
        else:
            messagebox.showwarning("파일 없음", f"참조 음성 파일을 찾지 못했어요:\n{p}")

    # Top strip action buttons
    tk.Button(
        top_strip,
        text="■ 중지",
        command=stop_sequence,
        bg="#1e293b",
        fg="#f8fafc",
        relief="flat",
        font=(font_family, 9),
        padx=9,
        pady=3,
        cursor="hand2",
    ).pack(side="right", padx=(4, 8), pady=4)

    tk.Button(
        top_strip,
        text="⚡ GPT-SoVITS 켜기",
        command=start_sequence,
        bg="#ea580c",
        fg="#ffffff",
        activebackground="#f97316",
        relief="flat",
        font=(font_family, 9, "bold"),
        padx=10,
        pady=3,
        cursor="hand2",
    ).pack(side="right", padx=4, pady=4)

    tk.Button(
        top_strip,
        text="▶ 원본 듣기",
        command=preview_pinned_ref,
        bg="#7c2d12",
        fg="#ffedd5",
        relief="flat",
        font=(font_family, 9),
        padx=9,
        pady=3,
        cursor="hand2",
    ).pack(side="right", padx=4, pady=4)

    # =========================================================================
    # TAB 1: ROTOM AI CHAT (Voice + Text -> AI -> Emotion-Matched Rotom TTS)
    # =========================================================================
    chat_top = tk.Frame(tab_chat, bg="#071324")
    chat_top.pack(fill="x", padx=12, pady=(10, 6))

    tk.Label(
        chat_top,
        text="말투:",
        bg="#071324",
        fg="#94a3b8",
        font=(font_family, 9),
    ).pack(side="left", padx=(0, 6))

    for pid, (ptitle, _) in PERSONA_GUIDANCE.items():
        tk.Radiobutton(
            chat_top,
            text=ptitle,
            value=pid,
            variable=persona_var,
            bg="#071324",
            fg="#e0f2fe",
            selectcolor="#040b16",
            activebackground="#071324",
            activeforeground="#67e8f9",
            font=(font_family, 9),
        ).pack(side="left", padx=(0, 10))

    tk.Checkbutton(
        chat_top,
        text="답변 자동 음성 재생",
        variable=auto_speak_var,
        bg="#071324",
        fg="#fed7aa",
        selectcolor="#040b16",
        activebackground="#071324",
        activeforeground="#fed7aa",
        font=(font_family, 9),
    ).pack(side="right")

    chat_box = scrolledtext.ScrolledText(
        tab_chat,
        bg="#040b16",
        fg="#e2f3ff",
        relief="flat",
        highlightthickness=1,
        highlightbackground="#1e3a5f",
        font=(font_family, 10),
        wrap="word",
        state="disabled",
        padx=10,
        pady=8,
    )
    chat_box.pack(fill="both", expand=True, padx=12, pady=(0, 8))
    chat_box.tag_configure("user", foreground="#7dd3fc", font=(font_family, 10, "bold"))
    chat_box.tag_configure("rotom", foreground="#fdba74", font=(font_family, 10, "bold"))
    chat_box.tag_configure("body", foreground="#e6f4fa", font=(font_family, 10))
    chat_box.tag_configure("sys", foreground="#94a3b8", font=(font_family, 9))

    def append_chat(role: str, text: str, mood: str = "") -> None:
        def _do() -> None:
            chat_box.configure(state="normal")
            if role == "user":
                chat_box.insert("end", "나  ", "user")
                chat_box.insert("end", f"{text}\n\n", "body")
            elif role == "rotom":
                mood_lbl = PINNED_EMOTIONS.get(mood, PINNED_EMOTIONS["default"])["label"]
                chat_box.insert("end", f"⚡ 로토무 [{mood_lbl}]  ", "rotom")
                chat_box.insert("end", f"{text}\n\n", "body")
            else:
                chat_box.insert("end", f"• {text}\n\n", "sys")
            chat_box.see("end")
            chat_box.configure(state="disabled")

        root.after(0, _do)

    append_chat(
        "rotom",
        "안녕하다로토! 아래 입력창에 말을 걸거나 [🎤 말해서 질문]을 누르면 바로 대답해 줄게로토! (처음이라면 ⚙ 설정 탭에서 Ollama 또는 AI 키를 한 번만 확인해 달라로토!)",
        "happy",
    )

    chat_input_row = tk.Frame(tab_chat, bg="#071324")
    chat_input_row.pack(fill="x", padx=12, pady=(0, 10))

    chat_input_var = tk.StringVar()
    chat_entry = tk.Entry(
        chat_input_row,
        textvariable=chat_input_var,
        bg="#050d18",
        fg="#ffffff",
        insertbackground="#67e8f9",
        relief="flat",
        highlightthickness=1,
        highlightbackground="#1e3a5f",
        font=(font_family, 10),
    )
    chat_entry.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 6))

    busy_flag = {"busy": False}

    def set_chat_busy(is_busy: bool, hint: str = "") -> None:
        busy_flag["busy"] = is_busy

        def _do() -> None:
            state = "disabled" if is_busy else "normal"
            send_btn.configure(state=state, text=hint or ("생각 중..." if is_busy else "전송"))

        root.after(0, _do)

    def send_chat_message(text_override: str | None = None) -> None:
        if busy_flag["busy"]:
            return
        msg = (text_override if text_override is not None else chat_input_var.get()).strip()
        if not msg:
            return
        if text_override is None:
            chat_input_var.set("")
        current = collect_cfg()
        append_chat("user", msg)
        set_chat_busy(True, "로토무 생각 중...")

        def _worker() -> None:
            try:
                append_log(f"로토무 AI 요청 ({current['ai_model']}): {msg}")
                mood, reply = controller.ask_rotom_ai(current, msg)
                append_chat("rotom", reply, mood)
                append_log(f"로토무 응답 완료 (감정: {mood})")
                if current.get("auto_speak_replies", True):
                    set_chat_busy(True, "목소리 합성 중...")
                    try:
                        wav_path = controller.synthesize(current, reply, mood)
                        append_log(f"로토무 음성 재생 ({mood}, {wav_path.stat().st_size / 1024:.1f} KB)")
                        play_wav_file(wav_path)
                    except Exception as tts_err:
                        append_log(f"[안내] GPT-SoVITS 음성 합성 건너뜀 (서버가 꺼져 있을 수 있어요): {tts_err}")
            except Exception as exc:
                append_chat("sys", f"오류: {exc}")
                append_log(f"[오류] {exc}")
            finally:
                set_chat_busy(False)

        threading.Thread(target=_worker, daemon=True).start()

    def on_mic_click() -> None:
        if busy_flag["busy"] and not recorder.recording:
            return
        current = collect_cfg()

        # Windows Speech Recognition direct mode
        if current.get("stt_mode") == "windows":
            set_chat_busy(True, "음성 듣는 중...")
            mic_btn.configure(text="🎙 듣는 중...", bg="#dc2626")

            def _win_stt() -> None:
                try:
                    append_log("Windows 내장 음성 인식으로 질문을 듣고 있어요...")
                    spoken = windows_speech_recognize_once(12)
                    append_log(f"인식된 질문: {spoken}")
                    root.after(0, lambda: mic_btn.configure(text="🎤 말해서 질문", bg="#0f766e"))
                    set_chat_busy(False)
                    send_chat_message(spoken)
                except Exception as exc:
                    append_chat("sys", str(exc))
                    append_log(f"[오류] {exc}")
                    root.after(0, lambda: mic_btn.configure(text="🎤 말해서 질문", bg="#0f766e"))
                    set_chat_busy(False)

            threading.Thread(target=_win_stt, daemon=True).start()
            return

        # API Whisper mode: toggle record start / stop
        if not recorder.recording:
            try:
                recorder.start()
                mic_btn.configure(text="⏹ 녹음 완료·전송", bg="#dc2626")
                append_log("마이크 녹음 시작! 말을 마친 뒤 [⏹ 녹음 완료·전송]을 눌러 주세요.")
            except Exception as exc:
                append_chat("sys", f"마이크 시작 오류: {exc}")
                append_log(f"[오류] {exc}")
        else:
            mic_btn.configure(text="🎤 변환 중...", bg="#b45309")

            def _finish_rec() -> None:
                try:
                    rec_wav = get_app_data_dir() / "outputs" / "mic_question.wav"
                    recorder.stop_and_save(rec_wav)
                    append_log(f"녹음 완료 ({rec_wav.stat().st_size / 1024:.1f} KB) → 텍스트 변환 중...")
                    spoken = controller.transcribe_audio(current, rec_wav)
                    append_log(f"인식된 질문: {spoken}")
                    root.after(0, lambda: mic_btn.configure(text="🎤 말해서 질문", bg="#0f766e"))
                    send_chat_message(spoken)
                except Exception as exc:
                    append_chat("sys", f"음성 인식 오류: {exc}")
                    append_log(f"[오류] {exc}")
                    root.after(0, lambda: mic_btn.configure(text="🎤 말해서 질문", bg="#0f766e"))

            threading.Thread(target=_finish_rec, daemon=True).start()

    mic_btn = tk.Button(
        chat_input_row,
        text="🎤 말해서 질문",
        command=on_mic_click,
        bg="#0f766e",
        fg="#ffffff",
        activebackground="#14b8a6",
        relief="flat",
        font=(font_family, 9, "bold"),
        padx=12,
        pady=6,
        cursor="hand2",
    )
    mic_btn.pack(side="left", padx=(0, 6))

    send_btn = tk.Button(
        chat_input_row,
        text="전송",
        command=send_chat_message,
        bg="#ea580c",
        fg="#ffffff",
        activebackground="#f97316",
        relief="flat",
        font=(font_family, 9, "bold"),
        padx=14,
        pady=6,
        cursor="hand2",
    )
    send_btn.pack(side="left", padx=(0, 6))

    def clear_chat() -> None:
        controller.chat_history.clear()
        chat_box.configure(state="normal")
        chat_box.delete("1.0", "end")
        chat_box.configure(state="disabled")
        append_chat("rotom", "대화 기록을 깔끔하게 비웠다로토! 새로 물어보라로토!", "happy")

    tk.Button(
        chat_input_row,
        text="비우기",
        command=clear_chat,
        bg="#1e293b",
        fg="#cbd5e1",
        relief="flat",
        font=(font_family, 9),
        padx=10,
        pady=6,
        cursor="hand2",
    ).pack(side="left")

    chat_entry.bind("<Return>", lambda _e: send_chat_message())

    # =========================================================================
    # TAB 2: DIRECT ROTOM TTS (Speak any Korean text in chosen emotion)
    # =========================================================================
    tts_panel = tk.Frame(tab_tts, bg="#071324", padx=14, pady=14)
    tts_panel.pack(fill="both", expand=True)

    tk.Label(
        tts_panel,
        text="원하는 한국어 문장을 입력하면 고정된 로토무 목소리로 바로 읽어 줘요.",
        bg="#071324",
        fg="#bae6fd",
        font=(font_family, 10),
    ).pack(anchor="w", pady=(0, 10))

    emo_row = tk.Frame(tts_panel, bg="#071324")
    emo_row.pack(fill="x", pady=(0, 10))
    tk.Label(emo_row, text="감정 톤:", bg="#071324", fg="#94a3b8", font=(font_family, 9)).pack(side="left", padx=(0, 8))

    emotion_var = tk.StringVar(value="default")
    for key, meta in PINNED_EMOTIONS.items():
        tk.Radiobutton(
            emo_row,
            text=meta["label"],
            value=key,
            variable=emotion_var,
            bg="#071324",
            fg="#e0f2fe",
            selectcolor="#040b16",
            activebackground="#071324",
            activeforeground="#67e8f9",
            font=(font_family, 9),
        ).pack(side="left", padx=(0, 12))

    tts_text_box = tk.Text(
        tts_panel,
        height=6,
        bg="#050d18",
        fg="#ffffff",
        insertbackground="#67e8f9",
        relief="flat",
        highlightthickness=1,
        highlightbackground="#1e3a5f",
        font=(font_family, 11),
        padx=10,
        pady=8,
    )
    tts_text_box.insert("1.0", "안녕하다로토! 컴퓨터에서 GPT-SoVITS가 자동으로 켜졌다로토!")
    tts_text_box.pack(fill="x", pady=(0, 12))

    tts_btn_row = tk.Frame(tts_panel, bg="#071324")
    tts_btn_row.pack(fill="x")

    speak_btn = tk.Button(
        tts_btn_row,
        text="🔊 로토무 목소리로 말하기",
        bg="#0284c7",
        fg="#ffffff",
        activebackground="#0ea5e9",
        relief="flat",
        font=(font_family, 10, "bold"),
        padx=18,
        pady=8,
        cursor="hand2",
    )
    speak_btn.pack(side="left")

    def on_speak_direct() -> None:
        text = tts_text_box.get("1.0", "end").strip()
        if not text:
            return
        current = collect_cfg()
        emo = emotion_var.get()
        speak_btn.configure(state="disabled", text="합성 중...")

        def _worker() -> None:
            try:
                append_log(f"직접 음성 합성 ({emo}): {text}")
                wav_path = controller.synthesize(current, text, emo)
                append_log(f"합성 완료 ({wav_path.stat().st_size / 1024:.1f} KB) → 재생 중")
                play_wav_file(wav_path)
            except Exception as exc:
                append_log(f"[오류] 음성 합성 실패: {exc}")
            finally:
                root.after(0, lambda: speak_btn.configure(state="normal", text="🔊 로토무 목소리로 말하기"))

        threading.Thread(target=_worker, daemon=True).start()

    speak_btn.configure(command=on_speak_direct)

    # =========================================================================
    # TAB 3: SETTINGS (GPT-SoVITS Auto-Start + AI & STT Connection)
    # =========================================================================
    cfg_scroll = tk.Frame(tab_cfg, bg="#071324", padx=12, pady=10)
    cfg_scroll.pack(fill="both", expand=True)

    def make_entry_row(
        parent: tk.Widget,
        r: int,
        label: str,
        var: tk.StringVar,
        browse_cmd: Callable[[], None] | None = None,
        show: str = "",
    ) -> None:
        tk.Label(parent, text=label, bg="#0a182b", fg="#cbd5e1", font=(font_family, 9), width=18, anchor="w").grid(
            row=r, column=0, sticky="w", pady=3
        )
        tk.Entry(
            parent,
            textvariable=var,
            show=show,
            bg="#050d18",
            fg="#e2f3ff",
            insertbackground="#67e8f9",
            relief="flat",
            highlightthickness=1,
            highlightbackground="#1e3a5f",
            font=(font_family, 9),
        ).grid(row=r, column=1, sticky="ew", padx=(4, 6), pady=3)
        if browse_cmd:
            tk.Button(
                parent,
                text="찾기",
                command=browse_cmd,
                bg="#16324f",
                fg="#e0f2fe",
                relief="flat",
                font=(font_family, 9),
                padx=10,
                cursor="hand2",
            ).grid(row=r, column=2, pady=3)

    # Section A: GPT-SoVITS
    sec_sovits = tk.LabelFrame(
        cfg_scroll,
        text=" GPT-SoVITS 자동 실행 설정 ",
        bg="#0a182b",
        fg="#7dd3fc",
        font=(font_family, 9, "bold"),
        padx=10,
        pady=8,
    )
    sec_sovits.pack(fill="x", pady=(0, 8))
    sec_sovits.columnconfigure(1, weight=1)

    def browse_sovits_dir() -> None:
        chosen = filedialog.askdirectory(title="GPT-SoVITS 폴더 선택 (api_v2.py가 있는 폴더)")
        if not chosen:
            return
        dir_var.set(chosen)
        py_var.set(detect_sovits_python(chosen))
        gw, sw = detect_rotom_weights(chosen)
        if gw:
            gpt_w_var.set(gw)
        if sw:
            sovits_w_var.set(sw)
        append_log(f"GPT-SoVITS 폴더 지정됨: {chosen}")

    def browse_python() -> None:
        chosen = filedialog.askopenfilename(title="Python 실행 파일 선택 (runtime/python.exe)")
        if chosen:
            py_var.set(chosen)

    make_entry_row(sec_sovits, 0, "GPT-SoVITS 폴더", dir_var, browse_sovits_dir)
    make_entry_row(sec_sovits, 1, "Python 실행 파일", py_var, browse_python)
    make_entry_row(sec_sovits, 2, "GPT 가중치 (선택)", gpt_w_var)
    make_entry_row(sec_sovits, 3, "SoVITS 가중치 (선택)", sovits_w_var)

    opt_row = tk.Frame(sec_sovits, bg="#0a182b")
    opt_row.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(6, 0))

    tk.Label(opt_row, text="포트:", bg="#0a182b", fg="#cbd5e1", font=(font_family, 9)).pack(side="left")
    tk.Entry(
        opt_row,
        textvariable=port_var,
        width=7,
        bg="#050d18",
        fg="#e2f3ff",
        relief="flat",
        highlightthickness=1,
        highlightbackground="#1e3a5f",
        font=(font_family, 9),
    ).pack(side="left", padx=(4, 12))

    tk.Checkbutton(
        opt_row,
        text="실행 시 GPT-SoVITS 자동 켜기",
        variable=auto_open_var,
        bg="#0a182b",
        fg="#e0f2fe",
        selectcolor="#050d18",
        font=(font_family, 9),
    ).pack(side="left", padx=(0, 10))

    tk.Checkbutton(
        opt_row,
        text="ROTOM HUD 창도 함께 열기",
        variable=launch_hud_var,
        bg="#0a182b",
        fg="#e0f2fe",
        selectcolor="#050d18",
        font=(font_family, 9),
    ).pack(side="left", padx=(0, 10))

    def on_toggle_startup() -> None:
        ok, msg = toggle_windows_startup(win_startup_var.get())
        append_log(msg)
        if not ok:
            win_startup_var.set(False)

    tk.Checkbutton(
        opt_row,
        text="Windows 부팅 시 자동 실행",
        variable=win_startup_var,
        command=on_toggle_startup,
        bg="#0a182b",
        fg="#fde68a",
        selectcolor="#050d18",
        font=(font_family, 9),
    ).pack(side="left")

    # Section B: AI Chat & Mic STT
    sec_ai = tk.LabelFrame(
        cfg_scroll,
        text=" 로토무 AI 대화 & 음성 질문(STT) 설정 ",
        bg="#0a182b",
        fg="#7dd3fc",
        font=(font_family, 9, "bold"),
        padx=10,
        pady=8,
    )
    sec_ai.pack(fill="x", pady=(0, 8))
    sec_ai.columnconfigure(1, weight=1)

    preset_row = tk.Frame(sec_ai, bg="#0a182b")
    preset_row.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 6))
    tk.Label(preset_row, text="빠른 프리셋:", bg="#0a182b", fg="#94a3b8", font=(font_family, 9)).pack(side="left", padx=(0, 6))

    def apply_preset(key: str) -> None:
        p = AI_PRESETS[key]
        ai_url_var.set(p["base_url"])
        ai_model_var.set(p["model"])
        stt_url_var.set(p["stt_url"])
        stt_model_var.set(p["stt_model"])
        if key == "ollama":
            stt_mode_var.set("windows")
        else:
            stt_mode_var.set("api")
        append_log(f"AI 프리셋 적용됨: {p['label']}")

    for pkey, pmeta in AI_PRESETS.items():
        tk.Button(
            preset_row,
            text=pmeta["label"],
            command=lambda k=pkey: apply_preset(k),
            bg="#12304d",
            fg="#bae6fd",
            relief="flat",
            font=(font_family, 8),
            padx=8,
            pady=3,
            cursor="hand2",
        ).pack(side="left", padx=(0, 6))

    make_entry_row(sec_ai, 1, "AI API 주소", ai_url_var)
    make_entry_row(sec_ai, 2, "AI 모델 이름", ai_model_var)
    make_entry_row(sec_ai, 3, "AI API 키 (Ollama 불필요)", ai_key_var, show="*")
    make_entry_row(sec_ai, 4, "STT 주소 (비우면 AI 주소)", stt_url_var)

    stt_row = tk.Frame(sec_ai, bg="#0a182b")
    stt_row.grid(row=5, column=0, columnspan=3, sticky="ew", pady=(5, 2))
    tk.Label(stt_row, text="마이크 음성 인식:", bg="#0a182b", fg="#cbd5e1", font=(font_family, 9)).pack(side="left", padx=(0, 8))
    tk.Radiobutton(
        stt_row,
        text="Whisper API (OpenAI / 로컬 Whisper)",
        value="api",
        variable=stt_mode_var,
        bg="#0a182b",
        fg="#e0f2fe",
        selectcolor="#050d18",
        font=(font_family, 9),
    ).pack(side="left", padx=(0, 12))
    tk.Radiobutton(
        stt_row,
        text="Windows 내장 음성 인식 (키 불필요)",
        value="windows",
        variable=stt_mode_var,
        bg="#0a182b",
        fg="#e0f2fe",
        selectcolor="#050d18",
        font=(font_family, 9),
    ).pack(side="left")

    tk.Button(
        cfg_scroll,
        text="💾 설정 저장",
        command=lambda: (collect_cfg(), append_log(f"설정을 저장했어요: {cfg_path}")),
        bg="#0284c7",
        fg="#ffffff",
        relief="flat",
        font=(font_family, 10, "bold"),
        padx=18,
        pady=7,
        cursor="hand2",
    ).pack(anchor="e")

    append_log(f"고정 참조 음성 폴더: {ref_dir}")
    if cfg.get("gpt_sovits_dir"):
        append_log(f"감지된 GPT-SoVITS 폴더: {cfg['gpt_sovits_dir']}")
    else:
        append_log("GPT-SoVITS 폴더가 아직 감지되지 않았어요. [⚙ 설정] 탭에서 폴더를 한 번만 지정해 주세요.")

    def on_close() -> None:
        controller.stop_all()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)

    if (auto_start_cli or cfg.get("auto_start_on_open")) and cfg.get("gpt_sovits_dir"):
        root.after(400, start_sequence)

    root.mainloop()
    return 0


def run_selftest() -> int:
    """GUI 없이 STT → 로토무 AI(감정 파싱) → GPT-SoVITS 감정별 음성 합성 전체 파이프라인을 검증한다."""
    import http.server
    import socketserver

    project_root = find_project_root()
    ref_dir = ensure_pinned_refs(project_root)
    assert (ref_dir / "rotom_ko_ref.wav").exists(), f"missing ref clip in {ref_dir}"
    for key in ("happy", "curious", "playful", "alert"):
        assert (ref_dir / PINNED_EMOTIONS[key]["file"]).exists(), f"missing {key} ref clip"

    captured: dict = {}

    class MockUnifiedHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:
            pass

        def do_GET(self) -> None:
            if self.path.startswith("/set_gpt_weights") or self.path.startswith("/set_sovits_weights"):
                captured.setdefault("weights", []).append(self.path)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            if self.path.endswith("/audio/transcriptions"):
                captured["stt_bytes"] = len(raw)
                resp = json.dumps({"text": "로토무 오늘 기분 어때?"}, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(resp)
                return

            if self.path.endswith("/chat/completions"):
                captured["ai_req"] = json.loads(raw.decode("utf-8"))
                resp = json.dumps(
                    {
                        "choices": [
                            {
                                "message": {
                                    "role": "assistant",
                                    "content": "[PLAYFUL] 히히! EXE 안에서 바로 대답한다로토!",
                                }
                            }
                        ]
                    },
                    ensure_ascii=False,
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(resp)
                return

            body = json.loads(raw.decode("utf-8"))
            captured["tts_payload"] = body
            wav = (ref_dir / "rotom_ko_ref.wav").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(wav)))
            self.end_headers()
            self.wfile.write(wav)

    with socketserver.TCPServer(("127.0.0.1", 0), MockUnifiedHandler) as httpd:
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            logs: list[str] = []
            ctrl = RotomServiceController(logs.append)
            with tempfile.TemporaryDirectory() as tmp:
                cfg = {
                    "gpt_sovits_dir": tmp,
                    "python_bin": sys.executable,
                    "host": "127.0.0.1",
                    "port": port,
                    "gpt_weights": "GPT_weights_v2/rotom_ko-e15.ckpt",
                    "sovits_weights": "SoVITS_weights_v2/rotom_ko_e8_s120.pth",
                    "ref_audio_path": str(ref_dir / "rotom_ko_ref.wav"),
                    "prompt_text": PINNED_EMOTIONS["default"]["prompt"],
                    "emotion_refs": {
                        "playful": {
                            "ref_audio_path": str(ref_dir / "rotom_ko_playful.wav"),
                            "prompt_text": PINNED_EMOTIONS["playful"]["prompt"],
                        }
                    },
                    "prompt_lang": "ko",
                    "text_lang": "ko",
                    "speed_factor": 1.05,
                    "persona_style": "classic",
                    "ai_base_url": f"http://127.0.0.1:{port}/v1",
                    "ai_api_key": "test-key",
                    "ai_model": "qwen2.5:7b",
                    "stt_base_url": f"http://127.0.0.1:{port}/v1",
                    "stt_model": "whisper-1",
                }
                assert ctrl.start_sovits(cfg), f"start_sovits failed: {logs}"
                question = ctrl.transcribe_audio(cfg, ref_dir / "rotom_ko_happy.wav")
                assert question == "로토무 오늘 기분 어때?"
                mood, reply = ctrl.ask_rotom_ai(cfg, question)
                assert mood == "playful" and "EXE 안에서" in reply
                out = ctrl.synthesize(cfg, reply, mood)
                assert out.exists() and out.stat().st_size > 1000
                assert captured["tts_payload"]["ref_audio_path"].endswith("rotom_ko_playful.wav")
                assert len(captured.get("weights", [])) == 2
                print(
                    json.dumps(
                        {
                            "selftest": "PASS",
                            "stt_question": question,
                            "detected_mood": mood,
                            "reply": reply,
                            "matched_ref": Path(captured["tts_payload"]["ref_audio_path"]).name,
                            "wav_bytes": out.stat().st_size,
                            "weights_loaded": len(captured["weights"]),
                        },
                        ensure_ascii=False,
                    )
                )
        finally:
            httpd.shutdown()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=APP_NAME)
    parser.add_argument("--auto", action="store_true", help="실행 즉시 GPT-SoVITS 자동 시작")
    parser.add_argument("--selftest", action="store_true", help="GUI 없이 STT→AI→TTS 파이프라인 자체 검증")
    args = parser.parse_args()

    if args.selftest:
        return run_selftest()
    return run_gui(auto_start_cli=args.auto)


if __name__ == "__main__":
    raise SystemExit(main())
