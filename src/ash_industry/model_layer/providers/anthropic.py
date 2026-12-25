"""[model_layer] Anthropic Messages 스트리밍을 프롬프트 캐싱과 함께 공통 스트림 이벤트로 바꾸는 프로바이더."""

import httpx
import anthropic
from typing import Any
from collections.abc import AsyncIterator

from ash_industry.model_layer.model_types import (
    ErrorEvent,
    ImageContent,
    LLMContext,
    ModelConfig,
    StopEvent,
    StreamEvent,
    StreamOptions,
    TextContent,
    TextDeltaEvent,
    ThinkingDeltaEvent,
    ToolCallDeltaEvent,
    Usage,
)
from ash_industry.model_layer.providers.provider_base import Provider


class AnthropicProvider(Provider):
    provider_name = "anthropic"

    def supports_thinking(self) -> bool:
        return True

    def supports_images(self) -> bool:
        return True

    async def stream(
        self,
        model: ModelConfig,
        context: LLMContext,
        options: StreamOptions | None = None,
    ) -> AsyncIterator[StreamEvent]:
        opts = options or StreamOptions()
        client = anthropic.AsyncAnthropic(
            api_key=model.api_key,
            timeout=model.timeout,
        )

        messages = _convert_messages(context)
        _inject_cache_breakpoint(messages)
        tools = [t.to_llm_schema() for t in context.tools] if context.tools else []

        # 설치된 SDK(anthropic 1.x)의 messages.stream 은 temperature 를 받지 않는다. 넘기면 호출마다 TypeError 다
        kwargs: dict[str, Any] = {
            "model": model.model,
            "max_tokens": model.max_tokens,
            "messages": messages,
        }
        system = _system_blocks(context)
        if system:
            kwargs["system"] = system
        if tools:
            kwargs["tools"] = tools
        if opts.enable_thinking:
            kwargs["thinking"] = {"type": "enabled", "budget_tokens": opts.thinking_budget}

        # 끊기기 전까지 본 사용량. message_start 가 입력을, message_delta 가 누적 출력을 준다
        seen = Usage()
        try:
            async with client.messages.stream(**kwargs) as stream_ctx:
                tool_buffers: dict[int, dict[str, Any]] = {}

                async for sdk_event in stream_ctx:
                    # SDK 이벤트 유니온을 클래스 이름으로 가른다. isinstance 로 좁히면 분기 조건이 바뀌어 Any 로 받는다
                    event: Any = sdk_event
                    event_type = type(event).__name__

                    if event_type == "RawMessageStartEvent":
                        started = getattr(event.message, "usage", None)
                        seen = Usage(
                            input=getattr(started, "input_tokens", 0) or 0,
                            cache_read=getattr(started, "cache_read_input_tokens", 0) or 0,
                            cache_write=getattr(started, "cache_creation_input_tokens", 0) or 0,
                        )
                    elif event_type == "RawMessageDeltaEvent":
                        seen = seen.model_copy(update={"output": getattr(event.usage, "output_tokens", 0) or 0})

                    elif event_type == "RawContentBlockStartEvent":
                        block = event.content_block
                        if hasattr(block, "type") and block.type == "tool_use":
                            tool_buffers[event.index] = {
                                "id": block.id,
                                "name": block.name,
                                "arguments": "",
                            }

                    elif event_type == "RawContentBlockDeltaEvent":
                        delta = event.delta
                        delta_type = type(delta).__name__

                        if delta_type == "TextDelta":
                            yield TextDeltaEvent(delta=delta.text)
                        elif delta_type == "ThinkingDelta":
                            yield ThinkingDeltaEvent(thinking=delta.thinking)
                        elif delta_type == "InputJSONDelta" and event.index in tool_buffers:
                            buf = tool_buffers[event.index]
                            buf["arguments"] += delta.partial_json
                            yield ToolCallDeltaEvent(
                                id=buf["id"],
                                name=buf["name"],
                                arguments_delta=delta.partial_json,
                            )

                    elif event_type == "RawMessageStopEvent":
                        pass

                final = await stream_ctx.get_final_message()
                usage = Usage(
                    input=final.usage.input_tokens,
                    output=final.usage.output_tokens,
                    cache_read=getattr(final.usage, "cache_read_input_tokens", 0) or 0,
                    cache_write=getattr(final.usage, "cache_creation_input_tokens", 0) or 0,
                )
                stop_map = {
                    "end_turn": "stop",
                    "max_tokens": "length",
                    "tool_use": "tool_use",
                    "stop_sequence": "stop",
                }
                reason = stop_map.get(str(final.stop_reason), "stop")
                yield StopEvent(reason=reason, usage=usage)

        except (anthropic.APIError, httpx.HTTPError) as exc:
            # 절전 복귀 직후 스트림이 끊기면(incomplete chunked read) SDK 오류가 아니라 전송 오류로 온다
            yield ErrorEvent(
                message=str(exc), code=str(getattr(exc, "status_code", None)), usage=seen,
                connection_lost=isinstance(exc, (anthropic.APIConnectionError, httpx.TransportError)),
            )


def _system_blocks(context: LLMContext) -> list[dict[str, Any]]:
    """고정 지시문은 캐시 지점을 둔 블록으로, 턴마다 바뀌는 덧붙임은 그 뒤 캐시 없는 블록으로.

    덧붙임을 한 문자열로 합치면 속생각이 바뀌는 턴마다 지시문과 도구 정의 캐시가 함께 깨진다.
    """
    blocks: list[dict[str, Any]] = []
    if context.system_prompt:
        blocks.append({"type": "text", "text": context.system_prompt, "cache_control": {"type": "ephemeral"}})
    if context.system_suffix:
        blocks.append({"type": "text", "text": context.system_suffix})
    return blocks


def _inject_cache_breakpoint(messages: list[dict[str, Any]]) -> None:
    """두 번째-마지막 메시지의 마지막 content block에 cache_control 삽입.

    이 지점까지의 히스토리를 캐시해서 매 턴마다 재전송 비용을 줄인다.
    메시지가 2개 미만이면(현재 user 입력만 있는 첫 턴) 캐시 불필요.
    """
    if len(messages) < 2:
        return
    target = messages[-2]
    content = target.get("content")
    if isinstance(content, list) and content:
        content[-1]["cache_control"] = {"type": "ephemeral"}
    elif isinstance(content, str):
        target["content"] = [{"type": "text", "text": content, "cache_control": {"type": "ephemeral"}}]


def _convert_messages(context: LLMContext) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for msg in context.messages:
        if msg.role == "user":
            content = msg.content if isinstance(msg.content, str) else _content_to_api(msg.content)
            result.append({"role": "user", "content": content})

        elif msg.role == "assistant":
            parts: list[dict[str, Any]] = []
            for block in msg.content:
                if block.type == "text":
                    parts.append({"type": "text", "text": block.text})
                elif block.type == "thinking":
                    parts.append({"type": "thinking", "thinking": block.thinking})
                elif block.type == "tool_call":
                    parts.append({
                        "type": "tool_use",
                        "id": block.id,
                        "name": block.name,
                        "input": block.arguments,
                    })
            result.append({"role": "assistant", "content": parts})

        elif msg.role == "tool_result":
            result.append({
                "role": "user",
                "content": [{
                    "type": "tool_result",
                    "tool_use_id": msg.tool_call_id,
                    # 도구가 돌려준 그림(검토 프레임)도 같이 간다. Anthropic 은 tool_result 안에 image 블록을 받는다
                    "content": _content_to_api(msg.content),
                    "is_error": msg.is_error,
                }],
            })

    return result


def _content_to_api(content: list[TextContent | ImageContent]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for block in content:
        if block.type == "text":
            result.append({"type": "text", "text": block.text})
        elif block.type == "image":
            result.append({
                "type": "image",
                "source": {"type": "base64", "media_type": block.mime_type, "data": block.data},
            })
    return result
