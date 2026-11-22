
import os
import json
import httpx
from typing import AsyncGenerator, List, Any

from vanna.core.llm import LlmService
from vanna.core.llm.models import LlmRequest, LlmResponse, LlmStreamChunk, ToolCall


class OpeniaLlmService(LlmService):
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.base_url = "https://api.groq.com/openai/v1"
        self.model = "openai/gpt-oss-120b"

    # ── Training (deprecated — RAG handles this now) ─────────────────────────
    def train(self, question="", sql="", ddl="", documentation=""):
        """Deprecated — training now goes through the RAG layer via /api/vanna/train."""
        pass

    # ── Message builder ───────────────────────────────────────────────────────
    def _build_messages(self, request: LlmRequest) -> list:
        messages = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})

        for msg in request.messages:
            content = msg.content if isinstance(msg.content, str) else str(msg.content)

            if msg.role == "assistant":
                assistant_msg = {"role": "assistant", "content": content or None}
                if hasattr(msg, "tool_calls") and msg.tool_calls:
                    assistant_msg["tool_calls"] = [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.name,
                                "arguments": json.dumps(tc.arguments)
                            }
                        }
                        for tc in msg.tool_calls
                    ]
                messages.append(assistant_msg)

            elif msg.role == "tool":
                messages.append({
                    "role": "tool",
                    "content": content,
                    "tool_call_id": msg.tool_call_id if hasattr(msg, "tool_call_id") and msg.tool_call_id else "call_default"
                })
            else:
                messages.append({"role": msg.role, "content": content})

        return messages

    # ── Tool builder ──────────────────────────────────────────────────────────
    def _build_tools(self, tools) -> list:
        if not tools:
            return []
        result = []
        for tool in tools:
            name = getattr(tool, "name", None)
            print(f"TOOL NAME IS: {repr(name)}")
            if not name:
                continue
            result.append({
                "type": "function",
                "function": {
                    "name": name,
                    "description": getattr(tool, "description", "") or "",
                    "parameters": getattr(tool, "parameters", None) or {
                        "type": "object",
                        "properties": {}
                    }
                }
            })
        return result

    # ── Non-streaming request ─────────────────────────────────────────────────
    async def send_request(self, request: LlmRequest) -> LlmResponse:
        messages = self._build_messages(request)
        async with httpx.AsyncClient(timeout=120) as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": self.model,
                    "messages": messages,
                    "stream": False,
                    "tools": self._build_tools(request.tools) if request.tools else None
                }
            )
            data = response.json()
            choice = data["choices"][0]
            message = choice["message"]

            tool_calls = []
            if message.get("tool_calls"):
                for tc in message["tool_calls"]:
                    tool_calls.append(ToolCall(
                        id=tc["id"],
                        name=tc["function"]["name"],
                        arguments=json.loads(tc["function"]["arguments"])
                    ))

            return LlmResponse(
                content=message.get("content"),
                tool_calls=tool_calls if tool_calls else None,
                finish_reason=choice.get("finish_reason", "stop"),
                usage=data.get("usage", {})
            )

    # ── Streaming request ─────────────────────────────────────────────────────
    async def stream_request(
        self, request: LlmRequest
    ) -> AsyncGenerator[LlmStreamChunk, None]:
        messages = self._build_messages(request)
        accumulated_tool_calls = {}

        built_tools = self._build_tools(request.tools) if request.tools else None
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "tools": built_tools
        }
        print(f"=== FULL PAYLOAD ===")
        print(json.dumps(payload, indent=2))
        print(f"=== END PAYLOAD ===")

        async with httpx.AsyncClient(timeout=120) as client:
            async with client.stream(
                "POST",
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                },
                json=payload
            ) as response:
                print(f"=== HTTP STATUS: {response.status_code} ===")
                if response.status_code != 200:
                    error_body = await response.aread()
                    print(f"=== ERROR BODY: {error_body} ===")
                    return

                async for line in response.aiter_lines():
                    if line.startswith("data: ") and line != "data: [DONE]":
                        chunk = json.loads(line[6:])
                        if not chunk.get("choices"):
                            if chunk.get("error"):
                                print(f"=== GROQ STREAM ERROR: {chunk['error']} ===")
                            continue
                        choice = chunk["choices"][0]
                        delta = choice.get("delta", {})
                        finish_reason = choice.get("finish_reason")

                        if delta.get("content"):
                            yield LlmStreamChunk(content=delta["content"])

                        if delta.get("tool_calls"):
                            for tc in delta["tool_calls"]:
                                idx = tc["index"]
                                if idx not in accumulated_tool_calls:
                                    accumulated_tool_calls[idx] = {
                                        "id": tc.get("id", ""),
                                        "name": tc.get("function", {}).get("name", ""),
                                        "arguments": ""
                                    }
                                if tc.get("function", {}).get("name"):
                                    accumulated_tool_calls[idx]["name"] = tc["function"]["name"]
                                if tc.get("function", {}).get("arguments"):
                                    accumulated_tool_calls[idx]["arguments"] += tc["function"]["arguments"]

                        if finish_reason == "tool_calls" and accumulated_tool_calls:
                            tool_calls = []
                            for tc in accumulated_tool_calls.values():
                                try:
                                    args = json.loads(tc["arguments"])
                                except json.JSONDecodeError:
                                    args = {}
                                tool_calls.append(ToolCall(
                                    id=tc["id"],
                                    name=tc["name"],
                                    arguments=args
                                ))
                            yield LlmStreamChunk(
                                tool_calls=tool_calls,
                                finish_reason="tool_calls"
                            )
                        elif finish_reason:
                            yield LlmStreamChunk(finish_reason=finish_reason)

    # ── Validate tools ────────────────────────────────────────────────────────
    async def validate_tools(self, tools: List[Any]) -> List[str]:
        return []

