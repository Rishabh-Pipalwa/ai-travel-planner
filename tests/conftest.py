"""Test configuration: SQLite file DB, in-memory cache, inline runs, fake LLM, mocked HTTP."""
import os
import pathlib

os.environ.update({
    "APP_ENV": "test", "AUTH_MODE": "dev", "RUN_MODE": "inline", "REDIS_URL": "",
    "DATABASE_URL": "sqlite:///./test.db", "LLM_PRIMARY_API_KEY": "",
    "OPEN_METEO_API_KEY": "", "GOOGLE_PLACES_API_KEY": "", "FREE_PLANS_PER_MONTH": "2",
    "RATE_LIMIT_PER_MINUTE": "1000", "AGENT_TIMEOUT_SECONDS": "20",
})

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.agent.llm import ChatResponse, ToolCall, Usage
from app.agent.tools import base as tool_base
from app.cache import cache
from app.db import engine
from app.models import Base
from app.services import trips as trips_svc


class FakeLLM:
    """Scripted chat client. Each item is ('text', str) or ('tool', name, args_json)."""

    def __init__(self, script):
        self.script = list(script)
        self.seen = []

    def complete(self, messages, tools, usage: Usage):
        self.seen.append([m.get("role") for m in messages])
        usage.tokens_in += 100
        usage.tokens_out += 50
        usage.calls += 1
        if not self.script:
            return ChatResponse(content="(script exhausted)", tool_calls=[],
                                provider="fake", model="fake-1")
        step = self.script.pop(0)
        if step[0] == "text":
            return ChatResponse(content=step[1], tool_calls=[], provider="fake", model="fake-1")
        calls = [ToolCall(id=f"call_{i}", name=name, arguments=args)
                 for i, (name, args) in enumerate(step[1])]
        return ChatResponse(content="", tool_calls=calls, provider="fake", model="fake-1")


@pytest.fixture(autouse=True)
def _fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    cache.clear()
    yield
    engine.dispose()


@pytest.fixture
def client():
    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture
def http_mock():
    """Route all tool HTTP through respx; unmatched calls fail loudly."""
    with respx.mock(assert_all_called=False) as router:
        tool_base.set_http(httpx.Client(transport=httpx.MockTransport(router.handler)))
        yield router
        tool_base.set_http(None)


@pytest.fixture
def use_fake_llm():
    def _install(script):
        fake = FakeLLM(script)
        trips_svc.set_llm_factory(lambda: fake)
        return fake
    yield _install
    trips_svc.set_llm_factory(trips_svc.OpenAICompatClient)


def pytest_sessionfinish(session, exitstatus):
    engine.dispose()
    for name in ("test.db", "test.db-wal", "test.db-shm"):
        pathlib.Path(name).unlink(missing_ok=True)
