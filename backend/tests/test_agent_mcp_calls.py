from __future__ import annotations

from contextlib import asynccontextmanager
from types import SimpleNamespace

import anyio
import httpx
from google.genai import types
from mcp.client.streamable_http import streamable_http_client as official_streamable_http_client
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

import backend.agent as agent
from backend import mcp_server
from backend.core import User
from backend.main import app
from backend.mcp_server import JWTVerifier, auth_context_middleware, mcp
from backend.tests.test_core import client as isolated_client
from backend.tests.test_core import seed


def test_agent_executes_function_call_through_authenticated_mcp(isolated_client, monkeypatch):
    api, session_factory = isolated_client
    db = session_factory()
    seed(db)
    db.close()
    token_response = api.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Chennai", "budget": 500})
    assert token_response.status_code == 200
    token = token_response.json()["token"]
    db = session_factory()
    user = db.query(User).filter_by(city="Chennai", display_name="Evaluation user").first()
    assert user is not None

    monkeypatch.setattr(agent.settings, "gemini_api_key", "offline-test-key")
    monkeypatch.setattr(agent.settings, "gemini_model", "offline-function-test")
    original_mcp_session = mcp_server.SessionLocal
    mcp_server.SessionLocal = session_factory

    test_mcp = FastMCP(
        "Twiggy Agent Test",
        stateless_http=True,
        json_response=True,
        streamable_http_path="/",
        transport_security=TransportSecuritySettings(allowed_hosts=["testserver"], allowed_origins=[]),
        token_verifier=JWTVerifier(),
        auth=mcp.settings.auth,
    )
    test_mcp._tool_manager = mcp._tool_manager.__class__(tools=mcp._tool_manager.list_tools())
    test_app = auth_context_middleware(test_mcp.streamable_http_app())
    models = SimpleNamespace(calls=0, received_mcp_result=False)

    async def generate_content(*, model, contents, config):
        models.calls += 1
        if models.calls == 1:
            request_content = types.Content(
                role="model",
                parts=[types.Part(function_call=types.FunctionCall(name="get_user_profile", args={}))],
            )
            return SimpleNamespace(candidates=[SimpleNamespace(content=request_content)], text=None)
        models.received_mcp_result = any(
            part.function_response is not None
            for content in contents
            for part in (content.parts or [])
        )
        return SimpleNamespace(candidates=[], text="Your profile is set for Chennai.")

    mock_client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content)))
    monkeypatch.setattr(agent.genai, "Client", lambda api_key, **_: mock_client)

    @asynccontextmanager
    async def in_process_official_client(url, *, headers=None, timeout=30, sse_read_timeout=60):
        transport = httpx.ASGITransport(app=test_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver", headers=headers) as http_client:
            async with official_streamable_http_client("http://testserver/", http_client=http_client) as streams:
                yield streams

    monkeypatch.setattr(agent, "streamable_http_client", in_process_official_client)

    async def run_agent():
        async with test_mcp.session_manager.run():
            return await agent.run_gemini_chat("Find something for me", [], user, db)

    try:
        result = anyio.run(run_agent)
    finally:
        db.close()
        mcp_server.SessionLocal = original_mcp_session

    assert result["message"] == "Your profile is set for Chennai."
    assert result["tool_trace"] == [{"tool": "get_user_profile", "status": "completed"}]
    assert models.calls == 2
    assert models.received_mcp_result is True
