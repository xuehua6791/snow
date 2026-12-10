import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

from app.core.config import Settings
from app.core.normalize import utc_now
from app.providers.base import Call, FetchError, Response

VERSION = "1.20.76"


class AKShareProvider:
    def __init__(self, config: Settings):
        self.config = config
        self.cache = config.data_dir / "cache" / "akshare"
        self.cache.mkdir(parents=True, exist_ok=True)
        self.last_start = 0.0

    def _request(self, call: Call) -> dict:
        time.sleep(max(0, self.config.request_interval - (time.monotonic() - self.last_start)))
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "response.json"
            request = {"function": call.function, "arguments": call.arguments, "output": str(output)}
            self.last_start = time.monotonic()
            try:
                subprocess.run(
                    [sys.executable, "-P", str(Path(__file__).with_name("worker.py"))],
                    input=json.dumps(request, ensure_ascii=True).encode("ascii"),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=self.config.http_timeout,
                    check=True,
                )
                result = json.loads(output.read_text(encoding="utf-8"))
            except subprocess.TimeoutExpired as exc:
                raise FetchError(f"请求超过 {self.config.http_timeout:g} 秒") from exc
            except (OSError, subprocess.CalledProcessError, ValueError) as exc:
                raise FetchError(f"AKShare 请求进程失败 ({type(exc).__name__})") from exc
        if "error" in result:
            raise FetchError(result["error"])
        return result

    def fetch(self, call: Call, *, refresh: bool = False) -> Response:
        key = json.dumps([VERSION, call.function, call.arguments], sort_keys=True)
        path = self.cache / f"{hashlib.sha256(key.encode()).hexdigest()}.json"
        if not refresh and self.config.cache_hours and path.exists():
            try:
                result = json.loads(path.read_text(encoding="utf-8"))
                retrieved = datetime.fromisoformat(result["retrieved_at"])
                if utc_now() - retrieved < timedelta(hours=self.config.cache_hours):
                    return Response(result["version"], retrieved, result["rows"], cached=True)
            except (OSError, ValueError, KeyError, TypeError):
                pass
        for attempt in range(2):
            try:
                result = self._request(call)
                break
            except FetchError as exc:
                if attempt or "403" in str(exc) or "429" in str(exc):
                    raise
                time.sleep(self.config.request_interval)
        retrieved = utc_now()
        if result["rows"] and self.config.cache_hours:
            result["retrieved_at"] = retrieved.isoformat()
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.cache,
                suffix=".tmp",
                delete=False,
            ) as handle:
                temporary = Path(handle.name)
                json.dump(result, handle, ensure_ascii=False)
            try:
                os.replace(temporary, path)
            finally:
                temporary.unlink(missing_ok=True)
        return Response(result["version"], retrieved, result["rows"])
