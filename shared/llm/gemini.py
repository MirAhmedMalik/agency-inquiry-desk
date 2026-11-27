"""Google Gemini provider (REST). Only features that all providers share are used.

Free tier: Google may use and read what is sent. Fake data only.
"""

import httpx

from shared.llm.types import ProviderError, ProviderReply

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"


class GeminiProvider:
    name = "gemini-free"
    # free tier (no billing set up); change these if a paid key is ever used
    usd_per_million_input = 0.0
    usd_per_million_output = 0.0

    def __init__(self, model: str, api_key: str, http: httpx.Client | None = None):
        if not api_key:
            raise ValueError("GEMINI_API_KEY is empty")
        self.model = model
        self._key = api_key
        self._http = http or httpx.Client(timeout=120)
        self.name = f"gemini-free:{model}"  # each model rests on its own after errors

    def __repr__(self):  # the key must never show up in logs or errors
        return f"GeminiProvider({self.model})"

    def complete(self, instructions: str, client_text: str, *,
                 max_output_tokens: int, temperature: float) -> ProviderReply:
        body = {
            "systemInstruction": {"parts": [{"text": instructions}]},
            "contents": [{"role": "user", "parts": [{"text": client_text}]}],
            "generationConfig": {"temperature": temperature,
                                 "maxOutputTokens": max_output_tokens,
                                 "responseMimeType": "application/json"},
        }
        try:
            response = self._http.post(f"{BASE_URL}/{self.model}:generateContent", json=body,
                                       headers={"x-goog-api-key": self._key})
        except httpx.HTTPError as error:
            raise ProviderError(f"network: {type(error).__name__}") from None
        if response.status_code != 200:
            raise ProviderError(f"HTTP {response.status_code}")
        try:
            data = response.json()
            finish = data["candidates"][0].get("finishReason", "STOP")
            if finish != "STOP":  # a cut-off answer must not pass as a bad form
                raise ProviderError(f"answer not finished: {str(finish)[:30]}")
            parts = data["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
            usage = data.get("usageMetadata", {})
            return ProviderReply(
                text, usage.get("promptTokenCount", 0),
                usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0))
        except (ValueError, KeyError, IndexError, TypeError):
            raise ProviderError("reply had no text (blocked or cut off)") from None
