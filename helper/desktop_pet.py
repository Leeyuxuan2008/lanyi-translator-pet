from __future__ import annotations

import json
import random
import tkinter as tk
from pathlib import Path

from PIL import Image, ImageTk

BASE_DIR = Path(__file__).resolve().parent
PET_DIR = BASE_DIR.parent / "pets" / "lanyi"
BACKGROUND = "#FF00FE"
NORMAL_WIDTH = 146
FOCUS_SCALE = 0.58
DRAG_THRESHOLD = 6


class DesktopPet:
    def __init__(self, app) -> None:
        self.app = app
        self.manifest = json.loads((PET_DIR / "pet.json").read_text(encoding="utf-8"))
        self.sheet = Image.open(PET_DIR / self.manifest["spritesheet"]).convert("RGBA")
        self.focus_mode = bool(app.config.get("petFocusMode"))
        self.state = "idle"
        self.frame_index = 0
        self.frame_cache: dict[tuple[str, bool], list[ImageTk.PhotoImage]] = {}
        self.photo = None
        self.press = None
        self.dragged = False
        self.single_click_after = None
        self.reset_after = None
        self.idle_random_after = None
        self.random = random.Random()

        self.window = tk.Toplevel(app.root)
        self.window.title("蓝译桌面宠物")
        self.window.overrideredirect(True)
        self.window.attributes("-topmost", True)
        self.window.configure(bg=BACKGROUND)
        self.window.attributes("-alpha", 0.32 if self.focus_mode else 1.0)
        self.window.attributes("-transparentcolor", BACKGROUND)
        self.window.protocol("WM_DELETE_WINDOW", app.quit)
        self.label = tk.Label(self.window, bg=BACKGROUND, borderwidth=0, cursor="hand2")
        self.label.pack(fill="both", expand=True)

        self.window.bind("<ButtonPress-1>", self.on_press)
        self.window.bind("<B1-Motion>", self.on_drag)
        self.window.bind("<ButtonRelease-1>", self.on_release)
        self.window.bind("<Double-Button-1>", self.on_double_click)
        self.window.bind("<Button-3>", self.on_right_click)
        self.window.bind("<Button-2>", self.on_middle_click)

        width, height = self.window_size()
        saved_position = app.config.get("petPosition")
        if (
            isinstance(saved_position, list)
            and len(saved_position) == 2
            and all(isinstance(value, int) for value in saved_position)
        ):
            x, y = saved_position
        else:
            screen_width = self.window.winfo_screenwidth()
            screen_height = self.window.winfo_screenheight()
            x = max(20, screen_width - width - 100)
            y = max(20, screen_height - height - 140)
        self.window.geometry(f"{width}x{height}+{x}+{y}")
        self.set_state("idle")
        self.tick()
        self.schedule_idle_random()

    def window_size(self) -> tuple[int, int]:
        scale = FOCUS_SCALE if self.focus_mode else 1.0
        return (
            max(1, round(NORMAL_WIDTH * scale)),
            max(1, round(NORMAL_WIDTH * self.manifest["atlas"]["frameHeight"] / self.manifest["atlas"]["frameWidth"] * scale)),
        )

    def frames_for(self, state: str) -> list[ImageTk.PhotoImage]:
        key = (state, self.focus_mode)
        if key in self.frame_cache:
            return self.frame_cache[key]
        atlas = self.manifest["atlas"]
        definition = self.manifest["states"][state]
        frame_width = atlas["frameWidth"]
        frame_height = atlas["frameHeight"]
        width, height = self.window_size()
        photos = []
        for index in range(definition["frames"]):
            left = index * frame_width
            top = definition["row"] * frame_height
            frame = self.sheet.crop((left, top, left + frame_width, top + frame_height))
            frame = frame.resize((width, height), Image.Resampling.LANCZOS)
            background = Image.new("RGBA", frame.size, BACKGROUND)
            opaque_mask = frame.getchannel("A").point(lambda alpha: 255 if alpha >= 64 else 0)
            background.paste(frame, (0, 0), opaque_mask)
            photos.append(ImageTk.PhotoImage(background.convert("RGB")))
        self.frame_cache[key] = photos
        return photos

    def set_state(self, state: str) -> None:
        if state not in self.manifest["states"]:
            state = "idle"
        self.state = state
        self.frame_index = 0
        self.frames = self.frames_for(state)
        self.apply_frame()

    def apply_frame(self) -> None:
        self.photo = self.frames[self.frame_index]
        self.label.configure(image=self.photo)

    def tick(self) -> None:
        if not self.window.winfo_exists():
            return
        definition = self.manifest["states"][self.state]
        if self.frame_index + 1 >= len(self.frames):
            if definition.get("loop", True):
                self.frame_index = 0
            else:
                self.set_state("idle")
        else:
            self.frame_index += 1
        self.apply_frame()
        delay = max(40, round(1000 / float(definition.get("fps", 6))))
        self.window.after(delay, self.tick)

    def schedule_idle_random(self) -> None:
        if self.idle_random_after:
            self.window.after_cancel(self.idle_random_after)
        self.idle_random_after = self.window.after(
            self.random.randint(120000, 240000), self.play_idle_random
        )

    def play_idle_random(self) -> None:
        if not self.focus_mode and self.state == "idle":
            self.set_state(self.random.choice(["idle_random_1", "idle_random_2"]))
        self.schedule_idle_random()

    def show_working(self) -> None:
        if self.reset_after:
            self.window.after_cancel(self.reset_after)
        self.set_state("working")
        self.reset_after = self.window.after(1200, self.reset_idle)

    def reset_idle(self) -> None:
        self.reset_after = None
        self.set_state("idle")

    def cancel_single_click(self) -> None:
        if self.single_click_after:
            self.window.after_cancel(self.single_click_after)
            self.single_click_after = None

    def on_press(self, event) -> None:
        self.press = (event.x_root, event.y_root, self.window.winfo_x(), self.window.winfo_y())
        self.dragged = False

    def on_drag(self, event) -> None:
        if not self.press:
            return
        start_x, start_y, window_x, window_y = self.press
        dx = event.x_root - start_x
        dy = event.y_root - start_y
        if not self.dragged and (dx * dx + dy * dy) < DRAG_THRESHOLD * DRAG_THRESHOLD:
            return
        if not self.dragged:
            self.dragged = True
            self.cancel_single_click()
        self.set_drag_state(dx)
        self.window.geometry(f"+{window_x + dx}+{window_y + dy}")

    def set_drag_state(self, dx: int) -> None:
        target = "running_left" if dx < 0 else "running_right"
        if self.state != target:
            self.set_state(target)

    def on_release(self, event) -> None:
        if self.dragged:
            self.app.config["petPosition"] = [self.window.winfo_x(), self.window.winfo_y()]
            self.app.save_runtime_config()
            self.press = None
            self.dragged = False
            self.set_state("idle")
            return
        if self.press:
            self.press = None
            self.cancel_single_click()
            self.single_click_after = self.window.after(260, self.start_ocr)

    def on_double_click(self, _event) -> None:
        self.cancel_single_click()
        self.press = None
        self.dragged = False
        self.show_working()
        self.app.start_clipboard()

    def start_ocr(self) -> None:
        self.single_click_after = None
        self.show_working()
        self.app.start_ocr()

    def on_right_click(self, _event) -> None:
        self.cancel_single_click()
        old_width, old_height = self.window_size()
        center_x = self.window.winfo_x() + old_width // 2
        bottom_y = self.window.winfo_y() + old_height
        self.focus_mode = not self.focus_mode
        self.app.config["petFocusMode"] = self.focus_mode
        self.app.save_runtime_config()
        self.window.attributes("-alpha", 0.32 if self.focus_mode else 1.0)
        if self.focus_mode and self.state.startswith("idle_random"):
            self.set_state("idle")
        width, height = self.window_size()
        x = center_x - width // 2
        y = bottom_y - height
        self.window.geometry(f"{width}x{height}+{x}+{y}")
        self.set_state("idle")

    def on_middle_click(self, _event) -> None:
        self.cancel_single_click()
        self.show_working()
        self.app.show_settings()