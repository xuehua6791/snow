"""Check Android 806 against the December 11 offline snapshot, including the reported example."""

import runpy
from pathlib import Path

helpers = runpy.run_path(str(Path(__file__).with_name("offline-smoke.py")))
adb, find, tap, capture = (helpers[key] for key in ("adb", "find", "tap", "capture"))


def main():
    assert adb("shell", "settings", "get", "global", "airplane_mode_on").strip() == "1"
    tap(find("价值榜", kind="android.widget.Button"))
    if find("筛选 ·")["text"] != "筛选 · 全市场":
        tap(find("筛选 ·"))
        tap(find("重置", kind="android.widget.Button"))
    tap(find("6  长高电气", "980.68 分", swipes=3))
    find("入榜原因")
    capture("reason.png")
    find("72.21 亿元", swipes=3)
    find("行情", "腾讯证券", "16:14:15", swipes=2)
    capture("facts.png")
    tap(find("展开计算依据", swipes=2))
    find("761896003.61", swipes=3)
    capture("evidence.png")
    tap(find("收起计算依据"))
    print("PASS Android 806 ranking explanation, source, amounts and disclosure")


if __name__ == "__main__":
    main()
