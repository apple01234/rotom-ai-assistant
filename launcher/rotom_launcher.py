#!/usr/bin/env python3
"""
ROTOM SYSTEM — GPT-SoVITS 자동 실행 & 단독 로토무 음성(TTS) 데스크톱 런처
- Windows EXE(PyInstaller) 또는 Python 스크립트로 바로 실행 가능
- 내 PC의 GPT-SoVITS 폴더와 runtime/python.exe를 자동 탐색해 api_v2.py 자동 기동
- 첨부했던 한국어 로토무 고정 참조 음성(기본 + 감정 4종)을 내장/자동 연결
- 웹 브라우저 없이도 EXE 창에서 바로 한국어 문장을 로토무 목소리로 합성·재생
- 선택 시 ROTOM HUD 앱(npm run dev)까지 함께 띄워 데스크톱 앱 창으로 실행
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path
from typing import Callable

IS_WINDOWS = os.name == "nt"

APP_NAME = "ROTOM SYSTEM · GPT-SoVITS 런처"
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
        "label": "신남 (happy)",
        "file": "rotom_ko_happy.wav",
        "prompt": "자, 얘들아, 이번 포켓 문제는 바로 내가 낼 거다로토!",
    },
    "curious": {
        "label": "호기심 (curious)",
        "file": "rotom_ko_curious.wav",
        "prompt": "오늘 이야기에서 나랑 싸우는 상대는 누굴까로토?",
    },
    "playful": {
        "label": "장난 (playful)",
        "file": "rotom_ko_playful.wav",
        "prompt": "지우, 키아웨, 나몰빼미, 피카츄. 정답은 마지막에 알려 줄게로토!",
    },
    "alert": {
        "label": "긴급 (alert)",
        "file": "rotom_ko_alert.wav",
        "prompt": "난 잘못한 거 없다로토! 두 번째 시즌 제6화, 인어 목걸이 사건에선",
    },
}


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


def http_post_json(url: str, payload: dict, timeout: float = 45.0) -> tuple[int, bytes]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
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
    """Edge/Chrome의 앱 창 모드(--app)로 주소창 없는 데스크톱 앱처럼 연다."""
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


class RotomServiceController:
    def __init__(self, log_fn: Callable[[str], None]):
        self.log = log_fn
        self.sovits_proc: subprocess.Popen | None = None
        self.hud_proc: subprocess.Popen | None = None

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
                self.log("[안내] GPT-SoVITS 폴더(api_v2.py)를 먼저 지정해 주세요.")
                return False

            py_bin = cfg.get("python_bin") or detect_sovits_python(str(sovits_dir))
            cmd = [py_bin, str(api_script), "-a", host, "-p", str(port)]
            self.log(f"GPT-SoVITS 자동 실행 중: {' '.join(cmd)}")

            creationflags = 0x08000000 if IS_WINDOWS else 0  # CREATE_NO_WINDOW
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
                    self.log("[오류] GPT-SoVITS가 준비 전에 종료됐어요. 위 로그를 확인해 주세요.")
                    return False
                if is_http_alive(base_url):
                    break
                time.sleep(1.0)
            else:
                self.log("[오류] 90초 안에 GPT-SoVITS 응답이 오지 않았어요.")
                return False

            self.log(f"GPT-SoVITS 서버 준비 완료! ({base_url})")

        # Apply trained weights if present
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
            self.log("[안내] 현재 폴더에 ROTOM HUD 프로젝트(package.json)가 없어 GPT-SoVITS 단독 모드로 동작해요.")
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
    root.geometry("820x720")
    root.minsize(740, 640)
    root.configure(bg="#06101d")

    font_family = "Malgun Gothic" if IS_WINDOWS else "Sans"

    style = ttk.Style()
    try:
        style.theme_use("clam")
    except Exception:
        pass

    # Header
    header = tk.Frame(root, bg="#0a182b", bd=0, highlightthickness=1, highlightbackground="#1d4d6b")
    header.pack(fill="x", padx=14, pady=(12, 8))

    tk.Label(
        header,
        text="⚡ ROTOM SYSTEM · GPT-SoVITS 자동 실행기",
        bg="#0a182b",
        fg="#67e8f9",
        font=(font_family, 13, "bold"),
    ).pack(side="left", padx=12, pady=10)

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
    status_lbl.pack(side="right", padx=12, pady=8)

    # Pinned voice info banner
    banner = tk.Frame(root, bg="#22140b", highlightthickness=1, highlightbackground="#c2571a")
    banner.pack(fill="x", padx=14, pady=(0, 8))

    tk.Label(
        banner,
        text=f"🔒 고정 한국어 로토무 목소리 탑재됨  |  참조 음성: {Path(cfg['ref_audio_path']).name} (+ 감정 4종)",
        bg="#22140b",
        fg="#fed7aa",
        font=(font_family, 9, "bold"),
    ).pack(side="left", padx=10, pady=7)

    def preview_pinned_ref() -> None:
        p = Path(cfg["ref_audio_path"])
        if p.exists():
            play_wav_file(p)
            append_log(f"고정 로토무 원본 목소리 재생: {p.name}")
        else:
            messagebox.showwarning("파일 없음", f"참조 음성 파일을 찾지 못했어요:\n{p}")

    tk.Button(
        banner,
        text="▶ 원본 목소리 듣기",
        command=preview_pinned_ref,
        bg="#ea580c",
        fg="#ffffff",
        activebackground="#f97316",
        relief="flat",
        font=(font_family, 9, "bold"),
        padx=10,
        pady=3,
        cursor="hand2",
    ).pack(side="right", padx=8, pady=5)

    # Config section
    cfg_frame = tk.LabelFrame(
        root,
        text=" 1. GPT-SoVITS 자동 실행 설정 ",
        bg="#0a182b",
        fg="#7dd3fc",
        font=(font_family, 9, "bold"),
        bd=1,
        relief="groove",
        padx=10,
        pady=8,
    )
    cfg_frame.pack(fill="x", padx=14, pady=(0, 8))

    dir_var = tk.StringVar(value=cfg.get("gpt_sovits_dir", ""))
    py_var = tk.StringVar(value=cfg.get("python_bin", ""))
    port_var = tk.StringVar(value=str(cfg.get("port", DEFAULT_PORT)))
    gpt_w_var = tk.StringVar(value=cfg.get("gpt_weights", ""))
    sovits_w_var = tk.StringVar(value=cfg.get("sovits_weights", ""))
    auto_open_var = tk.BooleanVar(value=bool(cfg.get("auto_start_on_open", True)))
    launch_hud_var = tk.BooleanVar(value=bool(cfg.get("launch_hud_app", False)))
    startup_bat = get_startup_bat_path()
    win_startup_var = tk.BooleanVar(value=bool(startup_bat and startup_bat.exists()))

    def make_row(parent: tk.Widget, r: int, label: str, var: tk.StringVar, browse_cmd: Callable[[], None] | None = None) -> None:
        tk.Label(parent, text=label, bg="#0a182b", fg="#cbd5e1", font=(font_family, 9), width=18, anchor="w").grid(
            row=r, column=0, sticky="w", pady=3
        )
        tk.Entry(
            parent,
            textvariable=var,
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

    cfg_frame.columnconfigure(1, weight=1)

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

    make_row(cfg_frame, 0, "GPT-SoVITS 폴더", dir_var, browse_sovits_dir)
    make_row(cfg_frame, 1, "Python 실행 파일", py_var, browse_python)
    make_row(cfg_frame, 2, "GPT 가중치 (선택)", gpt_w_var)
    make_row(cfg_frame, 3, "SoVITS 가중치 (선택)", sovits_w_var)

    opt_row = tk.Frame(cfg_frame, bg="#0a182b")
    opt_row.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(6, 2))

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
    ).pack(side="left", padx=(4, 14))

    tk.Checkbutton(
        opt_row,
        text="실행 시 GPT-SoVITS 자동 켜기",
        variable=auto_open_var,
        bg="#0a182b",
        fg="#e0f2fe",
        selectcolor="#050d18",
        activebackground="#0a182b",
        activeforeground="#67e8f9",
        font=(font_family, 9),
    ).pack(side="left", padx=(0, 12))

    tk.Checkbutton(
        opt_row,
        text="ROTOM HUD 창도 함께 열기",
        variable=launch_hud_var,
        bg="#0a182b",
        fg="#e0f2fe",
        selectcolor="#050d18",
        activebackground="#0a182b",
        activeforeground="#67e8f9",
        font=(font_family, 9),
    ).pack(side="left", padx=(0, 12))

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
        activebackground="#0a182b",
        activeforeground="#fde68a",
        font=(font_family, 9),
    ).pack(side="left")

    # Action buttons
    btn_bar = tk.Frame(root, bg="#06101d")
    btn_bar.pack(fill="x", padx=14, pady=(0, 8))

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
        save_config(cfg_path, cfg)
        return cfg

    # Log area helper
    log_frame = tk.LabelFrame(
        root,
        text=" 3. 실행 로그 ",
        bg="#0a182b",
        fg="#7dd3fc",
        font=(font_family, 9, "bold"),
        bd=1,
        relief="groove",
        padx=8,
        pady=6,
    )

    log_box = scrolledtext.ScrolledText(
        log_frame,
        height=10,
        bg="#040a14",
        fg="#a5f3fc",
        insertbackground="#67e8f9",
        relief="flat",
        font=("Consolas" if IS_WINDOWS else "Monospace", 9),
        state="disabled",
    )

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

    def start_sequence() -> None:
        current = collect_cfg()
        set_status("GPT-SoVITS 기동 중...", "#38bdf8")

        def _worker() -> None:
            ok = controller.start_sovits(current)
            if ok:
                set_status(f"실행 중 · 127.0.0.1:{current['port']}", "#4ade80")
                if current.get("launch_hud_app"):
                    controller.start_hud_app(project_root)
            else:
                set_status("폴더 확인 필요", "#fb7185")

        threading.Thread(target=_worker, daemon=True).start()

    def stop_sequence() -> None:
        controller.stop_all()
        set_status("중지됨", "#cbd5e1")

    tk.Button(
        btn_bar,
        text="⚡ GPT-SoVITS 자동 실행",
        command=start_sequence,
        bg="#ea580c",
        fg="#ffffff",
        activebackground="#f97316",
        relief="flat",
        font=(font_family, 10, "bold"),
        padx=16,
        pady=7,
        cursor="hand2",
    ).pack(side="left", padx=(0, 8))

    tk.Button(
        btn_bar,
        text="■ 서버 중지",
        command=stop_sequence,
        bg="#1e293b",
        fg="#f8fafc",
        activebackground="#334155",
        relief="flat",
        font=(font_family, 10),
        padx=14,
        pady=7,
        cursor="hand2",
    ).pack(side="left", padx=(0, 8))

    tk.Button(
        btn_bar,
        text="설정 저장",
        command=lambda: (collect_cfg(), append_log(f"설정을 저장했어요: {cfg_path}")),
        bg="#12304d",
        fg="#bae6fd",
        activebackground="#1d4b73",
        relief="flat",
        font=(font_family, 10),
        padx=14,
        pady=7,
        cursor="hand2",
    ).pack(side="left")

    # Standalone Rotom TTS Box (No web browser needed!)
    tts_frame = tk.LabelFrame(
        root,
        text=" 2. 단독 로토무 음성 합성 (웹 없이 EXE에서 바로 말하기) ",
        bg="#0a182b",
        fg="#7dd3fc",
        font=(font_family, 9, "bold"),
        bd=1,
        relief="groove",
        padx=10,
        pady=8,
    )
    tts_frame.pack(fill="x", padx=14, pady=(0, 8))

    emo_row = tk.Frame(tts_frame, bg="#0a182b")
    emo_row.pack(fill="x", pady=(0, 6))
    tk.Label(emo_row, text="감정 톤:", bg="#0a182b", fg="#cbd5e1", font=(font_family, 9)).pack(side="left", padx=(0, 8))

    emotion_var = tk.StringVar(value="default")
    for key, meta in PINNED_EMOTIONS.items():
        tk.Radiobutton(
            emo_row,
            text=meta["label"],
            value=key,
            variable=emotion_var,
            bg="#0a182b",
            fg="#e0f2fe",
            selectcolor="#050d18",
            activebackground="#0a182b",
            activeforeground="#67e8f9",
            font=(font_family, 9),
        ).pack(side="left", padx=(0, 10))

    tts_input_row = tk.Frame(tts_frame, bg="#0a182b")
    tts_input_row.pack(fill="x")

    tts_text_var = tk.StringVar(value="안녕하다로토! 컴퓨터에서 GPT-SoVITS가 자동으로 켜졌다로토!")
    tk.Entry(
        tts_input_row,
        textvariable=tts_text_var,
        bg="#050d18",
        fg="#ffffff",
        insertbackground="#67e8f9",
        relief="flat",
        highlightthickness=1,
        highlightbackground="#1e3a5f",
        font=(font_family, 10),
    ).pack(side="left", fill="x", expand=True, ipady=5, padx=(0, 8))

    speak_btn = tk.Button(
        tts_input_row,
        text="🔊 로토무 목소리로 말하기",
        bg="#0284c7",
        fg="#ffffff",
        activebackground="#0ea5e9",
        relief="flat",
        font=(font_family, 9, "bold"),
        padx=14,
        pady=6,
        cursor="hand2",
    )
    speak_btn.pack(side="right")

    def on_speak() -> None:
        text = tts_text_var.get().strip()
        if not text:
            return
        current = collect_cfg()
        emo = emotion_var.get()
        speak_btn.configure(state="disabled", text="합성 중...")

        def _worker() -> None:
            try:
                append_log(f"로토무 음성 합성 요청 ({emo}): {text}")
                wav_path = controller.synthesize(current, text, emo)
                append_log(f"합성 완료 ({wav_path.stat().st_size / 1024:.1f} KB) → 재생 중")
                play_wav_file(wav_path)
            except Exception as exc:
                append_log(f"[오류] 음성 합성 실패: {exc}")
            finally:
                root.after(0, lambda: speak_btn.configure(state="normal", text="🔊 로토무 목소리로 말하기"))

        threading.Thread(target=_worker, daemon=True).start()

    speak_btn.configure(command=on_speak)

    # Pack log frame at bottom
    log_frame.pack(fill="both", expand=True, padx=14, pady=(0, 12))
    log_box.pack(fill="both", expand=True)

    append_log(f"고정 참조 음성 폴더: {ref_dir}")
    if cfg.get("gpt_sovits_dir"):
        append_log(f"감지된 GPT-SoVITS 폴더: {cfg['gpt_sovits_dir']}")
    else:
        append_log("GPT-SoVITS 폴더가 아직 자동 감지되지 않았어요. 위 [찾기] 버튼으로 api_v2.py가 있는 폴더를 한 번만 지정해 주세요.")

    def on_close() -> None:
        controller.stop_all()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)

    if (auto_start_cli or cfg.get("auto_start_on_open")) and cfg.get("gpt_sovits_dir"):
        root.after(400, start_sequence)

    root.mainloop()
    return 0


def run_selftest() -> int:
    """GUI 없이 설정 자동 생성, 고정 참조 클립 연결, 모의 GPT-SoVITS 서버 합성까지 검증한다."""
    import http.server
    import socketserver

    project_root = find_project_root()
    ref_dir = ensure_pinned_refs(project_root)
    assert (ref_dir / "rotom_ko_ref.wav").exists(), f"missing ref clip in {ref_dir}"
    for key in ("happy", "curious", "playful", "alert"):
        assert (ref_dir / PINNED_EMOTIONS[key]["file"]).exists(), f"missing {key} ref clip"

    captured: dict = {}

    class MockSoVITSHandler(http.server.BaseHTTPRequestHandler):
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
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            captured["tts_payload"] = body
            wav = (ref_dir / "rotom_ko_ref.wav").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(wav)))
            self.end_headers()
            self.wfile.write(wav)

    with socketserver.TCPServer(("127.0.0.1", 0), MockSoVITSHandler) as httpd:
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
                        "happy": {
                            "ref_audio_path": str(ref_dir / "rotom_ko_happy.wav"),
                            "prompt_text": PINNED_EMOTIONS["happy"]["prompt"],
                        }
                    },
                    "prompt_lang": "ko",
                    "text_lang": "ko",
                    "speed_factor": 1.05,
                }
                ok = ctrl.start_sovits(cfg)
                assert ok, f"start_sovits failed: {logs}"
                out = ctrl.synthesize(cfg, "로토무 자동 실행 테스트다로토!", "happy")
                assert out.exists() and out.stat().st_size > 1000
                assert captured["tts_payload"]["ref_audio_path"].endswith("rotom_ko_happy.wav")
                assert len(captured.get("weights", [])) == 2
                print(
                    json.dumps(
                        {
                            "selftest": "PASS",
                            "ref_dir": str(ref_dir),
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
    parser.add_argument("--selftest", action="store_true", help="GUI 없이 자동 실행·합성 로직 자체 검증")
    args = parser.parse_args()

    if args.selftest:
        return run_selftest()
    return run_gui(auto_start_cli=args.auto)


if __name__ == "__main__":
    raise SystemExit(main())
