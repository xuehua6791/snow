"""Optional local scheduler supervised by the normal app lifetime."""

import asyncio
import logging
import os
import sys

from app.core.config import ROOT, Settings

logger = logging.getLogger(__name__)


class DailyWorker:
    def __init__(self, config: Settings):
        self.config = config
        self.process: asyncio.subprocess.Process | None = None
        self.state = "disabled"

    async def supervise(self) -> None:
        environment = os.environ.copy()
        environment.update(
            {
                "VC_DATABASE_URL": self.config.db_url,
                "VC_DATA_DIR": str(self.config.data_dir),
                "VC_HTTP_TIMEOUT": str(self.config.http_timeout),
                "VC_REQUEST_INTERVAL": str(self.config.request_interval),
                "VC_CACHE_HOURS": str(self.config.cache_hours),
                "VC_QUOTE_PROVIDER": self.config.quote_provider,
            }
        )
        delay = 15
        while True:
            try:
                self.state = "starting"
                self.process = await asyncio.create_subprocess_exec(
                    sys.executable,
                    "-m",
                    "app.pipelines.daily",
                    "--watch",
                    "--budget",
                    str(self.config.daily_worker_budget),
                    cwd=ROOT / "backend",
                    env=environment,
                )
                self.state = "running"
                await self.process.wait()
                logger.warning("daily_worker_exit code=%s", self.process.returncode)
            except asyncio.CancelledError:
                await self.stop()
                raise
            except OSError as exc:
                logger.warning("daily_worker_start_failed type=%s", type(exc).__name__)
            self.state = "retrying"
            await asyncio.sleep(delay)
            delay = min(delay * 2, 300)

    async def stop(self) -> None:
        process = self.process
        if process is not None and process.returncode is None:
            try:
                process.terminate()
            except ProcessLookupError:
                pass
            try:
                await asyncio.wait_for(process.wait(), 5)
            except TimeoutError:
                process.kill()
                await process.wait()
        self.state = "stopped"
