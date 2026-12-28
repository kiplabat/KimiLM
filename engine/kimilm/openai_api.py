"""An OpenAI-compatible endpoint (2.57.0), on the developer endpoints' port and behind the same key:

  GET  /v1/models              what can be asked
  POST /v1/chat/completions    streaming or not

Two kinds of model are listed:
  - `kimilm`, or `kimilm/<harness>`: an agent. The conversation is a chat in KimiLM: the agent plans, uses its own
    tools, and asks in KimiLM's window before it changes something. A program that sends the whole conversation each
    time (as this API works) goes on in the same chat.
  - the id of a model on this computer: the model itself, with the caller's messages, tools and JSON schema. It is
    loaded when needed and shared with KimiLM's own work (runtime.lease).
Online models are not offered: they cost the person money, and what is sent to them is asked about in KimiLM."""
import asyncio
import base64
import hashlib
import json
import re
import time
import uuid
from collections import OrderedDict

from fastapi import Request
from fastapi.responses import JSONResponse, StreamingResponse

from .db import new_id, now
from .devtools import api_chat
from .llm import LLMContextFull, estimate_tokens

AGENT = "kimilm"
MAX_BODY = 40 * 2**20
QUIET = 10              # seconds without a word before a line that keeps the connection open is sent
IMAGES = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp", "image/gif": ".gif"}


class BadRequest(ValueError):
    def __init__(self, message, code="invalid_request_error", status=400):
        super().__init__(message)
        self.code, self.status = code, status


def text_of(content):
    if isinstance(content, list):
        return "\n".join(str(p.get("text") or "") for p in content if isinstance(p, dict) and p.get("type") == "text")
    return str(content or "")


def pictures_of(content):
    return [str((p.get("image_url") or {}).get("url") or "") for p in content
            if isinstance(p, dict) and p.get("type") == "image_url"] if isinstance(content, list) else []


def fingerprint(turns):
    """A conversation so far, as a key: who said what, without the spaces a program may have trimmed."""
    h = hashlib.sha256()
    for role, text in turns:
        h.update(f"{role}\0{' '.join(text.split())}\0".encode())
    return h.hexdigest()


class OpenAI:
    def __init__(self, app):
        self.app = app
        self.chats = OrderedDict()             # fingerprint of a conversation -> its chat

    # ---------------------------------------------------------------- what can be asked
    def models(self):
        made = int(self.app.started)
        rows = [{"id": AGENT, "object": "model", "created": made, "owned_by": "kimilm", "name": "KimiLM (agent)"}]
        rows += [{"id": f"{AGENT}/{h['id']}", "object": "model", "created": made, "owned_by": "kimilm",
                  "name": f"KimiLM: {h['name']}"} for h in self.app.harnesses.all()
                 if h.get("enabled") and not h.get("error")]
        rows += [{"id": m["id"], "object": "model", "created": made, "owned_by": "this-computer", "name": m["name"]}
                 for m in self.app.models.installed() if m.get("exists")]
        return {"object": "list", "data": rows}

    # ---------------------------------------------------------------- one request
    async def answer(self, request: Request):
        try:
            raw = await request.body()
            if len(raw) > MAX_BODY:
                raise BadRequest("The request is larger than 40 MB", status=413)
            try:
                data = json.loads(raw or b"{}")
            except json.JSONDecodeError:
                raise BadRequest("The body must be JSON") from None
            if not isinstance(data, dict):
                raise BadRequest("The body must be a JSON object")
            messages = data.get("messages")
            if not isinstance(messages, list) or not messages or not all(isinstance(m, dict) for m in messages):
                raise BadRequest("messages must be a list with at least one message")
            if int(data.get("n") or 1) != 1:
                raise BadRequest("n must be 1")
            model = str(data.get("model") or AGENT)
            if model == AGENT or model.startswith(AGENT + "/"):
                source = self.agent(model, data, messages)
            else:
                source = self.model(model, data, messages)
            first = await self._first(source)              # a request that cannot be served is an error, not a stream
        except BadRequest as exc:
            return self.error(str(exc), exc.code, exc.status)
        except (TypeError, ValueError) as exc:
            return self.error(str(exc))
        if data.get("stream"):
            usage = bool((data.get("stream_options") or {}).get("include_usage"))
            return StreamingResponse(self.stream(model, first, source, usage), media_type="text/event-stream",
                                     headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
        return await self.whole(request, model, first, source)

    @staticmethod
    def error(message, code="invalid_request_error", status=400):
        return JSONResponse({"error": {"message": message[:600], "type": code, "code": code}}, status)

    @staticmethod
    async def _first(source):
        """The first thing the source says. A source checks the request before it says ('ready', None)."""
        try:
            return await source.__anext__()
        except StopAsyncIteration:
            raise BadRequest("Nothing was answered", "server_error", 500) from None

    # ---------------------------------------------------------------- the two ways to send an answer
    async def stream(self, model, first, source, usage):
        ident, made = "chatcmpl-" + uuid.uuid4().hex[:24], int(time.time())

        def chunk(delta, finish=None, **more):
            return "data: " + json.dumps({"id": ident, "object": "chat.completion.chunk", "created": made, "model": model,
                                          "choices": [{"index": 0, "delta": delta, "finish_reason": finish}], **more},
                                         ensure_ascii=False) + "\n\n"
        pending = None
        try:
            yield chunk({"role": "assistant", "content": ""})
            while True:
                pending = pending or asyncio.ensure_future(source.__anext__())
                done, _ = await asyncio.wait({pending}, timeout=QUIET)
                if not done:
                    yield ": working\n\n"                 # a model loads, an agent uses a tool: still here
                    continue
                task, pending = pending, None
                try:
                    kind, value = task.result()
                except StopAsyncIteration:
                    break
                if kind == "token" and value:
                    yield chunk({"content": value})
                elif kind == "reasoning" and value:
                    yield chunk({"reasoning_content": value})
                elif kind == "end":
                    calls = value.get("tool_calls") or []
                    if calls:
                        yield chunk({"tool_calls": [{"index": i, **c} for i, c in enumerate(calls)]})
                    yield chunk({}, "tool_calls" if calls else value.get("finish_reason") or "stop")
                    if usage:
                        yield "data: " + json.dumps({"id": ident, "object": "chat.completion.chunk", "created": made,
                                                     "model": model, "choices": [], "usage": value.get("usage") or {}}) + "\n\n"
            yield "data: [DONE]\n\n"
        except Exception as exc:                          # noqa: BLE001 — the answer has begun: the error goes in the stream
            yield "data: " + json.dumps({"error": {"message": str(exc)[:600], "type": "server_error"}}) + "\n\n"
        finally:
            if pending:
                pending.cancel()
                await asyncio.gather(pending, return_exceptions=True)
            await source.aclose()                         # the caller went away: the model or the agent stops

    async def whole(self, request, model, first, source):
        async def collect():
            text, thought, end = [], [], {}
            async for kind, value in source:
                if kind == "token":
                    text.append(value)
                elif kind == "reasoning":
                    thought.append(value)
                elif kind == "end":
                    end = value
            return "".join(text), "".join(thought), end
        task = asyncio.ensure_future(collect())
        try:
            while not (await asyncio.wait({task}, timeout=2))[0]:
                if await request.is_disconnected():       # nobody waits for it any more: do not write on for hours
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
                    return JSONResponse({"error": {"message": "the caller went away", "type": "cancelled"}}, 499)
            text, thought, end = task.result()
        except LLMContextFull as exc:
            return self.error(str(exc), "context_length_exceeded")
        except Exception as exc:                          # noqa: BLE001
            return self.error(f"{type(exc).__name__}: {exc}", "server_error", 500)
        finally:
            if task.done():
                await source.aclose()
        message = {"role": "assistant", "content": text or None if end.get("tool_calls") else text}
        if thought:
            message["reasoning_content"] = thought
        if end.get("tool_calls"):
            message["tool_calls"] = end["tool_calls"]
        return {"id": "chatcmpl-" + uuid.uuid4().hex[:24], "object": "chat.completion", "created": int(time.time()),
                "model": model, "usage": end.get("usage") or {}, "choices": [{
                    "index": 0, "message": message,
                    "finish_reason": "tool_calls" if end.get("tool_calls") else end.get("finish_reason") or "stop"}]}

    # ---------------------------------------------------------------- a model on this computer
    async def model(self, model_id, data, messages):
        app = self.app
        if str(model_id).startswith("cloud:"):
            raise BadRequest("Online models are not offered here: ask their provider", "model_not_found", 404)
        row = app.db.get("models", model_id)
        if not row:
            raise BadRequest(f"No model {model_id!r}; GET /v1/models lists them", "model_not_found", 404)
        if any(pictures_of(m.get("content")) for m in messages) and not (row.get("settings") or {}).get("mmproj"):
            raise BadRequest("This model cannot see pictures")
        fmt = data.get("response_format") or {}
        schema = (fmt.get("json_schema") or {}).get("schema") if fmt.get("type") == "json_schema" else \
            {"type": "object"} if fmt.get("type") == "json_object" else None
        tools = data.get("tools") if data.get("tool_choice") != "none" else None
        wanted = int(data.get("max_completion_tokens") or data.get("max_tokens") or 2048)
        size = estimate_tokens(json.dumps(messages, ensure_ascii=False) if not any(
            pictures_of(m.get("content")) for m in messages) else "\n".join(text_of(m.get("content")) for m in messages) + " " * 8000)
        size += estimate_tokens(json.dumps(tools)) if tools else 0
        top = app.runtime.ceiling(model_id)
        if size > top:
            raise BadRequest(f"The conversation is about {size:,} tokens and this model is set to at most {top:,}",
                             "context_length_exceeded")
        stop = data.get("stop")
        temperature = data.get("temperature")
        yield "ready", None
        async with app.runtime.lease(model_id, overrides=app.runtime.fit(model_id, size + wanted + 256, 1)) as server:
            body = app.llm._body(app.llm._local(messages), tools=tools, schema=schema, max_tokens=max(1, wanted),
                                 temperature=0.7 if temperature is None else float(temperature), stream=True,
                                 thinking=str(data.get("reasoning_effort") or "none") not in ("none", "minimal"),
                                 tool_choice=data.get("tool_choice"), stop=[stop] if isinstance(stop, str) else stop,
                                 parallel_tools=data.get("parallel_tool_calls") is not False)
            for key in ("top_p", "seed", "presence_penalty", "frequency_penalty"):
                if data.get(key) is not None:
                    body[key] = data[key]
            async for kind, value in app.llm._events(server, body, purpose="api"):
                if kind != "end":
                    yield kind, value
                    continue
                calls = [{"id": c["id"], "type": "function", "function": {
                    "name": c["name"], "arguments": json.dumps(c["arguments"], ensure_ascii=False)
                    if "_unparsed" not in c["arguments"] else str(c["arguments"]["_unparsed"])}}
                    for c in value.get("tool_calls") or []]
                yield "end", {"tool_calls": calls, "finish_reason": value.get("finish_reason"),
                              "usage": value.get("usage") or {}}

    # ---------------------------------------------------------------- an agent
    def chat_for(self, harness, turns):
        """The chat this conversation is in: the one it was left in, else a new one that holds what was said."""
        known = self.chats.get(f"{harness}:{fingerprint(turns)}")
        if known and self.app.db.get("chats", known) and not self.app.jobs.running_for_chat(known):
            return known
        chat = api_chat(self.app, harness=harness or None)
        for role, text in turns:
            self.app.db.insert("messages", {"id": new_id("msg_"), "chat_id": chat["id"], "role": role, "content": text,
                                            "meta": {}, "created": now()})
        return chat["id"]

    def remember(self, harness, turns, chat_id):
        self.chats[f"{harness}:{fingerprint(turns)}"] = chat_id
        while len(self.chats) > 300:
            self.chats.popitem(last=False)

    def keep_pictures(self, chat_id, urls):
        out = []
        for i, url in enumerate(urls[:8]):
            m = re.match(r"data:(image/[\w.+-]+);base64,(.+)$", url, re.S)
            if not m or m.group(1) not in IMAGES:
                raise BadRequest("Pictures must be sent as data: addresses (PNG, JPEG, WebP or GIF)")
            path = self.app.workspace(chat_id) / f"picture-{uuid.uuid4().hex[:8]}-{i + 1}{IMAGES[m.group(1)]}"
            try:
                path.write_bytes(base64.b64decode(m.group(2), validate=False))
            except ValueError:
                raise BadRequest("A picture could not be decoded") from None
            out.append({"path": str(path), "name": path.name})
        return out

    async def agent(self, model, data, messages):
        app = self.app
        harness = model.partition("/")[2]
        if harness and not app.harnesses.get(harness):
            raise BadRequest(f"No harness {harness!r}; GET /v1/models lists them", "model_not_found", 404)
        if data.get("tools"):
            raise BadRequest("An agent of KimiLM uses its own tools. To use yours, choose a model by its id")
        system = "\n\n".join(text_of(m.get("content")) for m in messages if m.get("role") in ("system", "developer")).strip()
        talk = [m for m in messages if m.get("role") in ("user", "assistant")]
        if not talk or talk[-1]["role"] != "user":
            raise BadRequest("The last message must be the user's")
        earlier = [(m["role"], text_of(m.get("content"))) for m in talk[:-1]]
        asked = text_of(talk[-1].get("content"))
        urls = pictures_of(talk[-1].get("content"))
        if not asked.strip() and not urls:
            raise BadRequest("The last message is empty")
        chat_id = self.chat_for(harness, earlier)
        files = self.keep_pictures(chat_id, urls)
        text = asked if not system or earlier else f"(Instructions from the program that asks: {system[:6000]})\n\n{asked}"
        queue = asyncio.Queue()
        app.bus.subscribers.add(queue)
        job = None
        try:
            job = app.start_turn(chat_id, text, files)
            yield "ready", None
            said = ""
            while True:
                event = await queue.get()
                if event.get("kind") == "job" and event.get("id") == job["id"] and event.get("status") in (
                        "failed", "cancelled"):
                    raise RuntimeError(event.get("error") or "The agent was stopped")
                if event.get("kind") != "chat" or event.get("chat_id") != chat_id:
                    continue
                if event.get("type") == "token":
                    said += event.get("text") or ""
                    yield "token", event.get("text") or ""
                elif event.get("type") == "reasoning":
                    yield "reasoning", event.get("text") or ""
                elif event.get("type") == "assistant_end":
                    meta, content = event.get("meta") or {}, event.get("content") or ""
                    if meta.get("error"):
                        raise RuntimeError(str(meta["error"]))
                    if not said.strip():
                        yield "token", content
                    elif content.startswith(said.strip()) and len(content) > len(said.strip()):
                        yield "token", content[len(said.strip()):]
                    self.remember(harness, [*earlier, ("user", asked), ("assistant", content)], chat_id)
                    stats = meta.get("stats") or {}
                    read, wrote = int(stats.get("prompt_tokens") or 0), int(stats.get("output_tokens") or 0)
                    for _ in range(50):                   # the chat is free again before the caller may go on in it
                        if job["id"] not in app.jobs.tasks:
                            break
                        await asyncio.sleep(0.1)
                    job = None
                    yield "end", {"finish_reason": "stop", "usage": {
                        "prompt_tokens": read, "completion_tokens": wrote, "total_tokens": read + wrote}}
                    return
        finally:
            app.bus.subscribers.discard(queue)
            if job and job["id"] in app.jobs.tasks:       # the caller went away before the agent was done
                app.jobs.cancel(job["id"])
