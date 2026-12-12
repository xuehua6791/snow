"""Verify the installed native shell at phone widths on an isolated API 29 emulator."""

import os
import re
import runpy
import struct
import subprocess
from pathlib import Path
from time import sleep

helpers = runpy.run_path(str(Path(__file__).with_name("offline-smoke.py")))
ADB, APP, adb, current_nodes = (
    helpers[name] for name in ("ADB", "APP", "adb", "current_nodes")
)
LABELS = {"价值榜", "选股", "公司数据", "分组", "已存评测"}


def bounds(node):
    return tuple(map(int, re.findall(r"\d+", node["bounds"])))


def screenshot(path):
    path.write_bytes(subprocess.check_output([ADB, "exec-out", "screencap", "-p"], timeout=35))


def check_theme(width, theme):
    # API 29 screencap returns a 16-byte header followed by RGBA pixels.
    frame = subprocess.check_output([ADB, "exec-out", "screencap"], timeout=35)
    assert struct.unpack_from("<III", frame) == (width, 844, 1)
    # Sample the empty right side of the app bar, away from status icons and text.
    offset = 16 + 4 * (60 * width + width - 30)
    rgb = frame[offset : offset + 3]
    expected = bytes.fromhex("17222f" if theme == "yes" else "ffffff")
    assert rgb == expected, f"Expected {expected.hex()} header, got {rgb.hex()}"


def display_override(setting):
    result = adb("shell", "wm", setting)
    match = re.search(rf"Override {setting}: ([0-9x]+)", result)
    return match.group(1) if match else "reset"


def board_nodes():
    for _ in range(4):
        nodes = current_nodes()
        if {"2,537", "5,582", "5,580"} <= {node.get("text") for node in nodes}:
            return nodes
        sleep(1)
    raise AssertionError("Market snapshot is missing from the native board")


def main():
    output = Path(os.environ.get("VC_ANDROID_LAYOUT_OUTPUT", "/tmp"))
    output.mkdir(exist_ok=True, parents=True)
    original_density = display_override("density")
    original_size = display_override("size")
    original_theme = adb("shell", "cmd", "uimode", "night").strip().split()[-1]
    try:
        adb("shell", "wm", "density", "160")
        for width in (360, 375, 390, 430):
            adb("shell", "wm", "size", f"{width}x844")
            for theme in ("no", "yes"):
                adb("shell", "cmd", "uimode", "night", theme)
                assert f"Night mode: {theme}" in adb("shell", "cmd", "uimode", "night")
                adb("shell", "am", "force-stop", APP)
                adb("shell", "am", "start", "-W", "-n", f"{APP}/.MainActivity")
                nodes = board_nodes()
                check_theme(width, theme)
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
        adb("shell", "cmd", "uimode", "night", original_theme)
        adb("shell", "wm", "size", original_size)
        adb("shell", "wm", "density", original_density)


if __name__ == "__main__":
    main()
