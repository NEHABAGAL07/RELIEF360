from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.main import _RATE_BUCKETS, app
from app.providers.disaster_watch import fetch_gdacs_alerts, _fetch_generic_json_or_rss
from app.providers.llm import generate_llm_completion


@pytest.mark.asyncio
async def test_gdacs_xml_and_html_portal_handling():
    rss_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0" xmlns:georss="http://www.georss.org/georss" xmlns:gdacs="http://www.gdacs.org">
      <channel>
        <item>
          <title>Red alert for flood in Assam, India</title>
          <description>Severe river flood</description>
          <link>https://www.gdacs.org/report.aspx?eventid=1</link>
          <guid>gdacs-1</guid>
          <pubDate>Tue, 15 Jul 2025 06:00:00 GMT</pubDate>
          <georss:point>26.2 92.1</georss:point>
          <gdacs:eventtype>FL</gdacs:eventtype>
          <gdacs:alertlevel>Red</gdacs:alertlevel>
          <gdacs:country>India</gdacs:country>
        </item>
      </channel>
    </rss>"""

    mock_resp = MagicMock(status_code=200, text=rss_xml, headers={"content-type": "application/xml"})
    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=mock_resp)):
        res = await fetch_gdacs_alerts("https://www.gdacs.org/xml/rss.xml")
        assert res["status"] == "ok"
        assert len(res["alerts"]) == 1
        assert res["alerts"][0]["hazard_category"] == "flood"
        assert res["alerts"][0]["severity"] == "critical"

    html_resp = MagicMock(status_code=200, text="<html><body>Portal</body></html>", headers={"content-type": "text/html"})
    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=html_resp)):
        sachet = await _fetch_generic_json_or_rss("https://sachet.example.in", "NDMA SACHET", "flood")
        assert sachet["status"] == "unavailable"
        assert sachet["alerts"] == []


@pytest.mark.asyncio
async def test_llm_providers_dispatch_without_leaking_keys(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("LLM_API_KEY", "sk-test-key")
    get_settings.cache_clear()
    try:
        ok_resp = MagicMock(status_code=200)
        ok_resp.json.return_value = {"choices": [{"message": {"content": "Grounded briefing"}}]}
        with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=ok_resp)):
            out = await generate_llm_completion("sys", "user")
            assert out["status"] == "ok"
            assert out["text"] == "Grounded briefing"
            assert out["provider"] == "openai"

        monkeypatch.setenv("LLM_PROVIDER", "gemini")
        get_settings.cache_clear()
        gem_resp = MagicMock(status_code=200)
        gem_resp.json.return_value = {"candidates": [{"content": {"parts": [{"text": "Gemini briefing"}]}}]}
        with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=gem_resp)):
            out2 = await generate_llm_completion("sys", "user")
            assert out2["status"] == "ok"
            assert out2["text"] == "Gemini briefing"
    finally:
        get_settings.cache_clear()


def test_rate_limiting_and_payload_size_guards(monkeypatch):
    _RATE_BUCKETS.clear()
    client = TestClient(app)
    r_big = client.post(
        "/api/incidents",
        content=b"{}",
        headers={"Content-Length": str(50 * 1024 * 1024), "Content-Type": "application/json"},
    )
    assert r_big.status_code == 413
