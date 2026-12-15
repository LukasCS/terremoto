"""Plain-Spanish summary of a quake, behind one small interface.

The plan names Amazon Bedrock for this step. Bedrock is a paid service with no local
stand-in, so it sits behind `Summarizer` like every other implementation:

- TemplateSummarizer: fixed Spanish sentences, no model. Used by default and in CI.
- OllamaSummarizer:   a free local model through the Ollama HTTP API.
- BedrockSummarizer:  written against the Bedrock Converse API, never called in this repo.

Pick one with the SUMMARIZER environment variable: template | ollama | bedrock.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from datetime import datetime, timezone
from typing import Protocol

from .feed import Quake

try:  # Lambda images and most systems ship tz data; fall back to UTC if not.
    from zoneinfo import ZoneInfo

    SANTIAGO = ZoneInfo("America/Santiago")
except Exception:  # pragma: no cover
    SANTIAGO = None

DIRECTIONS = {
    "N": "norte", "S": "sur", "E": "este", "W": "oeste",
    "NE": "noreste", "NW": "noroeste", "SE": "sureste", "SW": "suroeste",
    "NNE": "nor-noreste", "ENE": "este-noreste", "ESE": "este-sureste", "SSE": "sur-sureste",
    "SSW": "sur-suroeste", "WSW": "oeste-suroeste", "WNW": "oeste-noroeste", "NNW": "nor-noroeste",
}
MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
          "septiembre", "octubre", "noviembre", "diciembre"]


class Summarizer(Protocol):
    name: str

    def summarize(self, q: Quake) -> str: ...


def level(mag: float) -> str:
    """Alert level used by this app (its own rule, not an official scale)."""
    if mag >= 6.0:
        return "alerta"
    if mag >= 5.0:
        return "aviso"
    return "informativo"


def place_es(place: str) -> str:
    """'24 km WSW of Ovalle, Chile' -> 'a 24 km al oeste-suroeste de Ovalle, Chile'."""
    m = re.match(r"^(\d+) km ([NSEW]{1,3}) of (.+)$", place.strip())
    if not m:
        return f"en {place.strip()}"
    km, d, town = m.groups()
    return f"a {km} km al {DIRECTIONS.get(d, d)} de {town}"


def local_time_es(iso_utc: str) -> str:
    t = datetime.fromisoformat(iso_utc.replace("Z", "+00:00")).astimezone(timezone.utc)
    if SANTIAGO is None:
        return f"el {t.day} de {MONTHS[t.month - 1]} a las {t:%H:%M} UTC"
    lt = t.astimezone(SANTIAGO)
    return f"el {lt.day} de {MONTHS[lt.month - 1]} a las {lt:%H:%M} hora de Chile continental"


def facts(q: Quake) -> str:
    mag = f"{q.mag:.1f}".replace(".", ",")
    return (f"Sismo de magnitud {mag} ({q.mag_type}) {place_es(q.place)}, "
            f"a {q.depth_km:.0f} km de profundidad, {local_time_es(q.time)}.")


class TemplateSummarizer:
    name = "template"

    def summarize(self, q: Quake) -> str:
        depth = ("Es un sismo superficial, por eso se siente más cerca del epicentro."
                 if q.depth_km < 70 else
                 "Es un sismo profundo, por eso suele sentirse más suave pero en un área amplia.")
        return f"{facts(q)} {depth} Nivel de esta app: {level(q.mag)}. Fuente de datos: USGS ({q.id})."


PROMPT = ("Escribe en español de Chile, en dos frases simples y sin exagerar, un resumen para "
          "vecinos de este sismo. No inventes daños, víctimas ni alertas de tsunami. Datos: {facts}")


class OllamaSummarizer:
    """Calls a local Ollama server (free). Default model is small enough for a laptop CPU."""

    name = "ollama"

    def __init__(self, host: str | None = None, model: str | None = None, timeout: float = 120.0):
        self.host = (host or os.environ.get("OLLAMA_HOST", "http://localhost:11434")).rstrip("/")
        self.model = model or os.environ.get("OLLAMA_MODEL", "qwen2.5:3b")
        self.timeout = timeout

    def summarize(self, q: Quake) -> str:
        body = json.dumps({"model": self.model, "stream": False,
                           "messages": [{"role": "user", "content": PROMPT.format(facts=facts(q))}],
                           "options": {"temperature": 0.2, "num_predict": 160}}).encode()
        req = urllib.request.Request(self.host + "/api/chat", data=body,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:  # noqa: S310
            text = json.loads(resp.read())["message"]["content"].strip()
        return f"{text} (Datos: USGS {q.id})"


class BedrockSummarizer:
    """Amazon Bedrock Converse API. Written for the real service; not called in this repo."""

    name = "bedrock"

    def __init__(self, model_id: str | None = None, client=None):
        self.model_id = model_id or os.environ.get("BEDROCK_MODEL_ID", "")
        self._client = client

    def summarize(self, q: Quake) -> str:
        if not self.model_id:
            raise RuntimeError("BEDROCK_MODEL_ID is not set; Bedrock is not wired in this project")
        import boto3

        client = self._client or boto3.client("bedrock-runtime")
        out = client.converse(
            modelId=self.model_id,
            messages=[{"role": "user", "content": [{"text": PROMPT.format(facts=facts(q))}]}],
            inferenceConfig={"maxTokens": 200, "temperature": 0.2},
        )
        return out["output"]["message"]["content"][0]["text"].strip()


def get_summarizer(kind: str | None = None) -> Summarizer:
    kind = (kind or os.environ.get("SUMMARIZER", "template")).lower()
    if kind == "template":
        return TemplateSummarizer()
    if kind == "ollama":
        return OllamaSummarizer()
    if kind == "bedrock":
        return BedrockSummarizer()
    raise ValueError(f"unknown SUMMARIZER {kind!r}")
