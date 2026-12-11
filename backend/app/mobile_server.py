"""Serve only the authenticated Android routes on a dedicated loopback port."""

from app.core.config import settings
from app.main import create_app

app = create_app(settings().model_copy(update={"run_daily_worker": False}), mobile_only=True)

if __name__ == "__main__":
    import uvicorn

    if not settings().mobile_token.get_secret_value():
        raise SystemExit("请先配置 VC_MOBILE_TOKEN")
    uvicorn.run(app, host="127.0.0.1", port=3001)
