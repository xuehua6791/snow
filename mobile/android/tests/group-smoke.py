"""Exercise offline Android group import without uploading a personal watchlist."""

import runpy
from pathlib import Path
from time import time

helpers = runpy.run_path(str(Path(__file__).with_name("offline-smoke.py")))
adb, find, tap = (helpers[name] for name in ("adb", "find", "tap"))


def main():
    assert adb("shell", "settings", "get", "global", "airplane_mode_on").strip() == "1"
    tap(find("分组", kind="android.widget.Button"))
    tap(find("导入分组", kind="android.widget.Button"))
    tap(find("粘贴同花顺分组链接或股票代码"))
    adb("shell", "input", "text", "000786%s920002%s000786")
    tap(find("读取并预览", kind="android.widget.Button", swipes=2))
    find("识别 2 只")
    tap(find("分组名称"))
    adb("shell", "input", "text", f"QA-803-{int(time())}")
    tap(find("保存到本机", kind="android.widget.Button", swipes=2))
    tap(find("使用快照批量初评", kind="android.widget.Button", swipes=2))
    find("共 2 只", "2 只有研究分")
    card = find("北新建材", "89.28 分")
    find("万达轴承", "61.7 分")
    tap(card)
    find("北新建材", "快照初评")
    print("PASS Android 803 group paste, deduplication, local save, batch scores and detail")


if __name__ == "__main__":
    main()
