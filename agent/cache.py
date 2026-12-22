"""Cache complete assistant messages. Tools and approval decisions always run locally."""

import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile


def assistant_message(response):
    choice = response.choices[0] if response.choices else None
    if choice and choice.finish_reason == "content_filter":
        raise RuntimeError("The provider filtered the model response.")
    if not choice or choice.finish_reason not in {"tool_calls", "stop"}:
        return None

    message = choice.message
    result = {"role": "assistant", "content": message.content}
    if message.tool_calls:
        result["tool_calls"] = [
            {"id": call.id, "type": "function", "function": {
                "name": call.function.name, "arguments": call.function.arguments,
            }}
            for call in message.tool_calls
        ]
    elif choice.finish_reason != "stop" or not (message.content or "").strip():
        return None
    return result


def complete(client, directory, **request):
    """Use a canonical request key across runs, conditions and task IDs."""
    payload = json.dumps(request, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    key = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    path = directory / f"{key}.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        if client is None:
            raise RuntimeError(f"CACHE_ONLY=1: cache miss for model request {key}") from None

    message = assistant_message(client.chat.completions.create(**request))
    if message is not None:
        directory.mkdir(parents=True, exist_ok=True)
        # Readers must never see a partially written response.
        with NamedTemporaryFile("w", dir=directory, encoding="utf-8", delete=False) as stream:
            json.dump(message, stream, ensure_ascii=False)
        Path(stream.name).replace(path)
    return message
