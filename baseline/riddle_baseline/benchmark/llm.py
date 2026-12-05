"""Chat models for the agent and the simulated user.

One provider routing for both. The model name decides the provider:
``openrouter/<model>`` goes to OpenRouter (``OPENROUTER_PROVIDER`` pins the provider
there), names with ``deepseek`` to the API of DeepSeek, names with ``claude`` to
Anthropic, local model names (``qwen``, ``llama``, ...) to Ollama, everything else
to OpenAI.
"""

from __future__ import annotations

import logging
from typing import Any

from riddle_baseline.config import get_settings

logger = logging.getLogger(__name__)

_OLLAMA_PATTERNS = ("qwen", "llama", "deepseek-r1", "mistral", "gemma", "phi")

# Models that take no sampling temperature and reason by default: the request is sent without one, as the
# provider defines the model. GPT-6.x accepts function tools together with reasoning only in the Responses API;
# Claude Opus/Sonnet 5.x reject `temperature` and think adaptively (the size of the thinking decided by the
# model), with room for long answers.
_RESPONSES_API_PREFIXES = ("gpt-6",)
_ADAPTIVE_THINKING_PREFIXES = ("claude-opus-5", "claude-sonnet-5", "claude-fable-5")
ANTHROPIC_MAX_TOKENS = 32000


def takes_temperature(model: str) -> bool:
    """Whether the model's API accepts a sampling temperature (recorded with the run)."""
    m = model.removeprefix("openrouter/").split("/")[-1]
    return not m.startswith(("o1", "o3", "o4", "gpt-5", *_RESPONSES_API_PREFIXES, *_ADAPTIVE_THINKING_PREFIXES))


def _reasoning_kwargs(model: str) -> dict:
    """OpenAI reasoning models reject a temperature; everything else gets one."""
    if model.startswith(("o1", "o3", "o4", "gpt-5")):
        return {}
    return {"temperature": 0}


def build_chat_model(model: str, temperature: float = 0.0) -> Any:
    """A tool-calling LangChain chat model for ``model``."""
    settings = get_settings()
    lower = model.lower()
    if model.startswith("openrouter/"):
        from langchain_openai import ChatOpenAI

        pinned = settings.openrouter_provider.strip()
        extra = {"provider": {"order": [pinned], "allow_fallbacks": False}} if pinned else None
        # a request that gets no answer is ended after 5 minutes and sent again (twice): without a time limit a
        # provider that does not answer would keep the run waiting
        return ChatOpenAI(model=model[len("openrouter/"):], api_key=settings.openrouter_api_key,
                          base_url=settings.openrouter_base_url, temperature=temperature, extra_body=extra,
                          timeout=300, max_retries=2)
    if any(p in lower for p in _OLLAMA_PATTERNS) and "deepseek-chat" not in lower:
        from langchain_ollama import ChatOllama

        return ChatOllama(model=model, base_url=settings.ollama_base_url, temperature=temperature)
    if "claude" in lower:
        from langchain_anthropic import ChatAnthropic

        if model.startswith(_ADAPTIVE_THINKING_PREFIXES):
            return ChatAnthropic(model=model, api_key=settings.anthropic_api_key, max_tokens=ANTHROPIC_MAX_TOKENS,
                                 thinking={"type": "adaptive"}, timeout=600, max_retries=2,
                                 # prompt cache: every turn sends the conversation again; the part sent before is
                                 # read from the cache; what the model gets is the same
                                 model_kwargs={"cache_control": {"type": "ephemeral"}})
        return ChatAnthropic(model=model, api_key=settings.anthropic_api_key, temperature=temperature)
    if "deepseek" in lower:
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=model, api_key=settings.deepseek_api_key,
                          base_url="https://api.deepseek.com", temperature=temperature)
    from langchain_openai import ChatOpenAI

    if model.startswith(_RESPONSES_API_PREFIXES):
        from riddle_baseline.key_fallback import http_clients

        # the second key takes over when the first one's budget is used up (key_fallback); reasoning effort
        # "medium", OpenAI's default for the model (the API reports effort "medium" when none is sent), stated so
        # that the run does not depend on a changed default
        return ChatOpenAI(model=model, api_key=settings.openai_api_key, use_responses_api=True,
                          reasoning={"effort": "medium"}, timeout=600, max_retries=2,
                          **http_clients(settings.openai_api_key, settings.openai_api_key_fallback, 600))
    kwargs = _reasoning_kwargs(model)
    if "temperature" in kwargs:
        kwargs["temperature"] = temperature
    return ChatOpenAI(model=model, api_key=settings.openai_api_key, **kwargs)


def build_agent_llm(model: str | None = None) -> Any:
    """The agent's model (temperature 0.1 where the model takes one)."""
    return build_chat_model(model or get_settings().agent_model, temperature=0.1)
