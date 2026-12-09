"""The built-in assistant's client: a small provider-neutral layer, for people who paste in their own
key. The first provider is Anthropic (Claude), through its Messages API and its official Python
package `anthropic` (an optional package: imported only when a request is sent, so the app starts
and works without it; available() says whether it is there without importing it).

    ok, why = available("anthropic")
    ai = make("anthropic", key)                            (base_url: a stand-in, for tests)
    got = ai.ask_json(system, prompt, schema, model="claude-opus-5-5")
    got["data"]   the answer, a dict matching the JSON schema
    got["usage"]  {"input_tokens", "output_tokens"}; got["model"]: the model that answered

Errors are AssistantError with .kind ("missing" the package isn't installed, "auth" the key wasn't
accepted, "rate" too many requests (.retry_after seconds), "refused" the model declined, "cut" the
answer was cut off, "malformed" the answer wasn't what was asked for, "network", "server", "model"
the model isn't available to this key, "other") and words for the person.

Anthropic, as its documentation said on 2026-12-02 (the claude-api reference): models
claude-opus-5-5 (the default: the current Opus), claude-sonnet-5-5, claude-haiku-5-5; structured
outputs through output_config.format {"type": "json_schema", "schema"} (every object
additionalProperties false); effort in output_config; thinking is adaptive and always on for Opus
5.5 (never sent); a refusal is HTTP 200 with stop_reason "refusal"; Opus and Sonnet take the
server-side fallback (beta "server-side-fallback-2026-07-01", fallbacks "default"), Haiku has none.
Requests carry the key and the content asked for, nothing about the person (no metadata.user_id).

Another provider is added as a class with the same ask_json and an entry in PROVIDERS.
"""
from __future__ import annotations

import importlib.util
import json

from ..i18n import N_, _

FALLBACK_BETA = "server-side-fallback-2026-07-01"

PROVIDERS = {
    "anthropic": {
        "name": "Anthropic (Claude)",   # i18n-ignore (a product)
        "package": "anthropic",
        "default": "claude-opus-5-5",
        "models": [
            {"id": "claude-opus-5-5", "name": "Claude Opus 5.5", "note": N_("the most careful grouping (the default)"),   # i18n-ignore (names)
             "fallbacks": True},
            {"id": "claude-sonnet-5-5", "name": "Claude Sonnet 5.5", "note": N_("quicker, about half the price"),   # i18n-ignore (names)
             "fallbacks": True},
            {"id": "claude-haiku-5-5", "name": "Claude Haiku 5.5", "note": N_("quickest and cheapest; rougher groups"),   # i18n-ignore (names)
             "fallbacks": False},
        ],
        "key_page": "https://platform.claude.com/settings/keys",
        "key_shape": "sk-ant-",
        "max_tokens": 16000,
    },
}


class AssistantError(Exception):
    def __init__(self, kind: str, words: str, retry_after: float | None = None):
        super().__init__(words)
        self.kind = kind
        self.words = words
        self.retry_after = retry_after


def provider_info(provider: str) -> dict:
    if provider not in PROVIDERS:
        raise AssistantError("other", _("No provider called {name}", name=provider))
    return PROVIDERS[provider]


def models_shown(provider: str) -> list[dict]:
    """The provider's models for the window: as PROVIDERS lists them, each note in the language in use."""
    return [{**m, "note": _(m["note"]) if m.get("note") else ""} for m in provider_info(provider)["models"]]


def model_name(provider: str, model: str) -> str:
    for m in PROVIDERS.get(provider, {}).get("models", []):
        if m["id"] == model:
            return m["name"]
    return model


def chosen_model(provider: str, model: str | None) -> str:
    info = provider_info(provider)
    return model or info["default"]


def available(provider: str = "anthropic") -> tuple[bool, str]:
    """Whether the provider's package is installed (looked for, not imported) and, if not, what's missing."""
    info = provider_info(provider)
    try:
        found = importlib.util.find_spec(info["package"]) is not None
    except (ImportError, ValueError):
        found = False
    return (True, "") if found else (False, _("The assistant needs the Python package “{package}”, which isn't installed. "
                                              "Installing archive again adds it, or: pip install {package}", package=info["package"]))


def make(provider: str, key: str, base_url: str | None = None, timeout: float = 300.0):
    if not key:
        raise AssistantError("auth", _("There's no key for the assistant yet: paste one in Settings ▸ AI agents"))
    if provider == "anthropic":
        return AnthropicAssistant(key, base_url=base_url, timeout=timeout)
    raise AssistantError("other", _("No provider called {name}", name=provider))


def parse_json(text: str) -> dict:
    """The answer's JSON (an object), or AssistantError("malformed")."""
    t = (text or "").strip()
    if t.startswith("```"):
        t = t.strip("`")
        t = t[t.find("{"):] if "{" in t else t
    try:
        data = json.loads(t)
    except ValueError:
        start, end = t.find("{"), t.rfind("}")
        try:
            data = json.loads(t[start:end + 1]) if start >= 0 and end > start else None
        except ValueError:
            data = None
    if not isinstance(data, dict):
        raise AssistantError("malformed", _("The assistant's answer wasn't in the form asked for"))
    return data


class AnthropicAssistant:
    provider = "anthropic"

    def __init__(self, key: str, base_url: str | None = None, timeout: float = 300.0):
        ok, why = available("anthropic")
        if not ok:
            raise AssistantError("missing", why)
        try:
            import anthropic
        except Exception as exc:   # noqa: BLE001 (a broken install: said, the app goes on)
            raise AssistantError("missing", _("The Python package “anthropic” couldn't be loaded ({why})", why=type(exc).__name__)) from None
        self._sdk = anthropic
        kw = {"api_key": key, "max_retries": 2, "timeout": timeout}
        if base_url:
            kw["base_url"] = base_url
        self.client = anthropic.Anthropic(**kw)

    def ask_json(self, system: str, prompt: str, schema: dict, model: str | None = None, effort: str = "medium",
                 max_tokens: int | None = None) -> dict:
        sdk = self._sdk
        model = chosen_model("anthropic", model)
        info = next((m for m in PROVIDERS["anthropic"]["models"] if m["id"] == model), None)
        req = {"model": model, "max_tokens": max_tokens or PROVIDERS["anthropic"]["max_tokens"], "system": system,
               "messages": [{"role": "user", "content": prompt}],
               "output_config": {"effort": effort, "format": {"type": "json_schema", "schema": schema}}}
        try:
            if info is None or info.get("fallbacks"):
                msg = self.client.beta.messages.create(**req, betas=[FALLBACK_BETA], fallbacks="default")
            else:
                msg = self.client.messages.create(**req)
        except sdk.AuthenticationError:
            raise AssistantError("auth", _("Anthropic didn't accept the key: check it in Settings ▸ AI agents")) from None
        except sdk.PermissionDeniedError:
            raise AssistantError("auth", _("This key isn't allowed to use that model or service")) from None
        except sdk.NotFoundError:
            raise AssistantError("model", _("The model {model} isn't available to this key: choose another in Settings ▸ AI agents", model=model)) from None
        except sdk.RateLimitError as exc:
            try:
                after = float(exc.response.headers.get("retry-after") or 0) or None
            except (TypeError, ValueError, AttributeError):
                after = None
            raise AssistantError("rate", _("Anthropic asked to slow down (too many requests); try again in a minute"), retry_after=after) from None
        except sdk.BadRequestError as exc:
            raise AssistantError("other", _("Anthropic didn't take the request: {why}", why=str(getattr(exc, "message", "") or exc))[:300]) from None
        except sdk.APIStatusError as exc:
            kind = "server" if getattr(exc, "status_code", 500) >= 500 else "other"
            raise AssistantError(kind, _("Anthropic had a problem answering (error {code}); try again later", code=str(getattr(exc, "status_code", "?")))) from None
        except sdk.APIConnectionError:
            raise AssistantError("network", _("Anthropic couldn't be reached: check the connection")) from None
        stop = getattr(msg, "stop_reason", None)
        if stop == "refusal":
            raise AssistantError("refused", _("The model declined to answer this batch"))
        text = "".join(getattr(b, "text", "") or "" for b in (getattr(msg, "content", None) or []) if getattr(b, "type", "") == "text")
        if stop == "max_tokens":
            raise AssistantError("cut", _("The answer was cut off before the end"))
        usage = getattr(msg, "usage", None)
        return {"data": parse_json(text), "model": getattr(msg, "model", model) or model,
                "usage": {"input_tokens": getattr(usage, "input_tokens", 0) or 0, "output_tokens": getattr(usage, "output_tokens", 0) or 0}}
