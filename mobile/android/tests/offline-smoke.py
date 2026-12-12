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
            label = node.get("text") or node.get("content-desc", "")
            if all(fragment in label for fragment in fragments) and (not kind or kind == node.get("class")):
                return node
        if attempt < swipes:
            adb("shell", "input", "swipe", "190", "630", "190", "285", "380")
        time.sleep(1)
    raise AssertionError(f"Missing app UI: {fragments or kind}")


def tap(node):
    left, top, right, bottom = map(int, re.findall(r"\d+", node["bounds"]))
    adb("shell", "input", "tap", str((left + right) // 2), str((top + bottom) // 2))


def capture(name):
    folder = os.environ.get("VC_ANDROID_LAYOUT_OUTPUT")
    if folder:
        Path(folder, name).write_bytes(
            subprocess.check_output([ADB, "exec-out", "screencap", "-p"], timeout=35)
        )


def main():
    assert adb("shell", "settings", "get", "global", "airplane_mode_on").strip() == "1"
    adb("shell", "am", "force-stop", APP)
    print(adb("shell", "am", "start", "-W", "-n", f"{APP}/.MainActivity").strip(), flush=True)
    filter_control = find("筛选 ·")
    if filter_control["text"] != "筛选 · 全市场":
        tap(filter_control)
        tap(find("重置", kind="android.widget.Button"))
    find("2,537")
    find("2026-12-11", "收盘后")
    find("全部", "5582")
    find("已评分", "2537")
    find("未评分", "3045")
    capture("board.png")
    first = find("1  迪哲医药", "995.4 分")
    assert "PE" not in first["content-desc"]
    tap(first)
    find("入榜原因")
    find("盈利能力", "持续")
    capture("reason.png")
    find("归母净利 TTM", swipes=3)
    tap(find("展开计算依据", swipes=2))
    find("归母净利 TTM", "3454673606.56", swipes=3)
    tap(find("收起计算依据"))

    tap(find("价值榜", kind="android.widget.Button"))
    tap(find("未评分", "3045"))
    tap(find("纬达光电", "未评分"))
    find("未评分原因")
    find("近四季归母净利润不为正")
    capture("unscored.png")

    tap(find("价值榜", kind="android.widget.Button"))
    tap(find("筛选 ·"))
    tap(find("科创板"))
    tap(find("应用"))
    find("SH.688", "分")

    tap(find("筛选 ·"))
    tap(find("科创板"))
    tap(find("北交所"))
    tap(find("应用"))
    find("已评分", "203")
    find("BJ.920", "分")

    tap(find("筛选 ·"))
    tap(find("北交所"))
    tap(find("仅看 ST"))
    tap(find("应用"))
    find("ST 风险观察")
    find("ST", "未评分")

    tap(find("公司数据", kind="android.widget.Button"))
    find("5582 只")
    tap(find(kind="android.widget.EditText"))
    adb("shell", "input", "text", "600251")
    tap(find("新疆冠农", "600251"))
    tap(find("主动评测"))
    find("快照初评")
    find("961.54 / 1000")

    check_saved_rating()
    print("PASS offline scores, sector and ST filters, all-market lookup, quick research and saved rating")


def check_saved_rating():
    tap(find("已存评测", kind="android.widget.Button"))
    tap(find("北新建材", "000786"))
    find("北新建材", "评测详情")
    find("综合评分", swipes=1)
    find("714.7 / 1000")
    screenshot = os.environ.get("VC_ANDROID_SCREENSHOT")
    if screenshot:
        image = subprocess.check_output([ADB, "exec-out", "screencap", "-p"], timeout=35)
        Path(screenshot).write_bytes(image)
    find("风险提示", swipes=2)
    find("研究简评", swipes=2)


if __name__ == "__main__":
    main()
