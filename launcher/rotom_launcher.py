#!/usr/bin/env python3
"""
ROTOM SYSTEM v2.0 — Windows 데스크톱 AI 비서 (GPT-SoVITS 필수 자동 설치 게이트 + 로토무 Cyber-HUD + BAZE AI API)
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable

# Ensure sibling modules in launcher/ are importable both as script and PyInstaller bundle
_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import rotom_core as core  # noqa: E402

APP_TITLE = "ROTOM SYSTEM · PERSONAL DESKTOP ASSISTANT"
WEEKDAYS_KO = ["월", "화", "수", "목", "금", "토", "일"]


def format_bytes(n: int) -> str:
    if n >= 1024 ** 3:
        return f"{n / (1024 ** 3):.2f} GB"
    if n >= 1024 ** 2:
        return f"{n / (1024 ** 2):.1f} MB"
    if n >= 1024:
        return f"{n / 1024:.0f} KB"
    return f"{n} B"


def run_gui() -> int:
    import tkinter as tk
    from tkinter import filedialog, messagebox, scrolledtext

    from rotom_canvas import RotomFaceCanvas

    project_root = core.find_project_root()
    ref_dir = core.ensure_pinned_refs(project_root)
    cfg_path = core.get_config_path(project_root)
    cfg = core.load_or_init_config(project_root, ref_dir)

    font_kr = "Malgun Gothic" if core.IS_WINDOWS else "Sans"
    font_mono = "Consolas" if core.IS_WINDOWS else "Monospace"

    root = tk.Tk()
    root.title(APP_TITLE)
    root.configure(bg="#060d19")

    cancel_event = threading.Event()
    log_buffer: list[str] = []
    log_listener: list[Callable[[str], None]] = []

    def emit_log(msg: str) -> None:
        line = f"[{time.strftime('%H:%M:%S')}] {msg}"
        log_buffer.append(line)
        if len(log_buffer) > 200:
            del log_buffer[:-200]
        if log_listener:
            try:
                log_listener[0](line)
            except Exception:
                pass

    controller = core.RotomServiceController(emit_log)
    recorder = core.WindowsMicRecorder()

    def open_log_dialog() -> None:
        dlg = tk.Toplevel(root)
        dlg.title("GPT-SoVITS 엔진 로그")
        dlg.geometry("760x440")
        dlg.configure(bg="#060d19")
        dlg.transient(root)

        txt = scrolledtext.ScrolledText(
            dlg,
            bg="#050b16",
            fg="#bae6fd",
            relief="flat",
            font=(font_mono, 9),
            wrap="word",
            padx=10,
            pady=8,
        )
        txt.pack(fill="both", expand=True, padx=10, pady=10)
        if log_buffer:
            txt.insert("end", "\n".join(log_buffer) + "\n")
            txt.see("end")
        txt.configure(state="disabled")

        def on_new_line(line: str) -> None:
            def _append() -> None:
                if not dlg.winfo_exists():
                    return
                txt.configure(state="normal")
                txt.insert("end", line + "\n")
                txt.see("end")
                txt.configure(state="disabled")

            root.after(0, _append)

        log_listener.clear()
        log_listener.append(on_new_line)

        def on_close_log() -> None:
            log_listener.clear()
            dlg.destroy()

        dlg.protocol("WM_DELETE_WINDOW", on_close_log)

    # =========================================================================
    # STAGE 1: MANDATORY GPT-SoVITS DOWNLOAD / INSTALL / BOOT GATE
    # =========================================================================
    def show_boot_gate() -> None:
        root.geometry("680x580")
        root.minsize(640, 540)
        root.resizable(False, False)

        gate = tk.Frame(root, bg="#060d19")
        gate.pack(fill="both", expand=True)

        tk.Label(
            gate,
            text="R O T O M   S Y S T E M",
            bg="#060d19",
            fg="#e0fcff",
            font=(font_kr, 18, "bold"),
        ).pack(pady=(22, 2))

        tk.Label(
            gate,
            text="GPT-SoVITS 음성 엔진 준비가 완료되면 로토무가 깨어난다로토!",
            bg="#060d19",
            fg="#67e8f9",
            font=(font_kr, 10),
        ).pack(pady=(0, 8))

        boot_face = RotomFaceCanvas(gate, width=250, height=230, compact=True)
        boot_face.set_state("booting")
        boot_face.set_mood("curious")
        boot_face.pack(pady=(2, 8))

        step_var = tk.StringVar(value="GPT-SoVITS 설치 상태를 확인하는 중...")
        detail_var = tk.StringVar(value="로토무 고정 한국어 목소리 5종 준비 완료")
        pct_var = tk.StringVar(value="0%")

        tk.Label(
            gate,
            textvariable=step_var,
            bg="#060d19",
            fg="#fed7aa",
            font=(font_kr, 11, "bold"),
        ).pack(pady=(4, 2))

        tk.Label(
            gate,
            textvariable=detail_var,
            bg="#060d19",
            fg="#94a3b8",
            font=(font_kr, 9),
        ).pack(pady=(0, 12))

        # Custom Cyber Progress Bar
        bar_wrap = tk.Frame(gate, bg="#060d19")
        bar_wrap.pack(fill="x", padx=52)

        bar_w, bar_h = 576, 26
        bar_canvas = tk.Canvas(
            bar_wrap,
            width=bar_w,
            height=bar_h,
            bg="#091526",
            highlightthickness=1,
            highlightbackground="#1e5675",
            bd=0,
        )
        bar_canvas.pack()
        bar_fill = bar_canvas.create_rectangle(2, 2, 2, bar_h - 2, fill="#22d3ee", outline="")
        bar_glow = bar_canvas.create_rectangle(2, 2, 2, 7, fill="#a5f3fc", outline="")
        bar_text = bar_canvas.create_text(
            bar_w / 2,
            bar_h / 2,
            text="0.0%",
            fill="#ffffff",
            font=(font_mono, 10, "bold"),
        )

        def update_progress(pct: float, step: str | None = None, detail: str | None = None) -> None:
            clamped = max(0.0, min(100.0, pct))

            def _do() -> None:
                if not gate.winfo_exists():
                    return
                fill_x = 2 + (bar_w - 4) * (clamped / 100.0)
                col = "#ff6a1a" if clamped < 75 else "#22d3ee" if clamped < 100 else "#34d399"
                glow = "#fdba74" if clamped < 75 else "#a5f3fc" if clamped < 100 else "#a7f3d0"
                bar_canvas.coords(bar_fill, 2, 2, fill_x, bar_h - 2)
                bar_canvas.coords(bar_glow, 2, 2, fill_x, 7)
                bar_canvas.itemconfig(bar_fill, fill=col)
                bar_canvas.itemconfig(bar_glow, fill=glow)
                bar_canvas.itemconfig(bar_text, text=f"{clamped:.1f}%")
                pct_var.set(f"{clamped:.1f}%")
                boot_face.set_boot_progress(clamped)
                if step is not None:
                    step_var.set(step)
                if detail is not None:
                    detail_var.set(detail)

            root.after(0, _do)

        # Gate Controls (only for locating existing install or retrying on error — never skip!)
        btn_row = tk.Frame(gate, bg="#060d19")
        btn_row.pack(pady=(16, 8))

        retry_btn = tk.Button(
            btn_row,
            text="↻ 이어서 다시 받기",
            bg="#ea580c",
            fg="#ffffff",
            activebackground="#f97316",
            relief="flat",
            font=(font_kr, 9, "bold"),
            padx=14,
            pady=6,
            cursor="hand2",
        )

        def pick_existing_folder() -> None:
            chosen = filedialog.askdirectory(title="이미 설치된 GPT-SoVITS 폴더 선택 (api_v2.py 포함)")
            if not chosen:
                return
            hit = core.find_api_v2_inside(Path(chosen))
            if not hit:
                messagebox.showwarning(
                    "폴더 확인",
                    "선택한 폴더 안에서 api_v2.py를 찾지 못했어요.\nGPT-SoVITS 압축을 푼 폴더를 선택해 주세요.",
                )
                return
            cancel_event.set()
            cfg["gpt_sovits_dir"] = str(hit)
            cfg["python_bin"] = core.detect_sovits_python(str(hit))
            gw, sw = core.detect_rotom_weights(str(hit))
            cfg["gpt_weights"] = gw
            cfg["sovits_weights"] = sw
            core.save_config(cfg_path, cfg)
            root.after(250, start_boot_worker)

        tk.Button(
            btn_row,
            text="📁 이미 설치된 GPT-SoVITS 폴더 선택",
            command=pick_existing_folder,
            bg="#112740",
            fg="#bae6fd",
            activebackground="#1a3b5e",
            relief="flat",
            font=(font_kr, 9),
            padx=12,
            pady=6,
            cursor="hand2",
        ).pack(side="left", padx=6)

        tk.Button(
            btn_row,
            text="📋 엔진 로그",
            command=open_log_dialog,
            bg="#0f1f33",
            fg="#94a3b8",
            activebackground="#1e3a5f",
            relief="flat",
            font=(font_kr, 9),
            padx=10,
            pady=6,
            cursor="hand2",
        ).pack(side="left", padx=6)

        tk.Label(
            gate,
            text="※ GPT-SoVITS(약 6.3GB)가 모두 다운로드·설치되고 엔진이 켜져야 ROTOM SYSTEM이 실행돼요.\n중간에 꺼져도 다음 실행 때 이어서 내려받아요.",
            bg="#060d19",
            fg="#64748b",
            font=(font_kr, 8),
            justify="center",
        ).pack(side="bottom", pady=(0, 16))

        def start_boot_worker() -> None:
            cancel_event.clear()
            try:
                retry_btn.pack_forget()
            except Exception:
                pass
            boot_face.set_mood("curious")

            def _worker() -> None:
                try:
                    # 1. Check existing GPT-SoVITS installation
                    sovits_dir = cfg.get("gpt_sovits_dir", "")
                    if not sovits_dir or not (Path(sovits_dir) / "api_v2.py").exists():
                        sovits_dir = core.detect_gpt_sovits_dir(project_root)

                    if not sovits_dir:
                        dl_dir = core.get_app_data_dir() / "downloads"
                        tools_dir = core.get_app_data_dir() / "tools"
                        install_root = core.get_app_data_dir() / "GPT-SoVITS"
                        archive_path = dl_dir / "GPT-SoVITS-windows-package.7z"

                        if not archive_path.exists():
                            update_progress(
                                2.0,
                                "1/3 · GPT-SoVITS 공식 패키지 자동 다운로드 중...",
                                "HuggingFace 공식 서버에 연결하는 중...",
                            )

                            def on_dl(done: int, total: int, speed: float) -> None:
                                dl_pct = (done / total * 100.0) if total else 0.0
                                overall = 2.0 + (dl_pct * 0.73)  # 2% -> 75%
                                spd_mb = speed / (1024 * 1024)
                                tot_txt = format_bytes(total) if total else "약 6.29 GB"
                                update_progress(
                                    overall,
                                    f"1/3 · GPT-SoVITS 다운로드 중... ({dl_pct:.1f}%)",
                                    f"{format_bytes(done)} / {tot_txt}  ·  {spd_mb:.1f} MB/s",
                                )

                            core.download_file_with_resume(
                                cfg["download_url"],
                                archive_path,
                                progress_cb=on_dl,
                                cancel_event=cancel_event,
                            )

                        update_progress(76.0, "2/3 · 압축 해제 도구 준비 중...", "7zr.exe 확인 중...")
                        seven_z = core.find_or_download_7z(tools_dir, cancel_event=cancel_event)

                        def on_extract(epct: float, msg: str) -> None:
                            overall = 76.0 + (epct * 0.14)  # 76% -> 90%
                            update_progress(overall, f"2/3 · {msg}", f"설치 위치: {install_root}")

                        core.extract_7z_with_progress(
                            seven_z,
                            archive_path,
                            install_root,
                            progress_cb=on_extract,
                            cancel_event=cancel_event,
                        )

                        found = core.find_api_v2_inside(install_root)
                        if not found:
                            raise RuntimeError("압축 해제 후 GPT-SoVITS(api_v2.py)를 찾지 못했어요.")

                        # Clean up 6.3GB archive after verified install
                        try:
                            archive_path.unlink(missing_ok=True)
                        except OSError:
                            pass

                        sovits_dir = str(found)
                        cfg["gpt_sovits_dir"] = sovits_dir
                        cfg["python_bin"] = core.detect_sovits_python(sovits_dir)
                        gw, sw = core.detect_rotom_weights(sovits_dir)
                        cfg["gpt_weights"] = gw
                        cfg["sovits_weights"] = sw
                        core.save_config(cfg_path, cfg)
                    else:
                        cfg["gpt_sovits_dir"] = sovits_dir
                        cfg["python_bin"] = core.detect_sovits_python(sovits_dir)
                        core.save_config(cfg_path, cfg)
                        update_progress(90.0, "GPT-SoVITS 설치 확인 완료!", f"경로: {sovits_dir}")

                    # 2. Boot GPT-SoVITS server (90% -> 100%)
                    ok = controller.start_sovits(
                        cfg,
                        progress_cb=lambda p, m: update_progress(p, f"3/3 · {m}", "고정 한국어 로토무 음성 준비 중..."),
                        cancel_event=cancel_event,
                    )
                    if not ok:
                        raise RuntimeError(
                            controller.last_sovits_error or "GPT-SoVITS 음성 엔진이 정상적으로 켜지지 않았어요."
                        )

                    update_progress(100.0, "ROTOM SYSTEM ONLINE!", "로토무가 깨어났다로토! 메인 HUD를 열게요.")
                    root.after(0, lambda: boot_face.set_mood("happy"))
                    time.sleep(0.7)

                    def _enter_hud() -> None:
                        boot_face.stop()
                        gate.destroy()
                        show_main_hud()

                    root.after(0, _enter_hud)

                except Exception as exc:
                    if cancel_event.is_set():
                        return
                    emit_log(f"[부트 게이트 오류] {exc}")

                    def _show_err() -> None:
                        boot_face.set_mood("alert")
                        step_var.set("설치·기동 중 잠시 멈췄어요")
                        detail_var.set(str(exc)[:110])
                        retry_btn.pack(side="left", padx=6)

                    root.after(0, _show_err)

            threading.Thread(target=_worker, daemon=True).start()

        retry_btn.configure(command=start_boot_worker)
        root.after(300, start_boot_worker)

    # =========================================================================
    # STAGE 2: FULL ROTOM SYSTEM CYBER-HUD DESKTOP WINDOW
    # =========================================================================
    def show_main_hud() -> None:
        root.resizable(True, True)
        root.geometry("1220x780")
        root.minsize(1020, 680)

        hud = tk.Frame(root, bg="#060d19")
        hud.pack(fill="both", expand=True)

        # ---- TOP HUD HEADER BAR ----
        top_bar = tk.Frame(hud, bg="#081426", highlightthickness=1, highlightbackground="#16425b")
        top_bar.pack(fill="x", padx=12, pady=(10, 8))

        left_brand = tk.Frame(top_bar, bg="#081426")
        left_brand.pack(side="left", padx=12, pady=8)
        tk.Label(
            left_brand,
            text="⚡ ROTOM SYSTEM",
            bg="#081426",
            fg="#e0fcff",
            font=(font_kr, 13, "bold"),
        ).pack(side="left")
        tk.Label(
            left_brand,
            text="  ·  PERSONAL DESKTOP ASSISTANT  ● ONLINE",
            bg="#081426",
            fg="#34d399",
            font=(font_mono, 9, "bold"),
        ).pack(side="left", pady=(2, 0))

        top_actions = tk.Frame(top_bar, bg="#081426")
        top_actions.pack(side="right", padx=10, pady=6)

        def open_settings_modal() -> None:
            show_settings_dialog()

        tk.Button(
            top_actions,
            text="⚙ BAZE AI · 설정",
            command=open_settings_modal,
            bg="#7c2d12",
            fg="#ffedd5",
            activebackground="#9a3412",
            relief="flat",
            font=(font_kr, 9, "bold"),
            padx=11,
            pady=4,
            cursor="hand2",
        ).pack(side="right", padx=(6, 0))

        def preview_pinned_voice() -> None:
            p = Path(cfg["ref_audio_path"])
            if p.exists():
                core.play_wav_file(p)
                rotom_face.set_state("speaking")
                root.after(2600, lambda: rotom_face.set_state("idle"))

        tk.Button(
            top_actions,
            text="▶ 고정 목소리",
            command=preview_pinned_voice,
            bg="#112740",
            fg="#bae6fd",
            activebackground="#1a3b5e",
            relief="flat",
            font=(font_kr, 9),
            padx=10,
            pady=4,
            cursor="hand2",
        ).pack(side="right", padx=4)

        tk.Button(
            top_actions,
            text="📋 엔진 로그",
            command=open_log_dialog,
            bg="#0f1f33",
            fg="#94a3b8",
            activebackground="#1e3a5f",
            relief="flat",
            font=(font_kr, 9),
            padx=9,
            pady=4,
            cursor="hand2",
        ).pack(side="right", padx=4)

        # ---- MAIN 3-COLUMN HUD BODY ----
        body = tk.Frame(hud, bg="#060d19")
        body.pack(fill="both", expand=True, padx=12, pady=(0, 10))
        body.columnconfigure(0, weight=0, minsize=250)
        body.columnconfigure(1, weight=1, minsize=390)
        body.columnconfigure(2, weight=1, minsize=360)
        body.rowconfigure(0, weight=1)

        # === LEFT COLUMN: TELEMETRY & CONTROLS ===
        left_col = tk.Frame(body, bg="#060d19")
        left_col.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        # Clock card
        clock_card = tk.Frame(left_col, bg="#091628", highlightthickness=1, highlightbackground="#16425b", padx=14, pady=12)
        clock_card.pack(fill="x", pady=(0, 10))
        clock_var = tk.StringVar(value="00:00:00")
        date_var = tk.StringVar(value="")
        tk.Label(clock_card, textvariable=clock_var, bg="#091628", fg="#f0fdfa", font=(font_mono, 24, "bold")).pack(anchor="w")
        tk.Label(clock_card, textvariable=date_var, bg="#091628", fg="#67e8f9", font=(font_kr, 9)).pack(anchor="w", pady=(2, 8))

        ram_lbl_var = tk.StringVar(value="MEMORY 42%")
        tk.Label(clock_card, textvariable=ram_lbl_var, bg="#091628", fg="#94a3b8", font=(font_mono, 8)).pack(anchor="w")
        ram_bar = tk.Canvas(clock_card, width=215, height=8, bg="#050d18", highlightthickness=0)
        ram_bar.pack(anchor="w", pady=(3, 0))
        ram_rect = ram_bar.create_rectangle(0, 0, 90, 8, fill="#22d3ee", outline="")

        def tick_clock() -> None:
            if not hud.winfo_exists():
                return
            lt = time.localtime()
            clock_var.set(time.strftime("%H:%M:%S", lt))
            date_var.set(f"{lt.tm_year}.{lt.tm_mon:02d}.{lt.tm_mday:02d} ({WEEKDAYS_KO[lt.tm_wday]})")
            mem = core.get_system_memory_percent()
            ram_lbl_var.set(f"MEMORY  {mem}%")
            ram_bar.coords(ram_rect, 0, 0, int(215 * mem / 100.0), 8)
            root.after(1000, tick_clock)

        tick_clock()

        # System & Voice Diagnostics Card
        diag_card = tk.Frame(left_col, bg="#091628", highlightthickness=1, highlightbackground="#16425b", padx=14, pady=12)
        diag_card.pack(fill="x", pady=(0, 10))
        tk.Label(diag_card, text="SYSTEM DIAGNOSTICS", bg="#091628", fg="#38e8ff", font=(font_mono, 9, "bold")).pack(anchor="w", pady=(0, 8))

        ai_core_var = tk.StringVar()
        stt_core_var = tk.StringVar()
        sovits_core_var = tk.StringVar(value=f"GPT-SoVITS · :{cfg['port']} ONLINE")

        def refresh_diag_labels() -> None:
            if cfg.get("baze_mode", "app") == "app":
                url = (cfg.get("baze_app_url") or core.DEFAULT_BAZE_APP_URL).strip()
                host_only = url.replace("https://", "").replace("http://", "").rstrip("/")
                ai_core_var.set(f"BAZE APP · {host_only}" if host_only else "BAZE APP · 주소 설정 필요")
            else:
                has_key = bool(cfg.get("baze_api_base") and cfg.get("baze_api_key"))
                ai_core_var.set(f"BAZE AI · {cfg.get('baze_model', 'gpt-6-luna')}" if has_key else "BAZE AI · 키 입력 필요")
            stt_core_var.set("BAZE · stt-async-v6" if cfg.get("stt_mode") == "baze" else "WINDOWS · 내장 음성인식")

        refresh_diag_labels()

        for title, var, col in (
            ("NEURAL CORE", ai_core_var, "#67e8f9"),
            ("SPEECH INPUT", stt_core_var, "#a5f3fc"),
            ("VOICE SYNTH", sovits_core_var, "#fb923c"),
        ):
            tk.Label(diag_card, text=title, bg="#091628", fg="#64748b", font=(font_mono, 7, "bold")).pack(anchor="w")
            tk.Label(diag_card, textvariable=var, bg="#091628", fg=col, font=(font_kr, 9, "bold")).pack(anchor="w", pady=(0, 6))

        tk.Label(
            diag_card,
            text="🔒 고정 목소리: rotom_ko_ref.wav (+감정 4종)",
            bg="#1d120a",
            fg="#fed7aa",
            font=(font_kr, 8),
            padx=6,
            pady=4,
        ).pack(fill="x", pady=(4, 0))

        # Persona & Options Card
        persona_card = tk.Frame(left_col, bg="#091628", highlightthickness=1, highlightbackground="#16425b", padx=14, pady=12)
        persona_card.pack(fill="both", expand=True)
        tk.Label(persona_card, text="로토무 말투 & 옵션", bg="#091628", fg="#38e8ff", font=(font_kr, 9, "bold")).pack(anchor="w", pady=(0, 6))

        persona_var = tk.StringVar(value=cfg.get("persona_style", "classic"))
        for pid, (ptitle, _) in core.PERSONA_GUIDANCE.items():
            tk.Radiobutton(
                persona_card,
                text=ptitle,
                value=pid,
                variable=persona_var,
                command=lambda: (cfg.__setitem__("persona_style", persona_var.get()), core.save_config(cfg_path, cfg)),
                bg="#091628",
                fg="#e0f2fe",
                selectcolor="#050d18",
                activebackground="#091628",
                activeforeground="#67e8f9",
                font=(font_kr, 9),
            ).pack(anchor="w", pady=1)

        auto_speak_var = tk.BooleanVar(value=bool(cfg.get("auto_speak_replies", True)))
        tk.Checkbutton(
            persona_card,
            text="답변 로토무 목소리로 자동 재생",
            variable=auto_speak_var,
            command=lambda: (cfg.__setitem__("auto_speak_replies", auto_speak_var.get()), core.save_config(cfg_path, cfg)),
            bg="#091628",
            fg="#fed7aa",
            selectcolor="#050d18",
            activebackground="#091628",
            font=(font_kr, 9),
        ).pack(anchor="w", pady=(8, 2))

        startup_bat = core.get_startup_bat_path()
        win_startup_var = tk.BooleanVar(value=bool(startup_bat and startup_bat.exists()))

        def on_startup_toggle() -> None:
            ok, msg = core.toggle_windows_startup(win_startup_var.get())
            emit_log(msg)
            if not ok:
                win_startup_var.set(False)

        tk.Checkbutton(
            persona_card,
            text="Windows 부팅 시 자동 실행",
            variable=win_startup_var,
            command=on_startup_toggle,
            bg="#091628",
            fg="#fde68a",
            selectcolor="#050d18",
            activebackground="#091628",
            font=(font_kr, 9),
        ).pack(anchor="w", pady=2)

        # === CENTER COLUMN: ANIMATED ROTOM CORE ===
        center_col = tk.Frame(body, bg="#060e1c", highlightthickness=1, highlightbackground="#16425b")
        center_col.grid(row=0, column=1, sticky="nsew", padx=(0, 10))

        # Mood selector pills at top of center
        mood_bar = tk.Frame(center_col, bg="#060e1c")
        mood_bar.pack(fill="x", padx=12, pady=(10, 0))
        tk.Label(mood_bar, text="표정 전환:", bg="#060e1c", fg="#64748b", font=(font_kr, 8)).pack(side="left", padx=(0, 6))

        status_title_var = tk.StringVar(value="LISTENING")
        status_sub_var = tk.StringVar(value="듣고 있다로토...")

        def poke_rotom() -> None:
            next_mood = {"happy": "playful", "playful": "curious", "curious": "alert", "alert": "happy"}.get(
                rotom_face.mood, "happy"
            )
            rotom_face.set_mood(next_mood)
            lines = {
                "happy": "찌릿! 기분 최고다로토!",
                "playful": "히히, 간지럽다로토~!",
                "curious": "음? 뭔가 궁금한 게 있나로토?",
                "alert": "깜짝이야로토! 전기 충격 주의하라로토!",
            }
            status_sub_var.set(lines[next_mood])

        rotom_face = RotomFaceCanvas(center_col, width=380, height=400, on_poke=poke_rotom)

        for mk, mlbl in (("happy", "신남"), ("curious", "집중"), ("playful", "장난"), ("alert", "긴급")):
            tk.Button(
                mood_bar,
                text=mlbl,
                command=lambda m=mk: rotom_face.set_mood(m),
                bg="#0d2238",
                fg="#bae6fd",
                activebackground="#16425b",
                relief="flat",
                font=(font_kr, 8),
                padx=9,
                pady=2,
                cursor="hand2",
            ).pack(side="left", padx=3)

        rotom_face.pack(fill="both", expand=True, padx=6, pady=6)

        # Status Pill
        pill = tk.Frame(center_col, bg="#0b1a30", highlightthickness=1, highlightbackground="#1d4d6b", padx=20, pady=8)
        pill.pack(pady=(0, 8))
        tk.Label(pill, textvariable=status_title_var, bg="#0b1a30", fg="#e0fcff", font=(font_mono, 12, "bold")).pack()
        tk.Label(pill, textvariable=status_sub_var, bg="#0b1a30", fg="#94a3b8", font=(font_kr, 9)).pack()

        # Live Pipeline Badges: STT -> BAZE AI -> GPT-SoVITS
        pipe_row = tk.Frame(center_col, bg="#060e1c")
        pipe_row.pack(pady=(0, 12))
        pipe_labels: dict[str, tk.Label] = {}
        for idx, (pkey, ptext) in enumerate((("stt", "🎤 STT"), ("ai", "⚡ BAZE AI"), ("tts", "🔊 GPT-SoVITS"))):
            if idx > 0:
                tk.Label(pipe_row, text="→", bg="#060e1c", fg="#38bdf8", font=(font_mono, 10, "bold")).pack(side="left", padx=4)
            lbl = tk.Label(
                pipe_row,
                text=ptext,
                bg="#0a192e",
                fg="#64748b",
                font=(font_kr, 8, "bold"),
                padx=10,
                pady=4,
                highlightthickness=1,
                highlightbackground="#173852",
            )
            lbl.pack(side="left")
            pipe_labels[pkey] = lbl

        def set_pipeline_stage(stage: str, subtitle: str = "") -> None:
            def _do() -> None:
                for k, lbl in pipe_labels.items():
                    active = k == stage
                    lbl.configure(
                        bg="#16425b" if active else "#0a192e",
                        fg="#ffffff" if active else "#64748b",
                        highlightbackground="#38e8ff" if active else "#173852",
                    )
                if stage == "stt":
                    rotom_face.set_state("listening")
                    status_title_var.set("RECORDING")
                    status_sub_var.set(subtitle or "목소리를 듣고 있다로토...")
                elif stage == "ai":
                    rotom_face.set_state("thinking")
                    status_title_var.set("THINKING")
                    status_sub_var.set(subtitle or "BAZE AI로 생각 중이다로토...")
                elif stage == "tts":
                    rotom_face.set_state("speaking")
                    status_title_var.set("SPEAKING")
                    status_sub_var.set(subtitle or "로토무 목소리로 말하고 있다로토!")
                else:
                    rotom_face.set_state("idle")
                    status_title_var.set("LISTENING")
                    if subtitle:
                        status_sub_var.set(subtitle)

            root.after(0, _do)

        # === RIGHT COLUMN: ROTOM CONSOLE (AI CHAT + DIRECT TTS) ===
        right_col = tk.Frame(body, bg="#091628", highlightthickness=1, highlightbackground="#16425b")
        right_col.grid(row=0, column=2, sticky="nsew")

        con_hdr = tk.Frame(right_col, bg="#0b1c33", padx=12, pady=8)
        con_hdr.pack(fill="x")
        tk.Label(con_hdr, text="✨ ROTOM CONSOLE", bg="#0b1c33", fg="#67e8f9", font=(font_mono, 10, "bold")).pack(side="left")

        mode_container = tk.Frame(right_col, bg="#091628")
        mode_container.pack(fill="both", expand=True)

        chat_view = tk.Frame(mode_container, bg="#091628")
        tts_view = tk.Frame(mode_container, bg="#091628")

        def switch_console(mode: str) -> None:
            if mode == "chat":
                tts_view.pack_forget()
                chat_view.pack(fill="both", expand=True)
                btn_tab_chat.configure(bg="#154060", fg="#ffffff")
                btn_tab_tts.configure(bg="#0a1628", fg="#94a3b8")
            else:
                chat_view.pack_forget()
                tts_view.pack(fill="both", expand=True)
                btn_tab_tts.configure(bg="#154060", fg="#ffffff")
                btn_tab_chat.configure(bg="#0a1628", fg="#94a3b8")

        btn_tab_tts = tk.Button(
            con_hdr,
            text="🔊 문장 읽기",
            command=lambda: switch_console("tts"),
            bg="#0a1628",
            fg="#94a3b8",
            relief="flat",
            font=(font_kr, 8, "bold"),
            padx=8,
            pady=3,
            cursor="hand2",
        )
        btn_tab_tts.pack(side="right", padx=(4, 0))

        btn_tab_chat = tk.Button(
            con_hdr,
            text="💬 BAZE AI 대화",
            command=lambda: switch_console("chat"),
            bg="#154060",
            fg="#ffffff",
            relief="flat",
            font=(font_kr, 8, "bold"),
            padx=8,
            pady=3,
            cursor="hand2",
        )
        btn_tab_chat.pack(side="right")

        # -- Chat View --
        chat_box = scrolledtext.ScrolledText(
            chat_view,
            bg="#050d18",
            fg="#e2f3ff",
            relief="flat",
            font=(font_kr, 10),
            wrap="word",
            state="disabled",
            padx=12,
            pady=10,
        )
        chat_box.pack(fill="both", expand=True, padx=10, pady=(10, 6))
        chat_box.tag_configure("user", foreground="#67e8f9", font=(font_kr, 9, "bold"))
        chat_box.tag_configure("rotom", foreground="#fb923c", font=(font_kr, 9, "bold"))
        chat_box.tag_configure("body", foreground="#e6f4fa", font=(font_kr, 10))
        chat_box.tag_configure("sys", foreground="#94a3b8", font=(font_kr, 8))

        def append_chat(role: str, text: str, mood: str = "happy") -> None:
            def _do() -> None:
                chat_box.configure(state="normal")
                if role == "user":
                    chat_box.insert("end", "나\n", "user")
                    chat_box.insert("end", f"{text}\n\n", "body")
                elif role == "rotom":
                    mlbl = core.PINNED_EMOTIONS.get(mood, core.PINNED_EMOTIONS["default"])["label"]
                    chat_box.insert("end", f"⚡ ROTOM · {mlbl}\n", "rotom")
                    chat_box.insert("end", f"{text}\n\n", "body")
                else:
                    chat_box.insert("end", f"• {text}\n\n", "sys")
                chat_box.see("end")
                chat_box.configure(state="disabled")

            root.after(0, _do)

        append_chat(
            "rotom",
            "안녕하다로토! GPT-SoVITS 엔진과 고정 로토무 목소리가 준비됐다로토! 아래에서 바로 말을 걸거나 🎤 음성 버튼으로 질문해 달라로토!",
            "happy",
        )

        # Quick prompts
        quick_frame = tk.Frame(chat_view, bg="#091628")
        quick_frame.pack(fill="x", padx=10, pady=(0, 6))
        for qtxt in ("로토무 자기소개 해줘", "집중해서 코딩할 팁 알려줘", "오늘 기분 전환할 아이디어?"):
            tk.Button(
                quick_frame,
                text=qtxt,
                command=lambda q=qtxt: send_chat(q),
                bg="#0c1f36",
                fg="#bae6fd",
                activebackground="#15385c",
                relief="flat",
                anchor="w",
                font=(font_kr, 8),
                padx=8,
                pady=4,
                cursor="hand2",
            ).pack(fill="x", pady=2)

        input_row = tk.Frame(chat_view, bg="#091628")
        input_row.pack(fill="x", padx=10, pady=(2, 4))

        chat_var = tk.StringVar()
        chat_entry = tk.Entry(
            input_row,
            textvariable=chat_var,
            bg="#050d18",
            fg="#ffffff",
            insertbackground="#67e8f9",
            relief="flat",
            highlightthickness=1,
            highlightbackground="#1e4968",
            font=(font_kr, 10),
        )
        chat_entry.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 6))

        busy = {"flag": False}

        def set_busy(is_busy: bool) -> None:
            busy["flag"] = is_busy
            root.after(0, lambda: send_btn.configure(state="disabled" if is_busy else "normal"))

        def send_chat(override: str | None = None) -> None:
            if busy["flag"]:
                return
            msg = (override if override is not None else chat_var.get()).strip()
            if not msg:
                return
            if override is None:
                chat_var.set("")

            if cfg.get("baze_mode") == "direct" and (not cfg.get("baze_api_base") or not cfg.get("baze_api_key")):
                append_chat("sys", "먼저 상단 [⚙ BAZE AI · 설정]에서 BAZE AI API 주소와 키(또는 BAZE 앱 주소)를 입력해 주세요.")
                open_settings_modal()
                return
            if cfg.get("baze_mode") == "app" and not cfg.get("baze_app_url"):
                append_chat("sys", "먼저 상단 [⚙ BAZE AI · 설정]에서 BAZE 앱 주소를 입력해 주세요.")
                open_settings_modal()
                return

            append_chat("user", msg)
            set_busy(True)
            set_pipeline_stage("ai", "BAZE AI가 대답을 생각 중이다로토...")

            def _worker() -> None:
                try:
                    mood, reply = controller.ask_rotom_baze(cfg, msg)
                    root.after(0, lambda: rotom_face.set_mood(mood))
                    append_chat("rotom", reply, mood)
                    if cfg.get("auto_speak_replies", True):
                        set_pipeline_stage("tts", reply[:36] + ("..." if len(reply) > 36 else ""))
                        wav_path = controller.synthesize(cfg, reply, mood)
                        core.play_wav_file(wav_path)
                        time.sleep(min(6.0, max(1.8, len(reply) * 0.08)))
                    set_pipeline_stage("idle", "듣고 있다로토...")
                except Exception as exc:
                    append_chat("sys", str(exc))
                    root.after(0, lambda: rotom_face.set_mood("alert"))
                    set_pipeline_stage("idle", "잠시 오류가 났다로토...")
                finally:
                    set_busy(False)

            threading.Thread(target=_worker, daemon=True).start()

        def on_mic() -> None:
            if busy["flag"] and not recorder.recording:
                return
            if cfg.get("stt_mode") == "windows":
                set_busy(True)
                set_pipeline_stage("stt", "Windows 음성 인식으로 듣는 중...")
                mic_btn.configure(text="🎙", bg="#dc2626")

                def _w() -> None:
                    try:
                        spoken = core.windows_speech_recognize_once(12)
                        root.after(0, lambda: mic_btn.configure(text="🎤", bg="#0f766e"))
                        set_busy(False)
                        send_chat(spoken)
                    except Exception as exc:
                        append_chat("sys", str(exc))
                        root.after(0, lambda: mic_btn.configure(text="🎤", bg="#0f766e"))
                        set_pipeline_stage("idle", "듣고 있다로토...")
                        set_busy(False)

                threading.Thread(target=_w, daemon=True).start()
                return

            if not recorder.recording:
                try:
                    recorder.start()
                    mic_btn.configure(text="⏹", bg="#dc2626")
                    set_pipeline_stage("stt", "녹음 중! 말을 마치면 ⏹ 버튼을 눌러 달라로토!")
                except Exception as exc:
                    append_chat("sys", str(exc))
            else:
                mic_btn.configure(text="…", bg="#b45309")
                set_pipeline_stage("stt", "BAZE 음성 인식으로 변환 중...")

                def _done() -> None:
                    try:
                        rec_wav = core.get_app_data_dir() / "outputs" / "mic_question.wav"
                        recorder.stop_and_save(rec_wav)
                        spoken = controller.transcribe_audio_baze(cfg, rec_wav)
                        root.after(0, lambda: mic_btn.configure(text="🎤", bg="#0f766e"))
                        send_chat(spoken)
                    except Exception as exc:
                        append_chat("sys", str(exc))
                        root.after(0, lambda: mic_btn.configure(text="🎤", bg="#0f766e"))
                        set_pipeline_stage("idle", "듣고 있다로토...")

                threading.Thread(target=_done, daemon=True).start()

        mic_btn = tk.Button(
            input_row,
            text="🎤",
            command=on_mic,
            bg="#0f766e",
            fg="#ffffff",
            activebackground="#14b8a6",
            relief="flat",
            font=(font_kr, 10, "bold"),
            padx=10,
            pady=5,
            cursor="hand2",
        )
        mic_btn.pack(side="left", padx=(0, 5))

        send_btn = tk.Button(
            input_row,
            text="전송",
            command=send_chat,
            bg="#ea580c",
            fg="#ffffff",
            activebackground="#f97316",
            relief="flat",
            font=(font_kr, 9, "bold"),
            padx=12,
            pady=6,
            cursor="hand2",
        )
        send_btn.pack(side="left")

        chat_entry.bind("<Return>", lambda _e: send_chat())

        tk.Label(
            chat_view,
            text="BAZE AI가 답해요. 틀릴 수 있어요.",
            bg="#091628",
            fg="#475569",
            font=(font_kr, 8),
        ).pack(anchor="w", padx=12, pady=(0, 8))

        # -- Direct TTS View --
        tk.Label(
            tts_view,
            text="원하는 한국어 문장을 고정 로토무 목소리로 바로 읽어 줘요.",
            bg="#091628",
            fg="#bae6fd",
            font=(font_kr, 9),
        ).pack(anchor="w", padx=12, pady=(12, 8))

        emo_var = tk.StringVar(value="default")
        emo_wrap = tk.Frame(tts_view, bg="#091628")
        emo_wrap.pack(fill="x", padx=12, pady=(0, 8))
        for k, meta in core.PINNED_EMOTIONS.items():
            tk.Radiobutton(
                emo_wrap,
                text=meta["label"],
                value=k,
                variable=emo_var,
                bg="#091628",
                fg="#e0f2fe",
                selectcolor="#050d18",
                font=(font_kr, 8),
            ).pack(side="left", padx=(0, 6))

        tts_box = tk.Text(
            tts_view,
            height=7,
            bg="#050d18",
            fg="#ffffff",
            insertbackground="#67e8f9",
            relief="flat",
            highlightthickness=1,
            highlightbackground="#1e4968",
            font=(font_kr, 10),
            padx=10,
            pady=8,
        )
        tts_box.insert("1.0", "안녕하다로토! GPT-SoVITS랑 BAZE AI가 연결됐다로토!")
        tts_box.pack(fill="x", padx=12, pady=(0, 10))

        def speak_direct() -> None:
            txt = tts_box.get("1.0", "end").strip()
            if not txt:
                return
            emo = emo_var.get()
            set_pipeline_stage("tts", "고정 로토무 목소리로 합성 중...")

            def _w() -> None:
                try:
                    wav_path = controller.synthesize(cfg, txt, emo)
                    core.play_wav_file(wav_path)
                    time.sleep(min(5.0, max(1.5, len(txt) * 0.08)))
                except Exception as exc:
                    append_chat("sys", str(exc))
                finally:
                    set_pipeline_stage("idle", "듣고 있다로토...")

            threading.Thread(target=_w, daemon=True).start()

        tk.Button(
            tts_view,
            text="🔊 로토무 목소리로 말하기",
            command=speak_direct,
            bg="#0284c7",
            fg="#ffffff",
            activebackground="#0ea5e9",
            relief="flat",
            font=(font_kr, 10, "bold"),
            padx=16,
            pady=8,
            cursor="hand2",
        ).pack(anchor="w", padx=12)

        switch_console("chat")

        # ---- SETTINGS MODAL DIALOG (BAZE AI API + GPT-SoVITS) ----
        def show_settings_dialog() -> None:
            dlg = tk.Toplevel(root)
            dlg.title("BAZE AI · GPT-SoVITS 설정")
            dlg.geometry("580x500")
            dlg.configure(bg="#081426")
            dlg.transient(root)
            dlg.grab_set()

            wrap = tk.Frame(dlg, bg="#081426", padx=18, pady=14)
            wrap.pack(fill="both", expand=True)

            tk.Label(
                wrap,
                text="⚡ BAZE AI 연결 설정 (로컬 LLM 미사용)",
                bg="#081426",
                fg="#67e8f9",
                font=(font_kr, 11, "bold"),
            ).pack(anchor="w", pady=(0, 8))

            mode_var = tk.StringVar(value=cfg.get("baze_mode", "app"))
            m_row = tk.Frame(wrap, bg="#081426")
            m_row.pack(fill="x", pady=(0, 8))
            tk.Radiobutton(
                m_row,
                text="배포된 BAZE 앱 연결 (기본 · 키 입력 불필요)",
                value="app",
                variable=mode_var,
                bg="#081426",
                fg="#fed7aa",
                selectcolor="#050d18",
                font=(font_kr, 9, "bold"),
            ).pack(side="left", padx=(0, 14))
            tk.Radiobutton(
                m_row,
                text="BAZE AI API 직접 연결",
                value="direct",
                variable=mode_var,
                bg="#081426",
                fg="#e0f2fe",
                selectcolor="#050d18",
                font=(font_kr, 9, "bold"),
            ).pack(side="left")

            base_var = tk.StringVar(value=cfg.get("baze_api_base", ""))
            key_var = tk.StringVar(value=cfg.get("baze_api_key", ""))
            model_var = tk.StringVar(value=cfg.get("baze_model", "gpt-6-luna"))
            app_url_var = tk.StringVar(value=cfg.get("baze_app_url") or core.DEFAULT_BAZE_APP_URL)
            stt_var = tk.StringVar(value=cfg.get("stt_mode", "baze"))

            def add_field(lbl: str, var: tk.StringVar, show: str = "") -> None:
                tk.Label(wrap, text=lbl, bg="#081426", fg="#cbd5e1", font=(font_kr, 8)).pack(anchor="w", pady=(4, 1))
                tk.Entry(
                    wrap,
                    textvariable=var,
                    show=show,
                    bg="#050d18",
                    fg="#ffffff",
                    insertbackground="#67e8f9",
                    relief="flat",
                    highlightthickness=1,
                    highlightbackground="#1e4968",
                    font=(font_kr, 9),
                ).pack(fill="x", ipady=4)

            add_field("BAZE AI API 주소 (직접 연결 시)", base_var)
            add_field("BAZE API 키 (내 PC에만 안전하게 저장됨)", key_var, show="*")

            tk.Label(wrap, text="BAZE AI 모델 선택", bg="#081426", fg="#cbd5e1", font=(font_kr, 8)).pack(anchor="w", pady=(6, 2))
            mod_row = tk.Frame(wrap, bg="#081426")
            mod_row.pack(fill="x")
            for mid, mdesc in core.BAZE_LLM_MODELS:
                tk.Radiobutton(
                    mod_row,
                    text=mid,
                    value=mid,
                    variable=model_var,
                    bg="#081426",
                    fg="#bae6fd",
                    selectcolor="#050d18",
                    font=(font_mono, 8),
                ).pack(side="left", padx=(0, 12))

            add_field("배포된 BAZE 앱 주소 (예: https://rotomoo.baze.cloud)", app_url_var)

            tk.Label(wrap, text="음성 질문 인식(STT) 방식", bg="#081426", fg="#cbd5e1", font=(font_kr, 8)).pack(anchor="w", pady=(8, 2))
            s_row = tk.Frame(wrap, bg="#081426")
            s_row.pack(fill="x")
            tk.Radiobutton(
                s_row,
                text="BAZE 고정밀 한국어 STT (stt-async-v6)",
                value="baze",
                variable=stt_var,
                bg="#081426",
                fg="#e0f2fe",
                selectcolor="#050d18",
                font=(font_kr, 9),
            ).pack(side="left", padx=(0, 12))
            tk.Radiobutton(
                s_row,
                text="Windows 내장 음성 인식",
                value="windows",
                variable=stt_var,
                bg="#081426",
                fg="#e0f2fe",
                selectcolor="#050d18",
                font=(font_kr, 9),
            ).pack(side="left")

            tk.Label(
                wrap,
                text=f"설치된 GPT-SoVITS: {cfg.get('gpt_sovits_dir', '')}",
                bg="#081426",
                fg="#64748b",
                font=(font_kr, 8),
            ).pack(anchor="w", pady=(12, 8))

            def save_and_close() -> None:
                cfg["baze_mode"] = mode_var.get()
                cfg["baze_api_base"] = base_var.get().strip()
                cfg["baze_api_key"] = key_var.get().strip()
                cfg["baze_model"] = model_var.get().strip() or "gpt-6-luna"
                cfg["baze_app_url"] = app_url_var.get().strip()
                cfg["stt_mode"] = stt_var.get()
                core.save_config(cfg_path, cfg)
                refresh_diag_labels()
                dlg.destroy()

            btns = tk.Frame(wrap, bg="#081426")
            btns.pack(fill="x", side="bottom")
            tk.Button(
                btns,
                text="저장",
                command=save_and_close,
                bg="#ea580c",
                fg="#ffffff",
                relief="flat",
                font=(font_kr, 9, "bold"),
                padx=18,
                pady=6,
                cursor="hand2",
            ).pack(side="right")
            tk.Button(
                btns,
                text="취소",
                command=dlg.destroy,
                bg="#1e293b",
                fg="#cbd5e1",
                relief="flat",
                font=(font_kr, 9),
                padx=14,
                pady=6,
                cursor="hand2",
            ).pack(side="right", padx=(0, 8))

        def on_close_hud() -> None:
            cancel_event.set()
            rotom_face.stop()
            controller.stop_all()
            root.destroy()

        root.protocol("WM_DELETE_WINDOW", on_close_hud)

    def on_close_root() -> None:
        cancel_event.set()
        controller.stop_all()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close_root)
    show_boot_gate()
    root.mainloop()
    return 0


def run_selftest() -> int:
    """Range 이어받기 다운로드, BAZE AI 직접 연결(gpt-6-luna + stt-async-v6), BAZE 앱 연결, GPT-SoVITS 합성 검증."""
    import http.server
    import socketserver

    project_root = core.find_project_root()
    ref_dir = core.ensure_pinned_refs(project_root)
    sample_wav = (ref_dir / "rotom_ko_ref.wav").read_bytes()
    fake_pkg = b"ROTOM_SOVITS_PKG_" * 5000  # ~85 KB mock package for Range resume test

    captured: dict = {"polls": 0}

    class MockServer(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:
            pass

        def do_GET(self) -> None:
            if self.path == "/pkg.7z":
                rng = self.headers.get("Range")
                if rng and rng.startswith("bytes="):
                    start = int(rng.split("=", 1)[1].split("-")[0])
                    chunk = fake_pkg[start:]
                    self.send_response(206)
                    self.send_header("Content-Length", str(len(chunk)))
                    self.end_headers()
                    self.wfile.write(chunk)
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(fake_pkg)))
                self.end_headers()
                self.wfile.write(fake_pkg)
                return

            if self.path == "/api/rotom/status":
                body = json.dumps({"online": True, "aiReady": True}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)
                return

            if "/audio/transcriptions/op-123/" in self.path:
                captured["polls"] += 1
                payload = {"status": "completed", "text": "로토무 BAZE AI 연결 확인해 줘"}
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)
                return

            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            if self.path.endswith("/audio/transcriptions/"):
                body = json.dumps({"operation_id": "op-123", "status": "processing"}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)
                return
            if self.path.endswith("/chat/completions"):
                captured["baze_model"] = json.loads(raw.decode("utf-8")).get("model")
                resp = {"choices": [{"message": {"content": "[CURIOUS] 찌릿! BAZE AI랑 완벽하게 연결됐다로토!"}}]}
                body = json.dumps(resp, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)
                return
            if self.path == "/api/rotom/stt":
                body = json.dumps({"text": "앱 모드 음성 인식 성공"}, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)
                return
            if self.path == "/api/rotom/chat":
                sse = 'data: {"mood":"happy"}\n\ndata: {"delta":"BAZE 앱 모드도 잘 된다로토!"}\n\ndata: {"done":true}\n\n'
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                self.wfile.write(sse.encode("utf-8"))
                return
            if self.path == "/tts":
                req_json = json.loads(raw.decode("utf-8"))
                captured["tts_ref"] = req_json.get("ref_audio_path")
                if req_json.get("text") == "ffmpeg_fallback_test" and float(req_json.get("speed_factor", 1.0)) != 1.0:
                    err = json.dumps({"message": "tts failed", "Exception": "[WinError 2] ffmpeg not found"}).encode("utf-8")
                    self.send_response(400)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(err)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "audio/wav")
                self.send_header("Content-Length", str(len(sample_wav)))
                self.end_headers()
                self.wfile.write(sample_wav)
                return
            self.send_response(404)
            self.end_headers()

    with socketserver.TCPServer(("127.0.0.1", 0), MockServer) as httpd:
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                # 1. Test Range resume download + progress callback
                dl_dest = Path(tmp) / "pkg.7z"
                dl_dest.with_suffix(".7z.part").write_bytes(fake_pkg[:20000])
                progress_hits: list[int] = []
                core.download_file_with_resume(
                    f"http://127.0.0.1:{port}/pkg.7z",
                    dl_dest,
                    progress_cb=lambda d, tot, _s: progress_hits.append(d),
                )
                assert dl_dest.read_bytes() == fake_pkg

                # 2. Test BAZE Direct AI (stt-async-v6 poll + gpt-6-luna + curious ref TTS)
                ctrl = core.RotomServiceController(lambda _m: None)
                cfg = {
                    "host": "127.0.0.1",
                    "port": port,
                    "ref_audio_path": str(ref_dir / "rotom_ko_ref.wav"),
                    "prompt_text": core.PINNED_EMOTIONS["default"]["prompt"],
                    "emotion_refs": {
                        "curious": {
                            "ref_audio_path": str(ref_dir / "rotom_ko_curious.wav"),
                            "prompt_text": core.PINNED_EMOTIONS["curious"]["prompt"],
                        }
                    },
                    "baze_mode": "direct",
                    "baze_api_base": f"http://127.0.0.1:{port}",
                    "baze_api_key": "test-baze-key",
                    "baze_model": "gpt-6-luna",
                    "baze_app_url": f"http://127.0.0.1:{port}",
                }
                q = ctrl.transcribe_audio_baze(cfg, ref_dir / "rotom_ko_happy.wav")
                assert q == "로토무 BAZE AI 연결 확인해 줘"
                mood, reply = ctrl.ask_rotom_baze(cfg, q)
                assert mood == "curious" and "BAZE AI" in reply
                wav_out = ctrl.synthesize(cfg, reply, mood)
                assert wav_out.exists() and captured["tts_ref"].endswith("rotom_ko_curious.wav")

                # 3. Test BAZE App URL mode (status + STT + SSE chat) & default URL
                assert core.DEFAULT_BAZE_APP_URL == "https://rotomoo.baze.cloud"
                cfg["baze_mode"] = "app"
                st = core.check_baze_app_status(cfg["baze_app_url"])
                assert st.get("online") and st.get("aiReady")
                q2 = ctrl.transcribe_audio_baze(cfg, ref_dir / "rotom_ko_happy.wav")
                assert q2 == "앱 모드 음성 인식 성공"
                m2, r2 = ctrl.ask_rotom_baze(cfg, "안녕")
                assert m2 == "happy" and "BAZE 앱 모드" in r2

                # 4. Test ffmpeg speed_factor=1.0 auto fallback
                wav_fb = ctrl.synthesize({**cfg, "speed_factor": 1.05}, "ffmpeg_fallback_test", "curious")
                assert wav_fb.exists()

                # 5. Test SovitsCorsProxy (CORS headers + web relative path -> staged ASCII path)
                import socket
                import urllib.request

                fake_sovits = Path(tmp) / "fake_sovits"
                (fake_sovits / "GPT_SoVITS" / "pretrained_models" / "gsv-v2final-pretrained").mkdir(parents=True)
                (fake_sovits / "GPT_SoVITS" / "pretrained_models" / "gsv-v2final-pretrained" / "s1bert25hz-5kh-longer-epoch=12-step=369668.ckpt").write_bytes(b"ckpt")
                (fake_sovits / "GPT_SoVITS" / "pretrained_models" / "gsv-v2final-pretrained" / "s2G2333k.pth").write_bytes(b"pth")
                staged = core.stage_refs_into_sovits(fake_sovits, cfg)
                assert staged.get("rotom_ko_ref.wav") == "rotom_ref/rotom_ko_ref.wav"
                cfg_rel, _dev, _half = core.prepare_rotom_tts_config(fake_sovits, sys.executable, core.build_sovits_env(fake_sovits), lambda _m: None)
                assert cfg_rel == "GPT_SoVITS/configs/rotom_tts_infer.yaml"
                assert (fake_sovits / cfg_rel).exists()

                with socket.socket() as s:
                    s.bind(("127.0.0.1", 0))
                    proxy_port = s.getsockname()[1]
                proxy = core.SovitsCorsProxy("127.0.0.1", proxy_port, f"http://127.0.0.1:{port}", staged, device_label="cpu")
                proxy.start()
                try:
                    req = urllib.request.Request(f"http://127.0.0.1:{proxy_port}/health", method="GET")
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        assert resp.headers.get("Access-Control-Allow-Origin") == "*"
                        assert resp.headers.get("Access-Control-Allow-Private-Network") == "true"
                        assert json.loads(resp.read().decode("utf-8")).get("ok") is True
                    p_status, p_wav = core.http_post_json(
                        f"http://127.0.0.1:{proxy_port}/tts",
                        {"text": "안녕", "text_lang": "ko", "ref_audio_path": "gpt-sovits/ref/rotom_ko_curious.wav", "prompt_lang": "ko"},
                        timeout=10.0,
                    )
                    assert p_status == 200 and len(p_wav) > 100
                    assert captured["tts_ref"] == "rotom_ref/rotom_ko_curious.wav"
                finally:
                    proxy.stop()

                print(
                    json.dumps(
                        {
                            "selftest": "PASS",
                            "default_app_url": core.DEFAULT_BAZE_APP_URL,
                            "range_resume_bytes": len(fake_pkg),
                            "baze_model": captured["baze_model"],
                            "stt_polls": captured["polls"],
                            "matched_ref": captured["tts_ref"],
                            "baze_app_stt": q2,
                            "baze_app_reply": r2,
                            "cors_proxy": "OK",
                        },
                        ensure_ascii=False,
                    )
                )
        finally:
            httpd.shutdown()
    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    parser = argparse.ArgumentParser(description=APP_TITLE)
    parser.add_argument("--auto", action="store_true", help="이전 자동 실행 바로가기 호환 옵션 (기본 자동 부팅)")
    parser.add_argument("--selftest", action="store_true", help="다운로드·BAZE AI·GPT-SoVITS 파이프라인 자체 검증")
    args = parser.parse_args()
    if args.selftest:
        return run_selftest()
    return run_gui()


if __name__ == "__main__":
    raise SystemExit(main())
