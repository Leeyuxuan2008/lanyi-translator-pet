from __future__ import annotations

import json
import tkinter as tk
import uuid
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

import translator_helper as helper


results: list[str] = []
failures: list[str] = []
finished = False
app = helper.LanyiApp(enable_pet=False)
original_config = dict(app.config)
original_run_ocr = helper.run_ocr
original_translate_text = helper.translate_text
command_file = helper.BASE_DIR.parent / "generated" / f"test-command-{uuid.uuid4().hex}.json"
app.command_file = command_file
app.last_command_id = None
region = (120, 120, 420, 260)


def check(name: str, condition: bool) -> None:
    if not condition:
        raise AssertionError(name)
    results.append(name)


def later(delay: int, callback) -> None:
    def invoke() -> None:
        if finished:
            return
        try:
            callback()
        except Exception as error:
            failures.append(f"{callback.__name__}: {error}")
            finish()

    app.root.after(delay, invoke)


def finish() -> None:
    global finished
    if finished:
        return
    finished = True
    helper.run_ocr = original_run_ocr
    helper.translate_text = original_translate_text
    helper.save_config(original_config)
    app.quit()


def send_settings_command() -> None:
    command_file.write_text(
        json.dumps({"id": uuid.uuid4().hex, "action": "settings"}),
        encoding="utf-8",
    )


def verify_settings_command() -> None:
    check("轮询接收设置命令", app.settings is not None)
    check("设置窗口原生关闭已绑定", bool(app.settings.window.protocol("WM_DELETE_WINDOW")))
    app.settings.close()
    check("设置窗口关闭后清除引用", app.settings is None)

    original_clipboard_get = app.root.clipboard_get
    app.root.clipboard_get = lambda *args: (_ for _ in ()).throw(tk.TclError("empty"))
    app.start_clipboard()
    app.root.clipboard_get = original_clipboard_get
    check("空剪贴板显示提示", app.popup is not None and "剪贴板" in app.popup.translated)
    app.popup.close()

    app.start_ocr()
    check("框选层已打开", app.overlay is not None)
    app.root.update()
    app.overlay.canvas.event_generate("<Escape>")
    app.root.update()
    check("Esc 取消框选", app.overlay is None)

    app.show_popup("测试译文", region, original="Test original")
    popup = app.popup
    check("翻译小窗始终不透明", float(popup.window.attributes("-alpha")) == 1.0)
    popup.toggle_original()
    check("原文可以展开", popup.expanded and "Test original" in popup.message.cget("text"))
    popup.toggle_original()
    check("原文可以收起", not popup.expanded and popup.message.cget("text") == "测试译文")

    clipboard_writes: list[str] = []
    popup.window.clipboard_clear = lambda: None
    popup.window.clipboard_append = lambda value: clipboard_writes.append(value)
    popup.copy_translation()
    check("复制按钮写入译文", clipboard_writes == ["测试译文"])

    old_x, old_y = popup.window.winfo_x(), popup.window.winfo_y()
    popup.start_drag(SimpleNamespace(x_root=500, y_root=500))
    popup.drag(SimpleNamespace(x_root=530, y_root=520))
    app.root.update()
    check(
        "标题栏可以拖动小窗",
        popup.window.winfo_x() == old_x + 30 and popup.window.winfo_y() == old_y + 20,
    )
    app.root.update()
    popup.window.event_generate("<Escape>")
    app.root.update()
    check("Esc 关闭翻译小窗", app.popup is None)

    app.show_popup("焦点测试", region)
    popup = app.popup
    other = tk.Toplevel(app.root)
    other.focus_force()
    app.root.update()
    popup.close_if_unfocused()
    check("点击其他位置后关闭小窗", app.popup is None)
    other.destroy()

    def broken_ocr(_image):
        raise RuntimeError("模拟 OCR 失败")

    helper.run_ocr = broken_ocr
    app.on_selection(Image.new("RGB", (20, 20), "white"), region)
    later(350, verify_ocr_error)


def verify_ocr_error() -> None:
    check(
        "OCR 后台异常完整显示",
        app.popup is not None and app.popup.translated == "模拟 OCR 失败",
    )
    helper.run_ocr = original_run_ocr

    app.config["apiKey"] = ""
    helper.translate_text = lambda text, config, **kwargs: "离线模拟译文"
    app.start_translation("Hello", region)
    check("缺少 Key 时保留待翻译任务", app.pending_translation == ("Hello", region))
    check("缺少 Key 时自动打开设置", app.settings is not None)
    entry = app.settings.entries["apiKey"]
    entry.delete(0, "end")
    entry.insert(0, "offline-test-key")
    app.settings.save()
    check("设置保存后关闭窗口", app.settings is None)
    later(350, verify_saved_and_resumed)


def verify_saved_and_resumed() -> None:
    check("设置保存后自动继续翻译", app.pending_translation is None)
    check("模拟翻译结果显示正常", app.popup is not None and app.popup.translated == "离线模拟译文")
    check("保存设置保留接口配置", app.config.get("apiKey") == "offline-test-key")

    def broken_translation(_text, _config, **_kwargs):
        raise RuntimeError("模拟翻译失败")

    helper.translate_text = broken_translation
    app.start_translation("Keep this original", region)
    later(350, verify_translation_error)


def verify_translation_error() -> None:
    check(
        "翻译后台异常完整显示",
        app.popup is not None and app.popup.translated == "模拟翻译失败",
    )
    check("翻译错误仍保留原文", app.popup is not None and app.popup.original == "Keep this original")

    def streaming_translation(_text, _config, on_delta=None):
        if on_delta:
            on_delta("第一段")
            on_delta("，第二段")
        return "第一段，第二段"

    helper.translate_text = streaming_translation
    app.start_translation("Stream this text", region)
    app.streaming_popup = app.popup
    later(350, verify_streaming_translation)


def verify_streaming_translation() -> None:
    popup = app.popup
    check("流式翻译复用同一小窗", popup is app.streaming_popup)
    check("流式增量合并为完整译文", popup is not None and popup.translated == "第一段，第二段")
    check("流式翻译结束后恢复标题", popup is not None and popup.title_label.cget("text") == "蓝译")
    check("流式翻译结束后允许复制", popup is not None and popup.copy_button.cget("state") == "normal")
    popup.toggle_original()
    check("流式完成后仍可展开原文", "Stream this text" in popup.message.cget("text"))
    finish()


app.root.after(100, send_settings_command)
later(800, verify_settings_command)
app.run()

print(json.dumps({"passed": results, "failures": failures}, ensure_ascii=False, indent=2))
if failures:
    raise SystemExit(1)