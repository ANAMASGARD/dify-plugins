import json
from contextlib import contextmanager

import requests
from dify_plugin.entities.model.message import AssistantPromptMessage, UserPromptMessage

from models.llm import llm


def test_history_only_removes_assistant_reasoning():
    model = llm.EvonModel([])
    options = {"function_calling_type": "tool_call"}
    user = UserPromptMessage(content="<think>an example</think>")
    assistant = AssistantPromptMessage(
        content="<think>old\nreasoning</think>\n\nVisible <think>example</think>"
    )
    assert (
        model._convert_prompt_message_to_dict(user, options)["content"] == user.content
    )
    assert (
        model._convert_prompt_message_to_dict(assistant, options)["content"]
        == "Visible <think>example</think>"
    )
    assert assistant.content.startswith("<think>old")
    assert (
        model._convert_prompt_message_to_dict(
            AssistantPromptMessage(content="<think>interrupted"), options
        )["content"]
        == ""
    )


def test_blocking_tools_reasoning_usage_and_schema(monkeypatch):
    sent = []

    @contextmanager
    def post(key, path, **kwargs):
        sent.append(kwargs["json"])
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps(
            {
                "id": "c",
                "model": "evon-v3.5",
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": None,
                            "reasoning": "checking",
                            "tool_calls": [
                                {
                                    "id": "a",
                                    "type": "function",
                                    "function": {"name": "lookup", "arguments": "{}"},
                                }
                            ],
                        },
                    }
                ],
                "usage": {
                    "prompt_tokens": 11,
                    "completion_tokens": 5,
                    "total_tokens": 16,
                },
            }
        ).encode()
        yield response

    monkeypatch.setattr(llm, "post", post)
    params = {
        "response_format": "json_schema",
        "json_schema": json.dumps({"name": "answer", "schema": {"type": "object"}}),
    }
    result = llm.EvonModel([])._invoke(
        "evon-v3.5",
        {"api_key": "example"},
        [UserPromptMessage(content="hello")],
        params,
        stream=False,
    )
    assert sent[0]["response_format"]["json_schema"]["name"] == "answer"
    assert isinstance(params["json_schema"], str)
    assert result.message.tool_calls[0].id == "a"
    assert "<think>" in result.message.content and "checking" in result.message.content
    assert (
        result.usage.prompt_tokens,
        result.usage.completion_tokens,
        result.usage.total_tokens,
    ) == (11, 5, 16)


def test_streamed_reasoning_usage_and_early_close(monkeypatch):
    from unittest.mock import MagicMock

    closed = []

    @contextmanager
    def post(key, path, **kwargs):
        assert kwargs["json"]["stream_options"] == {"include_usage": True}
        records = [
            {"choices": [{"delta": {"reasoning": "computing"}}]},
            {"choices": [{"delta": {"content": "42"}}]},
            {"choices": [{"delta": {}, "finish_reason": "stop"}]},
            {
                "choices": [],
                "usage": {
                    "prompt_tokens": 6,
                    "completion_tokens": 4,
                    "total_tokens": 10,
                },
            },
        ]
        response = MagicMock()
        response.headers = {"Content-Type": "text/event-stream"}
        response.iter_content.return_value = [
            ("data: " + json.dumps(record) + "\n\n").encode() for record in records
        ] + [b"data: [DONE]\n\n"]
        try:
            yield response
        finally:
            closed.append(True)

    monkeypatch.setattr(llm, "post", post)

    def invoke():
        return llm.EvonModel([])._invoke(
            "evon-v3.5",
            {"api_key": "example"},
            [UserPromptMessage(content="6 times 7?")],
            {},
            stream=True,
        )

    chunks = list(invoke())
    content = "".join(c.delta.message.content for c in chunks)
    assert content.count("<think>") == content.count("</think>") == 1
    assert content.split("</think>")[-1].strip() == "42"
    assert chunks[-1].delta.finish_reason == "stop"
    assert chunks[-1].delta.usage.total_tokens == 10
    stream = invoke()
    next(stream)
    stream.close()
    assert closed == [True, True]


def test_dify_tool_history_and_text_parts():
    from dify_plugin.entities.model.message import TextPromptMessageContent

    model = llm.EvonModel([])
    call = AssistantPromptMessage.ToolCall(
        id="lookup-1",
        type="function",
        function=AssistantPromptMessage.ToolCall.ToolCallFunction(
            name="lookup", arguments="{}"
        ),
    )
    wire = model._convert_prompt_message_to_dict(
        AssistantPromptMessage(content=[], tool_calls=[call]), {}
    )
    assert wire["content"] == "" and wire["tool_calls"][0]["id"] == "lookup-1"
    parts = [
        TextPromptMessageContent(data=part)
        for part in ("<think>old", " thought</think>\nanswer")
    ]
    assert (
        model._convert_prompt_message_to_dict(
            AssistantPromptMessage(content=parts), {}
        )["content"]
        == "answer"
    )
