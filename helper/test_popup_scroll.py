from __future__ import annotations

import json
import time
import uuid
from types import SimpleNamespace

from PIL import ImageGrab

import translator_helper as helper

helper.enable_dpi_awareness()
app = helper.LanyiApp(enable_pet=False)
app.command_file = helper.BASE_DIR.parent / "generated" / f"scroll-test-{uuid.uuid4().hex}.json"
results = []
failure = None


def check(name, condition):
    if not condition:
        raise AssertionError(name)
    results.append(name)


def run_test():
    global failure
    try:
        long_text = "这是一段用于验证固定窗口和滚轮浏览的长译文。" * 80
        long_original = "This is a long English paragraph used to verify scrolling. " * 60
        region = (100, 100, 600, 300)
        app.show_popup(long_text, region, original=long_original)
        popup = app.popup
        app.root.update()
        check("窗口宽度固定", popup.window.winfo_width() == helper.POPUP_WIDTH)
        check("窗口高度固定", popup.window.winfo_height() == helper.POPUP_HEIGHT)
        check("长文超出可视区", popup.message.winfo_reqheight() > popup.content_canvas.winfo_height())
        check("滚动区域已启用", float(popup.content_canvas.cget("scrollregion").split()[-1]) > popup.content_canvas.winfo_height())
        popup.on_mousewheel(SimpleNamespace(delta=-120))
        app.root.update()
        check("滚轮向下浏览", popup.content_canvas.yview()[0] > 0)
        popup.toggle_original()
        app.root.update()
        check("展开原文窗口不增高", popup.window.winfo_height() == helper.POPUP_HEIGHT)
        check("展开后回到顶部", popup.content_canvas.yview()[0] == 0)
        popup.on_mousewheel(SimpleNamespace(delta=-120))
        app.root.update()
        check("原文展开后仍可滚动", popup.content_canvas.yview()[0] > 0)
        screen_x, screen_y, screen_w, screen_h = helper.virtual_screen()
        check(
            "窗口位于屏幕范围内",
            popup.window.winfo_x() >= screen_x
            and popup.window.winfo_y() >= screen_y
            and popup.window.winfo_x() + popup.window.winfo_width() <= screen_x + screen_w
            and popup.window.winfo_y() + popup.window.winfo_height() <= screen_y + screen_h,
        )
        output = helper.BASE_DIR.parent / "generated" / "popup-scroll-test.png"
        popup.window.lift()
        popup.window.focus_force()
        app.root.update()
        time.sleep(0.3)
        app.root.update()
        check("窗口实际可见", bool(popup.window.winfo_ismapped()))
        check(
            "底部按钮保持可见",
            popup.controls.winfo_rooty() + popup.controls.winfo_height()
            <= popup.window.winfo_rooty() + popup.window.winfo_height(),
        )
        ImageGrab.grab(
            bbox=(
                popup.window.winfo_rootx(),
                popup.window.winfo_rooty(),
                popup.window.winfo_rootx() + popup.window.winfo_width(),
                popup.window.winfo_rooty() + popup.window.winfo_height(),
            ),
            all_screens=True,
        ).save(output)
    except Exception as error:
        failure = str(error)
    finally:
        app.quit()


app.root.after(500, run_test)
app.run()
print(json.dumps({"passed": results, "failure": failure}, ensure_ascii=False, indent=2))
if failure:
    raise SystemExit(1)