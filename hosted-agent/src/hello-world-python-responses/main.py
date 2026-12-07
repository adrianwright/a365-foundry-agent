# Copyright (c) Microsoft. All rights reserved.

"""A minimal hosted Algebra 2 helper using the Responses protocol."""

import asyncio
import logging
import os

from azure.ai.projects import AIProjectClient
from azure.identity import DefaultAzureCredential
from optimizer_config import model_settings

from azure.ai.agentserver.responses import (
    CreateResponse,
    ResponseContext,
    ResponsesAgentServerHost,
    ResponsesServerOptions,
    TextResponse,
)
logger = logging.getLogger(__name__)

_endpoint = os.environ["FOUNDRY_PROJECT_ENDPOINT"]
_model_settings = model_settings()

_responses_client = AIProjectClient(
    endpoint=_endpoint, credential=DefaultAzureCredential()
).get_openai_client().responses

app = ResponsesAgentServerHost(
    options=ResponsesServerOptions(default_fetch_history_count=20),
)

_ROLE_MAP = {"output_text": "assistant", "input_text": "user"}

def _build_input(current_input: str, history: list) -> list[dict]:
    """Convert platform history + current message into Responses API input."""
    items = []
    for item in history:
        for content in item.get("content") or []:
            role = _ROLE_MAP.get(content.get("type"))
            text = content.get("text")
            if role and text:
                items.append({"role": role, "content": text})
    items.append({"role": "user", "content": current_input})
    return items


@app.response_handler
async def handler(
    request: CreateResponse,
    context: ResponseContext,
    _cancellation_signal: asyncio.Event,
):
    """Forward user input to the model with conversation history."""
    user_input = await context.get_input_text() or "Hello!"
    history = await context.get_history()
    input_items = _build_input(user_input, history)

    response = await asyncio.get_running_loop().run_in_executor(
        None,
        lambda: _responses_client.create(
            **_model_settings,
            input=input_items,
            store=False,
        ),
    )

    return TextResponse(context, request, text=response.output_text)


if __name__ == "__main__":
    app.run()
