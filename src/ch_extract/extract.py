"""Extractors that turn visible accounts text into an `Accounts` record."""

from __future__ import annotations

import json
import os
import re
from datetime import UTC, datetime
from typing import Protocol

from pydantic import ValidationError

from .schema import Accounts

SYSTEM = (
    "You extract figures from UK company accounts. Return ONLY a JSON object with keys: "
    "company_name, period_end (YYYY-MM-DD), turnover, profit_loss, net_assets, cash, employees. "
    "Use full GBP amounts as plain numbers (expand 'k' or '£000' columns), negative for losses or "
    "net liabilities, and the CURRENT period, not the comparative year. Use null if a figure is absent."
)


class Extractor(Protocol):
    name: str

    def extract(self, text: str) -> Accounts: ...


# ---------- Baseline: regular expressions ----------

_NUM = r"\(?-?£?\s*[\d,]+(?:\.\d+)?\)?"
PATTERNS = {
    "turnover": r"\b(?:turnover|revenue)\b[^\d(£-]{0,60}(" + _NUM + ")",
    "profit_loss": r"\b(?:profit|loss)(?: for the (?:financial )?(?:year|period))?\b[^\d(£-]{0,60}(" + _NUM + ")",
    "net_assets": r"\bnet (?:assets|liabilities)\b[^\d(£-]{0,60}(" + _NUM + ")",
    "cash": r"\bcash at bank(?: and in hand)?\b[^\d(£-]{0,60}(" + _NUM + ")",
    "employees": r"\baverage number of (?:persons employed|employees)[^\d]{0,60}(\d+)",
}


def parse_amount(raw: str) -> float:
    negative = raw.strip().startswith("(") or "-" in raw
    value = float(re.sub(r"[^\d.]", "", raw))
    return -value if negative else value


class RegexExtractor:
    """Takes the first number after each label. Fast and free, but brittle by design."""

    name = "regex-baseline"

    def extract(self, text: str) -> Accounts:
        data: dict[str, object] = {}
        for field, pattern in PATTERNS.items():
            m = re.search(pattern, text, flags=re.IGNORECASE)
            if m:
                value = parse_amount(m.group(1))
                data[field] = int(value) if field == "employees" else value
        m = re.search(r"^(.*(?:LIMITED|LTD|PLC|LLP))\b", text, flags=re.MULTILINE | re.IGNORECASE)
        if m:
            data["company_name"] = m.group(1).strip()
        m = re.search(r"(\d{1,2} [A-Z][a-z]+ \d{4})", text)
        if m:
            try:
                data["period_end"] = datetime.strptime(m.group(1), "%d %B %Y").replace(tzinfo=UTC).date()
            except ValueError:
                pass
        return Accounts(**data)


# ---------- LLM extractor with validation and one repair retry ----------

class LLMClient(Protocol):
    def complete(self, system: str, prompt: str) -> str: ...


def _json_object(text: str) -> dict:
    m = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not m:
        raise ValueError("no JSON object in model output")
    return json.loads(m.group(0))


class LLMExtractor:
    def __init__(self, client: LLMClient, name: str = "llm", max_chars: int = 30_000):
        self.client = client
        self.name = name
        self.max_chars = max_chars
        self.repairs = 0

    def extract(self, text: str) -> Accounts:
        prompt = f"Accounts text:\n\n{text[: self.max_chars]}"
        raw = self.client.complete(SYSTEM, prompt)
        try:
            return Accounts(**_json_object(raw))
        except (ValueError, ValidationError) as err:
            # Show the model its own output and the validation error, ask once for a fix
            self.repairs += 1
            raw = self.client.complete(
                SYSTEM, f"{prompt}\n\nYour previous reply:\n{raw}\n\nIt was invalid: {err}\nReturn corrected JSON only.")
            return Accounts(**_json_object(raw))


def default_llm_client() -> LLMClient:
    provider = os.getenv("LLM_PROVIDER", "").lower()
    if provider == "anthropic":
        import anthropic

        client, model = anthropic.Anthropic(), os.getenv("LLM_MODEL", "claude-sonnet-5-5")

        class _A:
            def complete(self, system: str, prompt: str) -> str:
                msg = client.messages.create(model=model, max_tokens=500, system=system,
                                             messages=[{"role": "user", "content": prompt}])
                return msg.content[0].text
        return _A()
    if provider == "openai":
        from openai import OpenAI

        oc, model = OpenAI(), os.getenv("LLM_MODEL", "gpt-4o-mini")

        class _O:
            def complete(self, system: str, prompt: str) -> str:
                r = oc.chat.completions.create(model=model, response_format={"type": "json_object"},
                                               messages=[{"role": "system", "content": system},
                                                         {"role": "user", "content": prompt}])
                return r.choices[0].message.content or ""
        return _O()
    raise SystemExit("Set LLM_PROVIDER=anthropic or openai to use the LLM extractor")
