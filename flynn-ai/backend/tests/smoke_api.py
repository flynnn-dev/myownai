"""Quick API smoke test using FastAPI's TestClient (no desktop actions are executed)."""
import os
import sys
import tempfile
from pathlib import Path

os.environ["FLYNN_DB_PATH"] = str(Path(tempfile.mkdtemp()) / "smoke.db")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402
from security import SESSION_TOKEN  # noqa: E402

with TestClient(main.app, base_url="http://127.0.0.1:8000") as c:
    print("health", c.get("/api/health").json())
    print("no token", c.get("/api/system").status_code)
    tok = c.get("/api/session").json()["token"]
    assert tok == SESSION_TOKEN
    h = {"X-Flynn-Token": tok}
    print("evil origin", c.get("/api/settings", headers={**h, "Origin": "http://evil.com"}).status_code)
    print("evil host", c.get("/api/health", headers={"Host": "evil.com"}).status_code)
    s = c.get("/api/system", headers=h).json()
    print("system cpu", s["resources"]["cpu"], "ram", s["resources"]["ram"]["percent"], "screen", s["screen"])
    print("ai", s["ai"]["mode"], {k: v["detail"] for k, v in s["ai"]["providers"].items()})
    print("settings", c.get("/api/settings", headers=h).json()["settings"]["provider_mode"])
    print("history", c.get("/api/history", headers=h).json())
    r = c.post("/api/chat", headers=h, json={"message": "hello"})
    print("chat", r.status_code, str(r.json())[:300])
    print("routes", sorted({getattr(r, "path", "?") for r in main.app.routes}))
