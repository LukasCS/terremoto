import json

import pytest
from conftest import SAMPLE
from terremoto.feed import parse_fdsn_text
from terremoto.summarizer import (BedrockSummarizer, OllamaSummarizer, TemplateSummarizer, get_summarizer,
                                  level, place_es)

QUAKES = {q.id: q for q in parse_fdsn_text(SAMPLE.read_text(encoding="utf-8"))}


def test_place_in_spanish():
    assert place_es("24 km WSW of Ovalle, Chile") == "a 24 km al oeste-suroeste de Ovalle, Chile"
    assert place_es("off the coast of Aysen, Chile") == "en off the coast of Aysen, Chile"


def test_levels():
    assert [level(m) for m in (4.5, 5.0, 6.1)] == ["informativo", "aviso", "alerta"]


def test_template_summary_uses_chile_time_and_spanish_numbers():
    s = TemplateSummarizer().summarize(QUAKES["us7000u609"])
    assert s.startswith("Sismo de magnitud 4,6 (mb) a 24 km al oeste-suroeste de Ovalle, Chile, a 58 km de profundidad")
    # 12:41 UTC on 13 Dec is 09:41 in Chile (UTC-3 in summer)
    assert "el 13 de diciembre a las 09:41 hora de Chile continental" in s
    assert "superficial" in s and "us7000u609" in s


def test_deep_quake_wording():
    assert "profundo" in TemplateSummarizer().summarize(QUAKES["us7000u5x9"])


def test_bedrock_refuses_without_model_id():
    with pytest.raises(RuntimeError, match="not wired"):
        BedrockSummarizer(model_id="").summarize(QUAKES["us7000u609"])


def test_bedrock_request_shape_with_fake_client():
    class Fake:
        def converse(self, **kw):
            self.kw = kw
            return {"output": {"message": {"content": [{"text": " Resumen. "}]}}}
    fake = Fake()
    out = BedrockSummarizer(model_id="some-model", client=fake).summarize(QUAKES["us7000u609"])
    assert out == "Resumen." and fake.kw["modelId"] == "some-model"


def test_ollama_request_shape(monkeypatch):
    sent = {}

    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def read(self): return json.dumps({"message": {"role": "assistant", "content": " Hubo un sismo. "}}).encode()

    def fake_urlopen(req, timeout):
        sent["url"], sent["body"] = req.full_url, json.loads(req.data)
        return Resp()
    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    out = OllamaSummarizer(host="http://h:1", model="m").summarize(QUAKES["us7000u609"])
    assert sent["url"] == "http://h:1/api/chat" and sent["body"]["model"] == "m"
    assert "Ovalle" in sent["body"]["messages"][0]["content"] and out.startswith("Hubo un sismo.")


def test_factory():
    assert get_summarizer("template").name == "template"
    with pytest.raises(ValueError):
        get_summarizer("nope")
