"""Run on a clean test profile with 809's 2026-12-11 bundled archive. Saves a test group."""
import runpy
from pathlib import Path

helpers = runpy.run_path(str(Path(__file__).with_name("offline-smoke.py")))
find, tap, capture = (helpers[k] for k in ("find", "tap", "capture"))
tap(find("条件选股"))
button = find("按研究分筛选", swipes=1)
capture("filters.png")
tap(button)
find("符合 469", "展示 10")
capture("matches.png")
print("PASS default results", flush=True)
tap(find("保存展示名单到分组"))
tap(find("保存到本机"))
review = find("同花顺收盘复盘")
capture("group.png")
tap(review)
tap(find("录入同花顺收盘价"))
find("核对并保存")
capture("entry.png")
print("PASS saved group and close editor", flush=True)
