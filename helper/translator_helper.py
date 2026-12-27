from __future__ import annotations

import argparse
import ctypes
import json
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
import tkinter as tk

from PIL import Image, ImageEnhance, ImageGrab, ImageTk

from desktop_pet import DesktopPet

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "helper-config.json"
OCR_SCRIPT = BASE_DIR / "ocr.ps1"
CREATE_NO_WINDOW = 0x08000000
SKY = "#79C8FF"
INK = "#10151C"
MUTED = "#94A3B8"
POPUP_WIDTH = 390
POPUP_HEIGHT = 420
DEFAULT_CONFIG = {
    "endpoint": "https://api.moonshot.cn/v1/chat/completions",
    "model": "kimi-k3",
    "apiKey": "",
    "petCommandFile": "",
}


def enable_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def virtual_screen() -> tuple[int, int, int, int]:
    if sys.platform == "win32":
        user32 = ctypes.windll.user32
        return (
            int(user32.GetSystemMetrics(76)),
            int(user32.GetSystemMetrics(77)),
            int(user32.GetSystemMetrics(78)),
            int(user32.GetSystemMetrics(79)),
        )
    return (0, 0, 1920, 1080)


def load_config() -> dict:
    config = dict(DEFAULT_CONFIG)
    try:
        saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if isinstance(saved, dict):
            config.update(saved)
    except FileNotFoundError:
        pass
    except Exception:
        pass
    return config


def save_config(config: dict) -> None:
    CONFIG_PATH.write_text(
        json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def run_ocr(image: Image.Image) -> str:
    prepared = image.convert("RGB")
    width, height = prepared.size
    largest = max(width, height)
    if largest > 2400:
        scale = 2400 / largest
        prepared = prepared.resize(
            (max(1, round(width * scale)), max(1, round(height * scale))),
            Image.Resampling.LANCZOS,
        )
    elif largest < 1800:
        scale = min(2.0, 1800 / largest)
        prepared = prepared.resize(
            (max(1, round(width * scale)), max(1, round(height * scale))),
            Image.Resampling.LANCZOS,
        )

    with tempfile.TemporaryDirectory(prefix="lanyi-ocr-") as temp_dir:
        image_path = Path(temp_dir) / "selection.png"
        prepared.save(image_path, "PNG")
        command = [
            r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(OCR_SCRIPT),
            "-ImagePath",
            str(image_path),
        ]
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=45,
            creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        output = completed.stdout.strip()
        try:
            payload = json.loads(output.splitlines()[-1]) if output else {}
        except Exception:
            payload = {}
        if completed.returncode != 0 or not payload.get("ok"):
            message = payload.get("error") or completed.stderr.strip() or output
            raise RuntimeError(message or "Windows OCR 识别失败。")
        return str(payload.get("text") or "").strip()


def content_text(content) -> str:
    if isinstance(content, list):
        return "".join(
            str(part.get("text") or "") for part in content if isinstance(part, dict)
        )
    return str(content or "")


def iter_sse_data(response):
    data_lines = []
    for raw_line in response:
        line = raw_line.decode("utf-8").rstrip("\r\n")
        if not line:
            if data_lines:
                yield "\n".join(data_lines)
                data_lines = []
            continue
        if line.startswith(":"):
            continue
        if line.startswith("data:"):
            data_lines.append(line[5:].lstrip())
    if data_lines:
        yield "\n".join(data_lines)


def translate_text(text: str, config: dict, on_delta=None) -> str:
    api_key = str(config.get("apiKey") or "").strip()
    if not api_key:
        raise RuntimeError("尚未配置 Kimi API Key。")
    endpoint = str(config.get("endpoint") or DEFAULT_CONFIG["endpoint"]).strip()
    model = str(config.get("model") or DEFAULT_CONFIG["model"]).strip()
    request_body = {
        "model": model,
        "stream": True,
        "reasoning_effort": "low",
        "messages": [
            {
                "role": "system",
                "content": (
                    "你是专业翻译引擎。把用户提供的英文准确、自然地翻译成简体中文。"
                    "只输出译文，不加引号、解释、注音或额外标题。"
                    "保留原有段落、列表、链接、代码和专业术语；不要遗漏内容。"
                ),
            },
            {"role": "user", "content": text},
        ],
    }
    request = urllib.request.Request(
        endpoint,
        data=json.dumps(request_body, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "Accept": "text/event-stream",
        },
        method="POST",
    )
    try:
        parts = []
        with urllib.request.urlopen(request, timeout=75) as response:
            for data in iter_sse_data(response):
                if data == "[DONE]":
                    break
                payload = json.loads(data)
                if payload.get("error"):
                    raise RuntimeError(
                        str(payload["error"].get("message") or "翻译接口返回错误。")
                    )
                choices = payload.get("choices") or []
                if not choices:
                    continue
                delta = choices[0].get("delta", {})
                content = content_text(delta.get("content"))
                if content:
                    parts.append(content)
                    if on_delta:
                        on_delta(content)
    except urllib.error.HTTPError as error:
        try:
            payload = json.loads(error.read().decode("utf-8"))
            message = payload.get("error", {}).get("message")
        except Exception:
            message = None
        if error.code in (401, 403):
            message = "API Key 无效或没有访问权限，请在中键打开的设置页检查。"
        elif error.code == 429:
            detail = str(message or "").lower()
            if "insufficient balance" in detail or "suspended" in detail:
                message = "Kimi API 账户余额不足或服务已暂停，请充值或检查套餐与账单后重试。"
            else:
                message = "翻译接口请求过于频繁，请稍候再试。"
        raise RuntimeError(message or f"翻译接口返回 HTTP {error.code}。") from error
    except urllib.error.URLError as error:
        raise RuntimeError("无法连接翻译接口，请检查网络和接口地址。") from error

    translated = "".join(parts).strip()
    if not translated:
        raise RuntimeError("翻译接口没有返回译文。")
    return translated


def bind_escape_recursive(widget: tk.Misc, callback) -> None:
    widget.bind("<Escape>", callback)
    for child in widget.winfo_children():
        bind_escape_recursive(child, callback)


def clamp_popup_position(
    region: tuple[int, int, int, int], width: int, height: int
) -> tuple[int, int]:
    screen_x, screen_y, screen_w, screen_h = virtual_screen()
    left, top, right, bottom = region
    margin = 12
    gap = 12
    candidates = [
        (right + gap, top),
        (left - width - gap, top),
        (left, bottom + gap),
        (left, top - height - gap),
        (right + gap, bottom - height),
    ]
    for x, y in candidates:
        if (
            screen_x + margin <= x <= screen_x + screen_w - width - margin
            and screen_y + margin <= y <= screen_y + screen_h - height - margin
        ):
            return (x, y)
    x = min(max(left, screen_x + margin), screen_x + screen_w - width - margin)
    y = min(max(bottom + gap, screen_y + margin), screen_y + screen_h - height - margin)
    return (max(screen_x + margin, x), max(screen_y + margin, y))


class TranslationPopup:
    def __init__(
        self,
        app: "LanyiApp",
        text: str,
        region: tuple[int, int, int, int],
        original: str = "",
        error: bool = False,
        streaming: bool = False,
    ) -> None:
        self.app = app
        self.original = original
        self.translated = text
        self.streaming = streaming
        self.expanded = False
        self.drag_origin = None
        self.window = tk.Toplevel(app.root)
        self.window.overrideredirect(True)
        self.window.attributes("-topmost", True)
        self.window.attributes("-alpha", 1.0)
        self.window.configure(bg=SKY, padx=1, pady=1)
        self.frame = tk.Frame(self.window, bg=INK, padx=14, pady=11)
        self.frame.pack(fill="both", expand=True)

        header = tk.Frame(self.frame, bg=INK)
        header.pack(fill="x")
        self.title_label = tk.Label(
            header,
            text="蓝译 · 翻译中" if streaming else "蓝译",
            bg=INK,
            fg=SKY,
            font=("Microsoft YaHei UI", 10, "bold"),
        )
        self.title_label.pack(side="left")
        close_button = tk.Button(
            header,
            text="×",
            command=self.close,
            bg=INK,
            fg=MUTED,
            activebackground=INK,
            activeforeground="white",
            relief="flat",
            borderwidth=0,
            font=("Arial", 15),
            cursor="hand2",
        )
        close_button.pack(side="right")
        self.content_area = tk.Frame(self.frame, bg=INK)
        self.content_area.pack(fill="both", expand=True, pady=(8, 0))
        self.content_canvas = tk.Canvas(
            self.content_area,
            bg=INK,
            highlightthickness=0,
            borderwidth=0,
        )
        self.scrollbar = tk.Scrollbar(
            self.content_area,
            orient="vertical",
            command=self.content_canvas.yview,
            width=8,
            relief="flat",
            borderwidth=0,
            troughcolor=INK,
            bg="#334155",
            activebackground=SKY,
        )
        self.content_canvas.configure(yscrollcommand=self.scrollbar.set)
        self.content_canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")
        self.message = tk.Label(
            self.content_canvas,
            text=text,
            bg=INK,
            fg="#FF9D9D" if error else "#F5F7FA",
            justify="left",
            anchor="nw",
            wraplength=340,
            font=("Microsoft YaHei UI", 11),
        )
        self.content_window = self.content_canvas.create_window(
            (0, 0), window=self.message, anchor="nw"
        )
        self.content_canvas.bind("<Configure>", self.on_content_resize)
        self.message.bind("<Configure>", self.update_scrollregion)
        for widget in (self.content_canvas, self.message):
            widget.bind("<MouseWheel>", self.on_mousewheel)
        self.controls = tk.Frame(self.frame, bg=INK)
        self.controls.pack(side="bottom", fill="x", pady=(10, 0))
        self.original_button = tk.Button(
            self.controls,
            text="原文",
            command=self.toggle_original,
            bg=INK,
            fg=MUTED,
            activebackground=INK,
            activeforeground=SKY,
            relief="flat",
            borderwidth=0,
            font=("Microsoft YaHei UI", 9),
            cursor="hand2",
        )
        if original:
            self.original_button.pack(side="left")
        self.copy_button = tk.Button(
            self.controls,
            text="复制",
            command=self.copy_translation,
            bg=INK,
            fg=MUTED,
            activebackground=INK,
            activeforeground=SKY,
            relief="flat",
            borderwidth=0,
            font=("Microsoft YaHei UI", 9),
            cursor="hand2",
        )
        if original and not error:
            self.copy_button.pack(side="left", padx=(12, 0))
        if streaming:
            self.copy_button.configure(state="disabled")
        hint = tk.Label(
            self.controls,
            text="Esc 关闭",
            bg=INK,
            fg="#64748B",
            font=("Microsoft YaHei UI", 8),
        )
        hint.pack(side="right")

        # Reserve the footer before assigning the remaining space to scrolling content.
        self.content_area.pack_forget()
        self.controls.pack_forget()
        self.controls.pack(side="bottom", fill="x", pady=(10, 0))
        self.content_area.pack(side="top", fill="both", expand=True, pady=(8, 0))

        bind_escape_recursive(self.window, lambda _event: self.close())
        self.window.bind("<FocusOut>", self.on_focus_out)
        for widget in (header, self.title_label):
            widget.bind("<Button-1>", self.start_drag)
            widget.bind("<B1-Motion>", self.drag)
        self.window.update_idletasks()
        x, y = clamp_popup_position(region, POPUP_WIDTH, POPUP_HEIGHT)
        self.window.geometry(f"{POPUP_WIDTH}x{POPUP_HEIGHT}+{x}+{y}")
        self.window.focus_force()

    def on_focus_out(self, _event) -> None:
        self.window.after(150, self.close_if_unfocused)

    def close_if_unfocused(self) -> None:
        try:
            focused = self.window.focus_get()
            if focused is None:
                self.close()
            elif focused != self.window and not str(focused).startswith(str(self.window) + "."):
                self.close()
        except (tk.TclError, RuntimeError):
            pass

    def on_content_resize(self, event) -> None:
        width = max(100, event.width)
        self.content_canvas.itemconfigure(self.content_window, width=width)
        self.message.configure(wraplength=max(96, width - 4))
        self.update_scrollregion()

    def update_scrollregion(self, _event=None) -> None:
        content_height = max(
            self.message.winfo_reqheight(), self.content_canvas.winfo_height()
        )
        self.content_canvas.configure(scrollregion=(0, 0, 0, content_height))

    def on_mousewheel(self, event) -> str:
        self.content_canvas.yview_scroll(-3 if event.delta > 0 else 3, "units")
        return "break"

    def start_drag(self, event) -> None:
        self.drag_origin = (event.x_root, event.y_root)

    def drag(self, event) -> None:
        if not self.drag_origin:
            return
        old_x, old_y = self.drag_origin
        dx, dy = event.x_root - old_x, event.y_root - old_y
        self.window.geometry(f"+{self.window.winfo_x() + dx}+{self.window.winfo_y() + dy}")
        self.drag_origin = (event.x_root, event.y_root)

    def refresh_message(self) -> None:
        text = self.translated
        if self.expanded:
            text = f"{text}\n\n原文\n{self.original}"
        self.message.configure(text=text)
        self.window.update_idletasks()
        self.update_scrollregion()

    def append_translation(self, delta: str) -> None:
        if not self.streaming:
            return
        if self.translated == "正在翻译…":
            self.translated = ""
        self.translated += delta
        self.refresh_message()

    def finish_translation(self, translated: str) -> None:
        self.translated = translated
        self.streaming = False
        self.title_label.configure(text="蓝译")
        self.copy_button.configure(state="normal")
        self.refresh_message()

    def toggle_original(self) -> None:
        self.expanded = not self.expanded
        self.original_button.configure(text="收起" if self.expanded else "原文")
        self.content_canvas.yview_moveto(0)
        self.refresh_message()

    def copy_translation(self) -> None:
        self.window.clipboard_clear()
        self.window.clipboard_append(self.translated)
        self.copy_button.configure(text="已复制")
        self.window.after(1200, lambda: self.copy_button.configure(text="复制"))

    def close(self) -> None:
        try:
            if self.app.popup is self:
                self.app.popup = None
            self.window.destroy()
        except tk.TclError:
            pass


class SelectionOverlay:
    def __init__(self, app: "LanyiApp") -> None:
        self.app = app
        self.start = None
        self.rectangle = None
        self.screen_x, self.screen_y, self.width, self.height = virtual_screen()
        self.screenshot = ImageGrab.grab(
            bbox=(
                self.screen_x,
                self.screen_y,
                self.screen_x + self.width,
                self.screen_y + self.height,
            ),
            all_screens=True,
        )
        dimmed = ImageEnhance.Brightness(self.screenshot).enhance(0.55)
        self.photo = ImageTk.PhotoImage(dimmed)
        self.window = tk.Toplevel(app.root)
        self.window.overrideredirect(True)
        self.window.attributes("-topmost", True)
        self.window.configure(cursor="crosshair")
        self.window.geometry(
            f"{self.width}x{self.height}{self.screen_x:+d}{self.screen_y:+d}"
        )
        self.canvas = tk.Canvas(
            self.window,
            width=self.width,
            height=self.height,
            highlightthickness=0,
            bg="black",
            cursor="crosshair",
        )
        self.canvas.pack(fill="both", expand=True)
        self.canvas.create_image(0, 0, image=self.photo, anchor="nw")
        self.canvas.create_text(
            self.width // 2,
            42,
            text="拖动框选英文内容 · Esc 取消",
            fill="white",
            font=("Microsoft YaHei UI", 13),
        )
        self.canvas.bind("<Button-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        bind_escape_recursive(self.window, lambda _event: self.cancel())
        self.window.focus_force()
        self.window.after_idle(self.canvas.focus_force)

    def on_press(self, event) -> None:
        self.start = (event.x, event.y)
        if self.rectangle:
            self.canvas.delete(self.rectangle)
        self.rectangle = self.canvas.create_rectangle(
            event.x, event.y, event.x, event.y, outline=SKY, width=2
        )

    def on_drag(self, event) -> None:
        if self.start and self.rectangle:
            self.canvas.coords(
                self.rectangle, self.start[0], self.start[1], event.x, event.y
            )

    def on_release(self, event) -> None:
        if not self.start:
            self.cancel()
            return
        x1, x2 = sorted((self.start[0], event.x))
        y1, y2 = sorted((self.start[1], event.y))
        if x2 - x1 < 6 or y2 - y1 < 6:
            self.cancel()
            return
        image = self.screenshot.crop((x1, y1, x2, y2)).copy()
        region = (
            self.screen_x + x1,
            self.screen_y + y1,
            self.screen_x + x2,
            self.screen_y + y2,
        )
        self.window.destroy()
        self.app.overlay = None
        self.app.on_selection(image, region)

    def cancel(self) -> None:
        try:
            self.window.destroy()
        except tk.TclError:
            pass
        self.app.overlay = None


class SettingsWindow:
    def __init__(self, app: "LanyiApp") -> None:
        self.app = app
        self.window = tk.Toplevel(app.root)
        self.window.title("蓝译 · 翻译接口设置")
        self.window.attributes("-topmost", True)
        self.window.resizable(False, False)
        self.window.configure(bg=INK, padx=18, pady=16)
        self.window.bind("<Escape>", lambda _event: self.close())
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        tk.Label(
            self.window,
            text="Kimi 翻译接口",
            bg=INK,
            fg=SKY,
            font=("Microsoft YaHei UI", 13, "bold"),
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 14))
        self.entries = {}
        fields = [
            ("apiKey", "API Key", True),
            ("model", "模型", False),
            ("endpoint", "接口地址", False),
        ]
        for row, (key, label, secret) in enumerate(fields, start=1):
            tk.Label(
                self.window,
                text=label,
                bg=INK,
                fg="#CBD5E1",
                font=("Microsoft YaHei UI", 9),
            ).grid(row=row, column=0, sticky="w", padx=(0, 10), pady=6)
            entry = tk.Entry(
                self.window,
                width=46,
                show="●" if secret else "",
                bg="#1C2632",
                fg="white",
                insertbackground="white",
                relief="flat",
                font=("Microsoft YaHei UI", 9),
            )
            entry.insert(0, str(app.config.get(key) or ""))
            entry.grid(row=row, column=1, sticky="ew", pady=6, ipady=5)
            self.entries[key] = entry
        tk.Label(
            self.window,
            text="Key 仅保存在本机 helper-config.json 中。",
            bg=INK,
            fg=MUTED,
            font=("Microsoft YaHei UI", 8),
        ).grid(row=4, column=0, columnspan=2, sticky="w", pady=(6, 12))
        save_button = tk.Button(
            self.window,
            text="保存并继续",
            command=self.save,
            bg=SKY,
            fg=INK,
            activebackground="#A5D9FF",
            relief="flat",
            font=("Microsoft YaHei UI", 9, "bold"),
            cursor="hand2",
        )
        save_button.grid(row=5, column=0, sticky="w", ipady=4, ipadx=8)
        quit_button = tk.Button(
            self.window,
            text="退出助手",
            command=app.quit,
            bg=INK,
            fg=MUTED,
            activebackground=INK,
            activeforeground="white",
            relief="flat",
            font=("Microsoft YaHei UI", 9),
            cursor="hand2",
        )
        quit_button.grid(row=5, column=1, sticky="e", ipady=4)
        self.window.update_idletasks()
        x = (self.window.winfo_screenwidth() - self.window.winfo_reqwidth()) // 2
        y = (self.window.winfo_screenheight() - self.window.winfo_reqheight()) // 2
        self.window.geometry(f"+{x}+{y}")
        self.entries["apiKey"].focus_set()
        bind_escape_recursive(self.window, lambda _event: self.close())

    def save(self) -> None:
        for key, entry in self.entries.items():
            self.app.config[key] = entry.get().strip()
        save_config(self.app.config)
        self.close()
        self.app.resume_pending_translation()

    def close(self) -> None:
        try:
            if self.app.settings is self:
                self.app.settings = None
            self.window.destroy()
        except tk.TclError:
            pass


class LanyiApp:
    def __init__(self, enable_pet: bool = True) -> None:
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title("蓝译翻译助手")
        self.config = load_config()
        self.popup = None
        self.overlay = None
        self.settings = None
        self.pending_translation = None
        self.translation_sequence = 0
        self.last_command_id = None
        self.native_pet = DesktopPet(self) if enable_pet else None
        self.command_file = Path(self.config.get("petCommandFile") or "")
        if self.command_file.is_file():
            try:
                command = json.loads(self.command_file.read_text(encoding="utf-8"))
                self.last_command_id = command.get("id")
            except Exception:
                pass
        self.root.after(350, self.poll_command)
        self.root.protocol("WM_DELETE_WINDOW", self.quit)

    def save_runtime_config(self) -> None:
        save_config(self.config)

    def poll_command(self) -> None:
        try:
            if self.command_file.is_file():
                try:
                    command = json.loads(self.command_file.read_text(encoding="utf-8"))
                except (json.JSONDecodeError, UnicodeDecodeError):
                    command = None
                if command and command.get("id") != self.last_command_id:
                    self.last_command_id = command.get("id")
                    action = command.get("action")
                    if action == "ocr":
                        self.start_ocr()
                    elif action == "clipboard":
                        self.start_clipboard()
                    elif action == "settings":
                        self.show_settings()
        except Exception:
            pass
        self.root.after(350, self.poll_command)

    def show_popup(
        self,
        text: str,
        region: tuple[int, int, int, int],
        original: str = "",
        error: bool = False,
        streaming: bool = False,
    ) -> None:
        if self.popup:
            self.popup.close()
        self.popup = TranslationPopup(self, text, region, original, error, streaming)

    def start_ocr(self) -> None:
        if self.overlay:
            self.overlay.cancel()
        self.overlay = SelectionOverlay(self)

    def on_selection(self, image: Image.Image, region) -> None:
        self.show_popup("正在识别英文…", region)

        def worker() -> None:
            try:
                text = run_ocr(image)
                if not text:
                    raise RuntimeError("没有识别到文字，请重新框选更清晰的英文区域。")
                self.root.after(0, lambda: self.start_translation(text, region))
            except Exception as error:
                self.root.after(
                    0,
                    lambda message=str(error): self.show_popup(
                        message, region, error=True
                    ),
                )

        threading.Thread(target=worker, daemon=True).start()

    def start_clipboard(self) -> None:
        region = self.cursor_region()
        try:
            text = self.root.clipboard_get().strip()
        except tk.TclError:
            text = ""
        if not text:
            self.show_popup("剪贴板中没有可翻译的文字。", region, error=True)
            return
        self.start_translation(text, region)

    def cursor_region(self) -> tuple[int, int, int, int]:
        x, y = self.root.winfo_pointerx(), self.root.winfo_pointery()
        return (x, y, x + 1, y + 1)

    def start_translation(self, text: str, region) -> None:
        if not str(self.config.get("apiKey") or "").strip():
            self.pending_translation = (text, region)
            self.show_popup("请先配置 Kimi API Key。", region, error=True)
            self.show_settings()
            return
        self.translation_sequence += 1
        translation_id = self.translation_sequence
        self.show_popup("正在翻译…", region, original=text, streaming=True)

        def worker() -> None:
            try:
                translated = translate_text(
                    text,
                    self.config,
                    on_delta=lambda delta: self.root.after(
                        0,
                        lambda value=delta: self.append_stream_delta(
                            translation_id, value
                        ),
                    ),
                )
                self.root.after(
                    0,
                    lambda: self.finish_stream_translation(translation_id, translated),
                )
            except Exception as error:
                self.root.after(
                    0,
                    lambda message=str(error): self.fail_stream_translation(
                        translation_id, message, region, text
                    ),
                )

        threading.Thread(target=worker, daemon=True).start()

    def append_stream_delta(self, translation_id: int, delta: str) -> None:
        if translation_id != self.translation_sequence:
            return
        if self.popup and self.popup.streaming:
            self.popup.append_translation(delta)

    def finish_stream_translation(self, translation_id: int, translated: str) -> None:
        if translation_id != self.translation_sequence:
            return
        if self.popup and self.popup.streaming:
            self.popup.finish_translation(translated)

    def fail_stream_translation(
        self, translation_id: int, message: str, region, original: str
    ) -> None:
        if translation_id != self.translation_sequence:
            return
        self.show_popup(message, region, original=original, error=True)

    def resume_pending_translation(self) -> None:
        if not self.pending_translation:
            return
        text, region = self.pending_translation
        self.pending_translation = None
        self.start_translation(text, region)

    def show_settings(self) -> None:
        if self.settings:
            self.settings.window.lift()
            self.settings.window.focus_force()
            return
        self.settings = SettingsWindow(self)

    def quit(self) -> None:
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def run(self) -> None:
        self.root.mainloop()


def main() -> None:
    parser = argparse.ArgumentParser(description="蓝译 Windows 翻译助手")
    parser.add_argument("--ocr-test", help="识别指定图片并输出文字")
    parser.add_argument("--demo-popup", action="store_true", help="显示翻译小窗演示")
    parser.add_argument("--settings", action="store_true", help="启动后打开设置")
    args = parser.parse_args()
    enable_dpi_awareness()
    if args.ocr_test:
        with Image.open(args.ocr_test) as image:
            print(run_ocr(image))
        return
    app = LanyiApp()
    if args.demo_popup:
        def show_demo() -> None:
            app.show_popup(
                "阅读时，译文会出现在选区旁边，不会遮挡原文。",
                app.cursor_region(),
                original=(
                    "The translation appears beside your selection, "
                    "so it never covers the text you are reading."
                ),
            )
            app.root.after(9000, app.quit)
        app.root.after(250, show_demo)
    if args.settings:
        app.root.after(250, app.show_settings)
    app.run()


if __name__ == "__main__":
    main()