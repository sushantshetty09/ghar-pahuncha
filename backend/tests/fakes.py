"""A scripted Strands model: plays the LLM's part so tests run the real Agent loop offline."""

from __future__ import annotations

import json
from typing import Any

from strands.models.model import Model


class ScriptedModel(Model):
    """Calls get_trip_context, then get_group_context, then answers with `decision` through the
    structured-output tool. Records what the tools returned in .seen."""

    def __init__(self, decision: dict[str, Any] | None = None, raise_on_call: Exception | None = None):
        self.decision = decision or {"action": "wait", "reason": "Dense fog, only just past grace.", "message": ""}
        self.raise_on_call = raise_on_call
        self.seen: list[Any] = []
        self.config: dict[str, Any] = {"model_id": "scripted"}

    def update_config(self, **model_config):
        self.config.update(model_config)

    def get_config(self):
        return self.config

    async def structured_output(self, output_model, prompt, system_prompt=None, **kwargs):
        raise NotImplementedError
        yield  # pragma: no cover

    async def stream(self, messages, tool_specs=None, system_prompt=None, **kwargs):
        if self.raise_on_call:
            raise self.raise_on_call
        for message in messages:
            for block in message.get("content", []):
                if "toolResult" in block:
                    texts = [c.get("text") for c in block["toolResult"].get("content", []) if "text" in c]
                    if texts and block["toolResult"]["toolUseId"] not in [s[0] for s in self.seen]:
                        self.seen.append((block["toolResult"]["toolUseId"], json.loads(texts[0])))
        names = [spec["name"] for spec in tool_specs or []]
        output_tool = next(n for n in names if n not in ("get_trip_context", "get_group_context"))
        group_id = self.config.get("group_id", "")
        member_id = self.config.get("member_id", "")
        step = len(self.seen)
        if step == 0:
            call = ("get_trip_context", {"groupId": group_id, "memberId": member_id})
        elif step == 1:
            call = ("get_group_context", {"groupId": group_id})
        else:
            call = (output_tool, self.decision)
        tool_use_id = f"call-{step}"
        yield {"messageStart": {"role": "assistant"}}
        yield {"contentBlockStart": {"start": {"toolUse": {"name": call[0], "toolUseId": tool_use_id}}}}
        yield {"contentBlockDelta": {"delta": {"toolUse": {"input": json.dumps(call[1])}}}}
        yield {"contentBlockStop": {}}
        yield {"messageStop": {"stopReason": "tool_use"}}
