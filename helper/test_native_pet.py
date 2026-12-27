from __future__ import annotations

import json
import uuid
from pathlib import Path
from types import SimpleNamespace

import translator_helper as helper

app = helper.LanyiApp(enable_pet=True)
app.command_file = helper.BASE_DIR.parent / "generated" / f"native-test-{uuid.uuid4().hex}.json"
results = []
failure = None


def check(name, condition):
    if not condition:
        raise AssertionError(name)
    results.append(name)


def finish():
    app.quit()


def verify_click():
    global failure
    try:
        check("单击打开框选层", app.overlay is not None)
        app.overlay.cancel()
        pet = app.native_pet
        old_mode = pet.focus_mode
        pet.label.event_generate("<Button-3>", x=70, y=80)
        app.root.update()
        check("右键切换专注模式", pet.focus_mode != old_mode)
        check("专注模式透明度", abs(float(pet.window.attributes("-alpha")) - (0.32 if pet.focus_mode else 1.0)) < 0.01)
        pet.label.event_generate("<Button-2>", x=70, y=80)
        app.root.update()
        check("中键打开设置", app.settings is not None)
        app.settings.close()
        old_x, old_y = pet.window.winfo_x(), pet.window.winfo_y()
        pet.on_press(SimpleNamespace(x_root=600, y_root=600))
        pet.on_drag(SimpleNamespace(x_root=650, y_root=620))
        app.root.update()
        pet.on_release(SimpleNamespace(x_root=650, y_root=620))
        check("拖动移动桌宠", pet.window.winfo_x() == old_x + 50 and pet.window.winfo_y() == old_y + 20)
        check("拖动不触发框选", app.overlay is None)
    except Exception as error:
        failure = str(error)
    finally:
        finish()


def simulate_click():
    pet = app.native_pet
    app.root.update()
    x = pet.window.winfo_x() + 70
    y = pet.window.winfo_y() + 80
    pet.label.event_generate("<ButtonPress-1>", x=70, y=80, rootx=x, rooty=y)
    app.root.update()
    pet.label.event_generate("<ButtonRelease-1>", x=70, y=80, rootx=x, rooty=y)
    app.root.update()
    app.root.after(600, verify_click)


app.root.after(500, simulate_click)
app.run()
print(json.dumps({"passed": results, "failure": failure}, ensure_ascii=False, indent=2))
if failure:
    raise SystemExit(1)