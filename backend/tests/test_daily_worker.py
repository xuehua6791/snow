import asyncio
from contextlib import suppress

from app.core.config import Settings
from app.core.daily_worker import DailyWorker


def test_daily_worker_is_optional_and_shuts_down_child(monkeypatch):
    class Process:
        returncode = None

        def __init__(self):
            self.closed = asyncio.Event()

        async def wait(self):
            await self.closed.wait()
            return self.returncode

        def terminate(self):
            self.returncode = 0
            self.closed.set()

    async def run():
        process = Process()
        started = asyncio.Event()

        async def launch(*args, **kwargs):
            assert args[-1] == "7"
            assert kwargs["env"]["VC_HTTP_TIMEOUT"] == "35.0"
            started.set()
            return process

        monkeypatch.setattr(asyncio, "create_subprocess_exec", launch)
        worker = DailyWorker(Settings(daily_worker_budget=7))
        assert worker.state == "disabled"
        task = asyncio.create_task(worker.supervise())
        await started.wait()
        assert worker.state == "running"
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        assert worker.state == "stopped"
        assert process.returncode == 0

    asyncio.run(run())
