from __future__ import annotations

import json

import translator_helper as helper


class FakeResponse:
    def __init__(self, lines):
        self.lines = lines

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def __iter__(self):
        for chunk in self.lines:
            yield from chunk.splitlines(keepends=True)


def event(payload) -> bytes:
    return ("data: " + json.dumps(payload, ensure_ascii=False) + "\n\n").encode("utf-8")


captured = {}
lines = [
    b": keep-alive\n\n",
    event({"choices": [{"delta": {"reasoning_content": "内部思考不应显示"}}]}),
    event({"choices": [{"delta": {"content": "你好"}}]}),
    event({"choices": [{"delta": {"content": [{"text": "，"}, {"text": "世界"}]}}]}),
    event({"usage": {"total_tokens": 20}}),
    b"data: [DONE]\n\n",
    event({"choices": [{"delta": {"content": "不应出现"}}]}),
]
original_urlopen = helper.urllib.request.urlopen


def fake_urlopen(request, timeout):
    captured["body"] = json.loads(request.data.decode("utf-8"))
    captured["accept"] = request.headers.get("Accept")
    captured["timeout"] = timeout
    return FakeResponse(lines)


try:
    helper.urllib.request.urlopen = fake_urlopen
    deltas = []
    translated = helper.translate_text(
        "Hello, world",
        {
            "endpoint": "https://example.invalid/v1/chat/completions",
            "model": "kimi-k3",
            "apiKey": "offline-test-key",
        },
        on_delta=deltas.append,
    )
finally:
    helper.urllib.request.urlopen = original_urlopen

checks = {
    "请求启用流式输出": captured["body"].get("stream") is True,
    "请求使用提速模型": captured["body"].get("model") == "kimi-k3",
    "保持低推理强度": captured["body"].get("reasoning_effort") == "low",
    "声明接收 SSE": captured["accept"] == "text/event-stream",
    "忽略推理内容": deltas == ["你好", "，世界"],
    "增量原样推送": "".join(deltas) == "你好，世界",
    "最终译文完整": translated == "你好，世界",
    "DONE 后内容被忽略": "不应出现" not in translated,
}
failed = [name for name, passed in checks.items() if not passed]
print(json.dumps({"passed": [name for name, passed in checks.items() if passed], "failures": failed}, ensure_ascii=False, indent=2))
if failed:
    raise SystemExit(1)