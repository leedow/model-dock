import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import httpx
from modeldock.entities import Model
from sqlalchemy import select


async def test_model_descriptions_persist_validate_and_preserve_legacy_updates(system):
    client, app, _ = system
    seeded = (await client.get("/api/v1/models")).json()["data"]
    assert len(seeded) == 4
    assert all("模拟" in model["description"] for model in seeded)
    body = {"name": "described-model", "adapter": "mock.chat", "capability": "chat"}
    created = await client.post("/api/v1/models", json=body)
    assert created.status_code == 201
    model = created.json()
    assert "模拟" in model["description"]
    description = "适用于接口联调。\nOnly simulated responses. <script>plain text</script>"
    updated = await client.put(f"/api/v1/models/{model['id']}", json={**body, "description": description})
    assert updated.status_code == 200
    assert updated.json()["description"] == description
    # Existing API clients that omit the new field must not erase stored content.
    legacy = await client.put(f"/api/v1/models/{model['id']}", json=body)
    assert legacy.status_code == 200
    assert legacy.json()["description"] == description
    async with app.state.sessions() as session:
        persisted = await session.scalar(select(Model).where(Model.id == model["id"]))
        assert persisted.description == description
    invalid = await client.put(f"/api/v1/models/{model['id']}", json={**body, "description": "x" * 1001})
    assert invalid.status_code == 422
    maximum = await client.put(f"/api/v1/models/{model['id']}", json={**body, "description": "x" * 1000})
    assert maximum.status_code == 200
    cleared = await client.put(f"/api/v1/models/{model['id']}", json={**body, "description": ""})
    assert cleared.status_code == 200
    assert cleared.json()["description"] == ""


async def test_description_access_follows_model_grants(system):
    client, app, _ = system
    model = (await client.get("/api/v1/models")).json()["data"][0]
    created = await client.post(
        "/api/v1/users",
        json={
            "username": "description-reader",
            "password": "testing-password-123",
            "model_ids": [model["id"]],
        },
    )
    assert created.status_code == 201
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as reader:
        login = await reader.post(
            "/api/v1/auth/login", json={"username": "description-reader", "password": "testing-password-123"}
        )
        reader.headers["x-csrf-token"] = login.json()["csrf_token"]
        visible = (await reader.get("/api/v1/models")).json()["data"]
        assert [m["id"] for m in visible] == [model["id"]]
        assert visible[0]["description"] == model["description"]
        changed = await reader.put(
            f"/api/v1/models/{model['id']}",
            json={
                "name": model["name"],
                "adapter": model["adapter"],
                "capability": model["capability"],
                "description": "No",
            },
        )
        assert changed.status_code == 403


def test_description_migration_backfills_existing_models_and_roundtrips(tmp_path):
    root = Path(__file__).resolve().parents[1]
    database = tmp_path / "migration.sqlite"
    env = {**os.environ, "MODELDock_DATABASE_URL": f"sqlite+aiosqlite:///{database}"}

    def migrate(*args):
        result = subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 0, result.stdout + result.stderr

    migrate("upgrade", "b7d3a582910e")
    with sqlite3.connect(database) as connection:
        for adapter in ("mock.chat", "local.sensevoice.asr", "openai_compatible.chat", "legacy.custom"):
            connection.execute(
                "INSERT INTO models (id, name, capability, adapter, enabled, config, device, memory_mb, "
                "concurrency, timeout_seconds, idle_seconds, state, active, created_at) "
                "VALUES (?, ?, 'chat', ?, 0, '{}', 'cpu', 0, 1, 120, 600, 'unloaded', 0, ?)",
                (adapter, adapter, adapter, time.time()),
            )
    migrate("upgrade", "head")
    migrate("check")
    with sqlite3.connect(database) as connection:
        descriptions = dict(connection.execute("SELECT adapter, description FROM models"))
        assert len(descriptions) == 4
        assert "模拟" in descriptions["mock.chat"]
        assert "本地 SenseVoice" in descriptions["local.sensevoice.asr"]
        assert "OpenAI" in descriptions["openai_compatible.chat"]
        assert "自定义" in descriptions["legacy.custom"]
        connection.execute(
            "UPDATE models SET description = ? WHERE adapter = 'mock.chat'", ("用户编辑的简介",)
        )
    migrate("upgrade", "head")
    with sqlite3.connect(database) as connection:
        assert (
            connection.execute("SELECT description FROM models WHERE adapter = 'mock.chat'").fetchone()[0]
            == "用户编辑的简介"
        )
    migrate("downgrade", "b7d3a582910e")
    with sqlite3.connect(database) as connection:
        assert "description" not in [column[1] for column in connection.execute("PRAGMA table_info(models)")]
        assert connection.execute("SELECT count(*) FROM models").fetchone()[0] == 4
    migrate("upgrade", "head")
    migrate("check")
