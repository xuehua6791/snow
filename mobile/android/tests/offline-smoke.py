"""Exercise the installed APK on an Android test device already in airplane mode."""

import os
import re
import subprocess
import time
from pathlib import Path
from xml.etree import ElementTree

ADB = os.environ.get("ADB", "adb")
APP = "org.valuecompass.research"
XML = "/sdcard/valuecompass-offline-smoke.xml"


def adb(*args: str) -> str:
    return subprocess.check_output([ADB, *args], text=True, timeout=40)


def current_nodes():
    adb("shell", "uiautomator", "dump", XML)
    tree = ElementTree.fromstring(adb("shell", "cat", XML))
    return [node.attrib for node in tree.iter("node") if node.get("package") == APP]


def find(*fragments: str, kind: str | None = None, swipes: int = 0):
    for attempt in range(max(swipes + 1, 4)):
        for node in current_nodes():
            label = node.get("text", "")
            if all(fragment in label for fragment in fragments) and (not kind or node.get("class") == kind):
                return node
        if attempt < swipes:
            adb("shell", "input", "swipe", "190", "630", "190", "285", "380")
        time.sleep(1)
    raise AssertionError(f"Missing app UI: {fragments or kind}")


def tap(node):
    left, top, right, bottom = map(int, re.findall(r"\d+", node["bounds"]))
    adb("shell", "input", "tap", str((left + right) // 2), str((top + bottom) // 2))


def main():
    assert adb("shell", "settings", "get", "global", "airplane_mode_on").strip() == "1"
    adb("shell", "am", "force-stop", APP)
    print(adb("shell", "am", "start", "-W", "-n", f"{APP}/.MainActivity").strip(), flush=True)
    find("市场 PE 观察")
    find("离线档案", "2026-12-11")
    find("可比候选 2316 只", "收录前 100 名")
    tap(find("1 ·", kind="android.widget.Button"))
    find("归母净利 TTM")
    tap(find("公司数据", kind="android.widget.Button"))
    tap(find(kind="android.widget.EditText"))
    adb("shell", "input", "text", "000786")
    tap(find("北新建材", "000786", kind="android.widget.Button"))
    find("北新建材")
    find("数据覆盖", swipes=2)
    tap(find("2025-12-31", "财报与指标", kind="android.widget.Button", swipes=6))
    find("主要财务指标")
    find("利润表", swipes=11)
    # Header navigation remains available while the content scrolls.
    tap(find("已存评测", kind="android.widget.Button"))
    tap(find("北新建材", "000786", kind="android.widget.Button"))
    find("北新建材", "评测详情")
    find("研究简评", swipes=2)
    print("PASS Android offline launch, market evidence, search, financial report and saved rating")
    screenshot = os.environ.get("VC_ANDROID_SCREENSHOT")
    if screenshot:
        image = subprocess.check_output([ADB, "exec-out", "screencap", "-p"], timeout=35)
        Path(screenshot).write_bytes(image)


if __name__ == "__main__":
    main()
