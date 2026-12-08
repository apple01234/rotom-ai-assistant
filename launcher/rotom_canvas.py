"""ROTOM SYSTEM 애니메이션 로토무 코어 & 방사형 오디오 비주얼라이저 캔버스 (Tkinter)."""

from __future__ import annotations

import math
import random
import time
import tkinter as tk
from typing import Callable


class RotomFaceCanvas(tk.Canvas):
    """사이버 그리드 + 방사형 비주얼라이저 + 표정·깜빡임·스파크 반응형 로토무 얼굴 캔버스."""

    def __init__(
        self,
        parent: tk.Widget,
        width: int = 380,
        height: int = 380,
        compact: bool = False,
        on_poke: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(
            parent,
            width=width,
            height=height,
            bg="#060e1c",
            highlightthickness=0,
            bd=0,
            cursor="hand2" if on_poke else "",
        )
        self.w = width
        self.h = height
        self.compact = compact
        self.on_poke = on_poke

        self.mood = "happy"  # happy | curious | playful | alert
        self.state = "idle"  # idle | booting | listening | thinking | speaking
        self.boot_progress = 0.0

        self._t = 0.0
        self._blink_timer = 2.8
        self._is_blinking = False
        self._spark_until = 0.0
        self._alive = True

        self.bind("<Configure>", self._on_resize)
        if on_poke:
            self.bind("<Button-1>", self._handle_click)

        self._tick()

    def _on_resize(self, event: tk.Event) -> None:
        if event.width > 120 and event.height > 120:
            self.w = event.width
            self.h = event.height

    def _handle_click(self, _event: tk.Event) -> None:
        self._spark_until = time.monotonic() + 0.65
        if self.on_poke:
            self.on_poke()

    def set_mood(self, mood: str) -> None:
        if mood in ("happy", "curious", "playful", "alert"):
            self.mood = mood
        else:
            self.mood = "happy"

    def set_state(self, state: str) -> None:
        self.state = state

    def set_boot_progress(self, pct: float) -> None:
        self.boot_progress = max(0.0, min(100.0, pct))

    def stop(self) -> None:
        self._alive = False

    def _tick(self) -> None:
        if not self._alive:
            return
        try:
            self._t += 0.055
            self._blink_timer -= 0.045
            if self._blink_timer <= 0:
                if not self._is_blinking:
                    self._is_blinking = True
                    self._blink_timer = 0.13
                else:
                    self._is_blinking = False
                    self._blink_timer = random.uniform(2.6, 5.2)
            self._render()
            self.after(42, self._tick)
        except tk.TclError:
            self._alive = False

    def _render(self) -> None:
        self.delete("all")
        w, h = self.w, self.h
        cx, cy = w / 2.0, h / 2.0 - (4 if self.compact else 10)
        scale = min(w, h) / (250.0 if self.compact else 350.0)

        # 1. Cyber grid background
        grid_step = max(24, int(34 * scale))
        for x in range(0, int(w) + grid_step, grid_step):
            self.create_line(x, 0, x, h, fill="#0b1b31", width=1)
        for y in range(0, int(h) + grid_step, grid_step):
            self.create_line(0, y, w, y, fill="#0b1b31", width=1)

        # 2. Bottom pixel city skyline (matching ROTOM SYSTEM HUD theme)
        if not self.compact:
            base_y = h - 6
            self.create_line(0, base_y, w, base_y, fill="#10b981", width=2)
            bar_w = 18
            for idx, bx in enumerate(range(0, int(w), bar_w)):
                bh = 8 + ((idx * 17) % 24)
                col = "#0d4a4c" if idx % 3 else "#136f63"
                self.create_rectangle(bx + 2, base_y - bh, bx + bar_w - 2, base_y, fill=col, outline="")

        # 3. Radial audio visualizer bars (48 bars)
        bar_count = 40 if self.compact else 52
        inner_r = 74 * scale
        sparking = time.monotonic() < self._spark_until

        for i in range(bar_count):
            ang = (i / bar_count) * math.tau - math.pi / 2
            wave = math.sin(self._t * 3.2 + i * 0.55) * 0.5 + 0.5
            wave2 = math.cos(self._t * 5.4 - i * 0.35) * 0.5 + 0.5
            if self.state == "speaking":
                amp = 8 + 26 * (0.35 * wave + 0.65 * wave2)
            elif self.state == "listening":
                amp = 8 + 18 * wave
            elif self.state == "thinking":
                amp = 6 + 15 * (math.sin(self._t * 6.5 - i * 0.45) * 0.5 + 0.5)
            elif self.state == "booting":
                filled = (i / bar_count) * 100.0 <= self.boot_progress
                amp = (18 if filled else 5) + 4 * wave
            else:
                amp = 5 + 9 * wave

            if sparking:
                amp += 12 * random.random()

            r1 = inner_r
            r2 = inner_r + amp * scale
            x1, y1 = cx + math.cos(ang) * r1, cy + math.sin(ang) * r1
            x2, y2 = cx + math.cos(ang) * r2, cy + math.sin(ang) * r2

            if self.mood == "alert" or sparking:
                bar_col = "#fb923c" if i % 2 == 0 else "#38e8ff"
            elif self.state == "booting":
                bar_col = "#38e8ff" if (i / bar_count) * 100.0 <= self.boot_progress else "#14344d"
            elif self.state == "speaking":
                bar_col = "#5eead4" if i % 2 == 0 else "#22d3ee"
            else:
                bar_col = "#22d3ee"

            self.create_line(x1, y1, x2, y2, fill=bar_col, width=max(2, int(2.6 * scale)), capstyle="round")

        # 4. Outer plasma rings + electric lightning wings
        bob = math.sin(self._t * 2.1) * 4.5 * scale
        rcy = cy + bob
        ring_r = 66 * scale
        self.create_oval(
            cx - ring_r,
            rcy - ring_r,
            cx + ring_r,
            rcy + ring_r,
            outline="#155e75",
            width=max(2, int(2.5 * scale)),
        )

        # Left & Right cyan electric plasma wings (iconic Rotom silhouette)
        wing_col = "#38e8ff" if self.mood != "alert" else "#f97316"
        lw = [
            cx - 56 * scale, rcy - 4 * scale,
            cx - 94 * scale, rcy - 22 * scale,
            cx - 76 * scale, rcy + 2 * scale,
            cx - 98 * scale, rcy + 16 * scale,
            cx - 54 * scale, rcy + 14 * scale,
        ]
        rw = [
            cx + 56 * scale, rcy - 4 * scale,
            cx + 94 * scale, rcy - 22 * scale,
            cx + 76 * scale, rcy + 2 * scale,
            cx + 98 * scale, rcy + 16 * scale,
            cx + 54 * scale, rcy + 14 * scale,
        ]
        self.create_polygon(lw, fill="", outline=wing_col, width=max(2, int(2.4 * scale)), smooth=False)
        self.create_polygon(rw, fill="", outline=wing_col, width=max(2, int(2.4 * scale)), smooth=False)

        # Top plasma spike
        horn = [
            cx - 10 * scale, rcy - 52 * scale,
            cx + 3 * scale, rcy - 86 * scale,
            cx + 12 * scale, rcy - 52 * scale,
        ]
        self.create_polygon(horn, fill="#ff6a1a", outline="#38e8ff", width=max(1, int(2 * scale)))

        # 5. Rotom orange core body (layered for warm neon depth)
        aura_r = 60 * scale
        self.create_oval(
            cx - aura_r,
            rcy - aura_r,
            cx + aura_r,
            rcy + aura_r,
            fill="#5e2107",
            outline="#ff8c42",
            width=max(2, int(2.5 * scale)),
        )
        body_r = 54 * scale
        body_col = "#ff4e14" if self.mood != "alert" else "#ef4444"
        self.create_oval(
            cx - body_r,
            rcy - body_r,
            cx + body_r,
            rcy + body_r,
            fill=body_col,
            outline="#ffa766",
            width=max(1, int(1.6 * scale)),
        )
        # Inner bright highlight
        self.create_oval(
            cx - 34 * scale,
            rcy - 44 * scale,
            cx + 16 * scale,
            rcy - 16 * scale,
            fill="#ff7b38",
            outline="",
        )

        # 6. Expressive cyan eyes
        eye_y = rcy - 6 * scale
        eye_dx = 21 * scale
        eye_rx = 11.5 * scale
        eye_ry = 16.5 * scale

        for side in (-1, 1):
            ex = cx + side * eye_dx
            wink_this = self.mood == "playful" and side == 1
            if self._is_blinking or wink_this:
                self.create_arc(
                    ex - eye_rx,
                    eye_y - 6 * scale,
                    ex + eye_rx,
                    eye_y + 10 * scale,
                    start=15,
                    extent=150,
                    style="arc",
                    outline="#e0fcff",
                    width=max(3, int(3.5 * scale)),
                )
            else:
                # Outer cyan glow
                self.create_oval(
                    ex - eye_rx - 2 * scale,
                    eye_y - eye_ry - 2 * scale,
                    ex + eye_rx + 2 * scale,
                    eye_y + eye_ry + 2 * scale,
                    fill="#22d3ee",
                    outline="",
                )
                # Bright icy core
                self.create_oval(
                    ex - eye_rx,
                    eye_y - eye_ry,
                    ex + eye_rx,
                    eye_y + eye_ry,
                    fill="#a5f3fc",
                    outline="#ffffff",
                    width=max(1, int(1.4 * scale)),
                )
                # Center cyan pupil / shine
                px_off = (3 * math.sin(self._t * 1.4) if self.state == "thinking" else 0) * scale
                self.create_oval(
                    ex - 5 * scale + px_off,
                    eye_y - 8 * scale,
                    ex + 3 * scale + px_off,
                    eye_y + 2 * scale,
                    fill="#ffffff",
                    outline="",
                )
                # Alert angry brow slash
                if self.mood == "alert":
                    y_in = eye_y - 10 * scale
                    y_out = eye_y - 19 * scale
                    x1 = ex - side * 14 * scale
                    x2 = ex + side * 14 * scale
                    self.create_line(x1, y_in, x2, y_out, fill="#7f1d1d", width=max(3, int(4 * scale)))

        # 7. Mouth (animated while speaking, mood-aware when idle)
        my = rcy + 20 * scale
        if self.state == "speaking":
            open_h = (5 + 9 * (math.sin(self._t * 9.5) * 0.5 + 0.5)) * scale
            self.create_oval(
                cx - 12 * scale,
                my - open_h * 0.4,
                cx + 12 * scale,
                my + open_h,
                fill="#ffffff",
                outline="#22d3ee",
                width=max(1, int(1.6 * scale)),
            )
        elif self.mood == "curious" or self.state == "thinking":
            self.create_oval(
                cx - 6 * scale,
                my - 3 * scale,
                cx + 6 * scale,
                my + 8 * scale,
                fill="#ffffff",
                outline="#38e8ff",
                width=max(1, int(1.4 * scale)),
            )
        elif self.mood == "alert":
            self.create_line(
                cx - 12 * scale, my + 4 * scale,
                cx - 4 * scale, my - 2 * scale,
                cx + 4 * scale, my + 4 * scale,
                cx + 12 * scale, my - 2 * scale,
                fill="#ffffff",
                width=max(2, int(2.6 * scale)),
            )
        else:
            # Classic happy Rotom grin
            self.create_arc(
                cx - 15 * scale,
                my - 10 * scale,
                cx + 15 * scale,
                my + 13 * scale,
                start=190,
                extent=160,
                fill="#ffffff",
                outline="#ffffff",
                style="chord",
            )
