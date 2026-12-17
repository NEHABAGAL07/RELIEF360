from typing import Any, Dict, Optional
import httpx

from app.core.config import get_settings

SUPPORTED_PROVIDERS = {"none", "openai", "anthropic", "gemini", "ollama"}


def get_llm_status() -> Dict[str, Any]:
    settings = get_settings()
    provider = (settings.llm_provider or "none").lower()
    has_key = bool(settings.llm_api_key)
    configured = (
        provider == "ollama"
        or (provider in ("openai", "anthropic", "gemini") and has_key)
    )
    return {
        "provider": provider,
        "model": settings.llm_model or None,
        "configured": configured,
        "supported_providers": sorted(SUPPORTED_PROVIDERS),
        "fallback_mode": "grounded_deterministic" if not configured else "llm_rag_tools",
    }


async def generate_llm_completion(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.1,
) -> Dict[str, Any]:
    """
    Provider-independent backend-only LLM adapter supporting OpenAI, Anthropic,
    Gemini, and Ollama. Returns explicit status if unconfigured or unreachable.
    """
    settings = get_settings()
    provider = (settings.llm_provider or "none").lower()
    api_key = settings.llm_api_key

    if provider == "none":
        return {"status": "unconfigured", "text": None, "provider": "none"}

    if provider in ("openai", "anthropic", "gemini") and not api_key:
        return {
            "status": "credentials_required",
            "error": f"LLM_API_KEY is required when LLM_PROVIDER={provider}.",
            "text": None,
            "provider": provider,
        }

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            if provider == "openai":
                base = (settings.llm_base_url or "https://api.openai.com/v1").rstrip("/")
                model = settings.llm_model or "gpt-4o-mini"
                resp = await client.post(
                    f"{base}/chat/completions",
                    headers={"Authorization": f"Bearer {api_key}"},
                    json={
                        "model": model,
                        "temperature": temperature,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )
                if resp.status_code != 200:
                    return {"status": "error", "error": f"OpenAI HTTP {resp.status_code}", "text": None, "provider": provider}
                data = resp.json()
                txt = data["choices"][0]["message"]["content"]
                return {"status": "ok", "text": txt, "provider": provider, "model": model}

            if provider == "anthropic":
                base = (settings.llm_base_url or "https://api.anthropic.com").rstrip("/")
                model = settings.llm_model or "claude-3-5-sonnet-latest"
                resp = await client.post(
                    f"{base}/v1/messages",
                    headers={
                        "x-api-key": api_key,
                        "anthropic-version": "2023-06-01",
                    },
                    json={
                        "model": model,
                        "max_tokens": 1024,
                        "temperature": temperature,
                        "system": system_prompt,
                        "messages": [{"role": "user", "content": user_prompt}],
                    },
                )
                if resp.status_code != 200:
                    return {"status": "error", "error": f"Anthropic HTTP {resp.status_code}", "text": None, "provider": provider}
                data = resp.json()
                txt = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
                return {"status": "ok", "text": txt, "provider": provider, "model": model}

            if provider == "gemini":
                model = settings.llm_model or "gemini-2.5-flash"
                base = (settings.llm_base_url or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
                resp = await client.post(
                    f"{base}/models/{model}:generateContent",
                    params={"key": api_key},
                    json={
                        "systemInstruction": {"parts": [{"text": system_prompt}]},
                        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                        "generationConfig": {"temperature": temperature},
                    },
                )
                if resp.status_code != 200:
                    return {"status": "error", "error": f"Gemini HTTP {resp.status_code}", "text": None, "provider": provider}
                data = resp.json()
                parts = data["candidates"][0]["content"]["parts"]
                txt = "".join(p.get("text", "") for p in parts)
                return {"status": "ok", "text": txt, "provider": provider, "model": model}

            if provider == "ollama":
                base = (settings.llm_base_url or "http://localhost:11434").rstrip("/")
                model = settings.llm_model or "llama3.1"
                resp = await client.post(
                    f"{base}/api/chat",
                    json={
                        "model": model,
                        "stream": False,
                        "options": {"temperature": temperature},
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )
                if resp.status_code != 200:
                    return {"status": "error", "error": f"Ollama HTTP {resp.status_code}", "text": None, "provider": provider}
                data = resp.json()
                txt = (data.get("message") or {}).get("content", "")
                return {"status": "ok", "text": txt, "provider": provider, "model": model}

        return {"status": "error", "error": f"Unsupported LLM_PROVIDER: {provider}", "text": None, "provider": provider}
    except Exception as exc:
        return {"status": "error", "error": f"LLM provider request failed: {exc}", "text": None, "provider": provider}
