"""Navigate the 807+ selection tabs on a device with the December 11 snapshot."""

import runpy
from pathlib import Path

helpers = runpy.run_path(str(Path(__file__).with_name("offline-smoke.py")))
find, tap, capture = (helpers[k] for k in ("find", "tap", "capture"))

tap(find("选股", kind="android.widget.Button"))
for label, company, image in [
    ("长期", "贵州茅台", "long"),
    ("价值", "迪哲医药", "value"),
    ("成长", "新易盛", "growth"),
    ("短期", "新宙邦", "short"),
]:
    if label != "长期":
        tap(find(label, kind="android.widget.Button"))
    card = find(company)
    capture(image + ".png")
    print("PASS", label, company, flush=True)
tap(card)
find("入选理由")
find("区间上涨")
capture("detail.png")
tap(find("返回列表"))
find("日内走强")
print("PASS detail and return")
