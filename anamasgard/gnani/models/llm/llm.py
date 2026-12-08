import json

from dify_plugin import OAICompatLargeLanguageModel
from dify_plugin.entities.model.message import (
    AssistantPromptMessage,
    PromptMessageFunction,
    TextPromptMessageContent,
)
from dify_plugin.errors.model import InvokeBadRequestError, InvokeServerUnavailableError

from provider.client import GnaniModel, post


class EvonModel(GnaniModel, OAICompatLargeLanguageModel):
    def _convert_prompt_message_to_dict(self, message, credentials=None):
        # Dify may replay text in parts, including an empty list for a tool call.
        if isinstance(message.content, list):
            if not all(
                isinstance(part, TextPromptMessageContent) for part in message.content
            ):
                raise InvokeBadRequestError("Evon accepts text messages only.")
            message = message.model_copy(
                update={"content": "".join(part.data for part in message.content)}
            )
        wire = super()._convert_prompt_message_to_dict(
            message, {"function_calling_type": "tool_call"}
        )
        if isinstance(message, AssistantPromptMessage) and isinstance(
            wire.get("content"), str
        ):
            visible = wire["content"]
            while visible.startswith("<think>"):
                _, closed, visible = visible.partition("</think>")
                visible = visible.lstrip("\n") if closed else ""
            wire["content"] = visible
        return wire

    def _invoke(
        self,
        model,
        credentials,
        prompt_messages,
        model_parameters,
        tools=None,
        stop=None,
        stream=True,
        user=None,
    ):
        opts = {"mode": "chat", "function_calling_type": "tool_call"}
        body = dict(model_parameters)
        response_format = body.pop("response_format", None)
        schema = body.pop("json_schema", None)
        if response_format:
            output = {"type": response_format}
            if response_format == "json_schema":
                try:
                    output["json_schema"] = (
                        json.loads(schema) if isinstance(schema, str) else schema
                    )
                    if not isinstance(output["json_schema"], dict) or not output[
                        "json_schema"
                    ].get("name"):
                        raise ValueError
                except (ValueError, TypeError):
                    raise InvokeBadRequestError(
                        "Supply a named JSON Schema for structured output."
                    ) from None
            body["response_format"] = output
        body.update(
            model=model,
            messages=[
                self._convert_prompt_message_to_dict(m, opts) for m in prompt_messages
            ],
            stream=stream,
        )
        if tools:
            body["tools"] = [
                PromptMessageFunction(function=t).model_dump() for t in tools
            ]
        if stop:
            body["stop"] = stop
        if user:
            body["user"] = user
        key = credentials.get("api_key")
        if stream:
            body["stream_options"] = {"include_usage": True}
            return self._stream(key, body, opts, prompt_messages, tools)
        with post(key, "/v1/chat/completions", json=body) as response:
            try:
                result = self._handle_generate_response(
                    model, opts, response, prompt_messages, tools
                )
                reasoning = response.json()["choices"][0]["message"].get("reasoning")
            except (ValueError, TypeError, KeyError, IndexError):
                raise InvokeServerUnavailableError(
                    "Gnani returned an invalid chat response."
                ) from None
            if reasoning:
                result.message.content = (
                    f"<think>\n{reasoning}\n</think>{result.message.content or ''}"
                )
            return result

    def _stream(self, key, body, opts, prompt_messages, tools):
        # Keep the key's concurrency slot until the stream finishes or is closed.
        with post(key, "/v1/chat/completions", json=body, stream=True) as response:
            response.encoding = "utf-8"
            yield from self._handle_generate_stream_response(
                body["model"], opts, response, prompt_messages, tools
            )
