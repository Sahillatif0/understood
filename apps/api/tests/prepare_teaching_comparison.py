"""Capture two proposed diagnostic requests offline. This script has no live mode."""

import argparse
import json
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import httpx

from app.intelligence import providers
from app.retrieval.compact_teaching import (
    MAX_COMPLETION_TOKENS,
    PROMPT,
    REASONING_EFFORT,
    compact_schema,
)
from app.retrieval.plain_teaching import PLAIN_PROMPT

URL = "https://api.groq.com/openai/v1"
MODEL = "openai/gpt-oss-120b"
SYNTHETIC_SYSTEM = "Return a JSON object with one property named ok set to true."
SYNTHETIC_SCHEMA = {
    "type": "object",
    "properties": {"ok": {"type": "boolean"}},
    "required": ["ok"],
    "additionalProperties": False,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frozen", type=Path, help="Original final-live/capture-1.json")
    parser.add_argument("reviewed_hash", type=Path)
    args = parser.parse_args()
    expected = json.loads(args.frozen.read_text("utf-8"))
    assert expected["revision"] == "010aa3acbc35ac8e183b72e45b82fcfaea6d870e"
    frozen = json.loads(expected["body"]["input"][0]["content"])
    assert [(e["path"], e["start_line"], e["end_line"]) for e in frozen["evidence"]] == [
        ("src/components/ProjectIndex.tsx", 28, 53),
        ("src/components/ProjectIndex.tsx", 1, 26),
    ]

    captured = []

    def capture(request):
        assert str(request.url) == URL + "/chat/completions" and request.method == "POST"
        captured.append(bytes(request.content))
        body = {"choices": [{"finish_reason": "stop", "message": {"content": '{"ok":true}'}}]}
        return httpx.Response(200, stream=httpx.ByteStream(json.dumps(body).encode()))

    providers.httpx = SimpleNamespace(
        **(
            vars(httpx)
            | {"Client": lambda **kw: httpx.Client(transport=httpx.MockTransport(capture), **kw)}
        )
    )
    provider = providers.OpenAICompatible(
        providers.ProviderSettings(
            _env_file=None,
            allow_source_sharing=True,
            chat_model=MODEL,
            model_base_url=URL,
            model_api_key=None,
        )
    )
    options = {
        "max_completion_tokens": MAX_COMPLETION_TOKENS,
        "reasoning_effort": REASONING_EFFORT,
    }
    provider.generate_json_schema(PROMPT, frozen, compact_schema(), **options)
    provider.generate_plain_completion(PROMPT, frozen, **options)
    provider.generate_plain_completion(PLAIN_PROMPT, frozen, **options)
    assert provider.generate_json_schema(
        SYNTHETIC_SYSTEM,
        {},
        SYNTHETIC_SCHEMA,
        max_completion_tokens=128,
        reasoning_effort=REASONING_EFFORT,
    ) == {"ok": True}
    strict, plain, corrected, synthetic = map(json.loads, captured)
    assert strict.pop("response_format")["json_schema"]["strict"]
    assert strict == plain
    assert corrected["messages"][0]["content"] == PLAIN_PROMPT
    corrected["messages"][0]["content"] = PROMPT
    assert corrected == plain
    assert json.loads(synthetic["messages"][1]["content"]) == {}
    assert sha256(captured[0]).hexdigest() == args.reviewed_hash.read_text("utf-8").strip()
    print(
        json.dumps(
            {
                name: {"bytes": len(item), "sha256": sha256(item).hexdigest()}
                for name, item in zip(
                    ("frozen_strict", "comparison_plain", "corrected_plain", "synthetic_strict"),
                    captured,
                    strict=True,
                )
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
