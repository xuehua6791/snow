"""Verify the installed native shell at phone widths on an isolated API 29 emulator."""

import os
import re
import runpy
import subprocess
from pathlib import Path

helpers = runpy.run_path(str(Path(__file__).with_name("offline-smoke.py")))
ADB, APP, adb, find, current_nodes = (
    helpers[name] for name in ("ADB", "APP", "adb", "find", "current_nodes")
)
LABELS = {"价值榜", "公司数据", "分组", "已存评测"}


def bounds(node):
    return tuple(map(int, re.findall(r"\d+", node["bounds"])))


def screenshot(path):
    path.write_bytes(subprocess.check_output([ADB, "exec-out", "screencap", "-p"], timeout=35))


def main():
    output = Path(os.environ.get("VC_ANDROID_LAYOUT_OUTPUT", "/tmp"))
    output.mkdir(exist_ok=True, parents=True)
    adb("shell", "wm", "density", "160")
    try:
        for width in (360, 375, 390, 430):
            for theme in ("no", "yes"):
                adb("shell", "wm", "size", f"{width}x844")
                adb("shell", "cmd", "uimode", "night", theme)
                adb("shell", "am", "force-stop", APP)
                adb("shell", "am", "start", "-W", "-n", f"{APP}/.MainActivity")
                find("2,537")
                nodes = current_nodes()
                nav = {
                    node["text"]: node
                    for node in nodes
                    if node.get("class") == "android.widget.Button" and node.get("text") in LABELS
                }
                assert set(nav) == LABELS
                assert nav["价值榜"]["selected"] == "true"
                ordered = sorted(bounds(node) for node in nav.values())
                for left, top, right, bottom in ordered:
                    assert 0 <= left < right <= width and top >= 750 and bottom <= 844
                    assert right - left >= 48 and bottom - top >= 48
                assert all(first[2] <= second[0] for first, second in zip(ordered, ordered[1:]))
                if width == 390:
                    suffix = "dark" if theme == "yes" else "light"
                    screenshot(output / f"native-board-390-{suffix}.png")
                print(f"PASS native {width} dp, night={theme}: counts and bottom navigation", flush=True)
    finally:
        adb("shell", "cmd", "uimode", "night", "auto")
        adb("shell", "wm", "size", "390x844")


if __name__ == "__main__":
    main()
