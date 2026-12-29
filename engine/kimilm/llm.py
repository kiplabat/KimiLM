"""Talking to the local llama-server (OpenAI-compatible API): streaming replies, native tool calls, JSON-schema
answers (grammar-constrained, so always valid), reasoning ('thinking') split from the answer, and timings.

Every local call is streamed, also the ones that return one object (2.5.0). A call that is not streamed sends
nothing until the whole answer exists, so a slow computer looked exactly like a stuck one and the call died with
a read timeout. Streaming lets a watchdog tell them apart:
  - first-token limit: how long the model may read the prompt before its first token. It grows with the size of
    the prompt and uses the reading speed measured on this server.
  - stall limit: the longest silence allowed between two tokens once it writes.
A call that breaks either limit raises LLMTimeout; a server that cannot be reached raises LLMUnreachable; a prompt
that does not fit raises LLMContextFull. The caller (runner.Turn) restarts the model and tries again.

Before a local call, LLM.prepare gives a freshly loaded model its prompt snapshot back (snapshots.py, 2.6.0): the
system prompt and tool list are read from a file in about a second instead of being read again by the model."""
import asyncio
import contextlib
import json
import time

import httpx
from jsonschema import ValidationError, validate

from .loops import Babble


class LLMError(RuntimeError):
    pass


class LLMTimeout(LLMError):
    """The model sent nothing for too long (stage: 'first' = before its first token, 'stall' = between tokens)."""
    def __init__(self, message, stage="stall"):
        super().__init__(message)
        self.stage = stage


class LLMUnreachable(LLMError):
    """The model server closed the connection or cannot be reached (it crashed or was stopped)."""


class LLMContextFull(LLMError):
    """The prompt is larger than the context the model was loaded with."""


def is_recoverable(exc):
    """Errors that a restart of the model server can fix."""
    return isinstance(exc, (LLMTimeout, LLMUnreachable))


class LLM:
    """Calls go to the model server leased by the current task (see Runtime.lease), so several agents can use
    different models at the same time. Pass server= to choose one explicitly. An online model's lease (cloud.py)
    answers through its own adapter with the same results."""
    def __init__(self, runtime):
        self.runtime = runtime

    def _pick(self, server):
        server = server or self.runtime.active()
        if server is None:
            raise LLMError("No model is loaded")
        return server

    def _server(self, server):
        server = self._pick(server)
        return server.base_url, server.headers

    @staticmethod
    def _local(messages):
        """Engine-only keys ('_native' state of online models, '_id'…) never go to llama-server."""
        return [{k: v for k, v in m.items() if not k.startswith("_")} for m in messages]

    def _body(self, messages, *, tools=None, schema=None, max_tokens=1024, temperature=0.4, thinking=False,
              stream=False, tool_choice=None, stop=None, think_tokens=None, parallel_tools=False):
        body = {"messages": messages, "max_tokens": max_tokens, "temperature": temperature, "stream": stream,
                "cache_prompt": True, "chat_template_kwargs": {"enable_thinking": bool(thinking)}}
        if thinking and think_tokens is not None:
            # 2.49.0: thinking has a budget of its own (llama-server reads it per request since b9982: when it is
            # used up the thinking is closed and the answer starts). An older build ignores the field, and the
            # caller then cuts thinking that runs far over (Turn.stream_text).
            body["reasoning_budget_tokens"] = int(think_tokens)
        if stream:
            body["stream_options"] = {"include_usage": True}
        if tools:
            body["tools"] = tools
            if parallel_tools:
                # 2.49.0: a reply may hold several tool calls (llama-server allows one unless asked; models whose
                # template cannot do it are not affected). Three look-ups are then one reply, not three.
                body["parallel_tool_calls"] = True
            if tool_choice:
                body["tool_choice"] = tool_choice
        if schema is not None:
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": "answer", "schema": schema,
                                                                              "strict": True}}
        if stop:
            body["stop"] = stop
        return body

    # ------------------------------------------------------------------ the watchdog's limits
    def limits(self, server, body):
        """(seconds before the first token, seconds of silence between tokens) for this call."""
        setting = self.runtime.db.setting
        stall = float(setting("stall_timeout_seconds", 180) or 180)
        fixed = float(setting("first_token_timeout_seconds", 0) or 0)
        if fixed > 0:
            return fixed, stall
        tokens = len(json.dumps(body, ensure_ascii=False)) / 3.6
        # half the reading speed measured on this server (or its benchmark); with no measurement at all,
        # assume a slow laptop CPU
        reads = max(1.0, float(getattr(server, "read_tps", 0) or 0) * 0.5) if getattr(server, "read_tps", 0) else 2.0
        queue = max(1, int(getattr(server, "users", 1) or 1))       # other replies may be ahead on this server
        return min(3600.0, (120.0 + tokens / reads) * queue), stall

    @staticmethod
    def _learn(server, timings):
        """Remember how fast this server reads and writes (used by the watchdog and the forecaster)."""
        for key, attr in (("prompt_per_second", "read_tps"), ("predicted_per_second", "write_tps")):
            value = float(timings.get(key) or 0)
            n = int(timings.get("prompt_n" if attr == "read_tps" else "predicted_n") or 0)
            if value > 0 and n >= 8:                     # a handful of tokens says nothing about speed
                old = float(getattr(server, attr, 0) or 0)
                setattr(server, attr, value if not old else old * 0.6 + value * 0.4)

    # ------------------------------------------------------------------ prompt snapshots (snapshots.py)
    async def _slot(self, server, action, name, slot=0):
        """Save or restore a reply slot of the server (llama-server POST /slots/<n>?action=…). Returns the reply
        or None."""
        try:
            async with httpx.AsyncClient(timeout=120, trust_env=False) as http:
                r = await http.post(f"{server.base_url}/slots/{int(slot)}?action={action}", json={"filename": name},
                                    headers=server.headers)
            return r.json() if r.status_code == 200 else None
        except (httpx.HTTPError, ValueError):
            return None

    async def prepare(self, server, messages, tools, on_status=None):
        """Make sure the model does not read this request's system prompt and tool list if it ever read them
        before: restore their snapshot into a freshly loaded model, or read them once now and save one."""
        snap = getattr(self.runtime, "snapshots", None)
        if snap is None or not snap.usable(server):
            return
        # 2.51.0: a model with several reply slots keeps snapshots too. The lease works on a slot of its own
        # (Runtime.slot_for; the request carries id_slot), and the saved state is restored into that slot. A
        # lease without a slot of its own (every slot taken) goes without, as every multi-slot model did before.
        slot_for = getattr(self.runtime, "slot_for", None)
        slot = slot_for(server) if slot_for else None
        if int(getattr(server, "n_slots", 0) or server.plan.get("parallel") or 1) > 1 and slot is None:
            return
        slot = int(slot or 0)
        model = self.runtime.db.get("models", server.model_id) or {}
        name, tokens = snap.key(server, model, messages, tools)
        if not name or (slot, name) in server.warm:
            return
        server.warm = {w for w in server.warm if not (isinstance(w, tuple) and w[0] == slot)}   # the slot holds one
        server.warm.add((slot, name))
        path = server.slot_dir / name
        if path.exists():
            if slot in getattr(server, "served_slots", ()):
                # A restore overwrites what the slot holds. One tiny unrelated request first makes llama-server
                # move the slot's current prompt into its in-memory cache, so that prompt is not lost
                # (checked on b12207: without this the other prompt was read again in full).
                try:
                    async for _ in self._events(server, self._body(
                            [{"role": "system", "content": "-"}, {"role": "user", "content": "."}],
                            max_tokens=1, temperature=0.0, stream=True), purpose="snapshot"):
                        pass
                except LLMError:
                    pass
            out = await self._slot(server, "restore", name, slot)
            if out and int(out.get("n_restored") or 0) > 0:
                snap.touch(path)
                snap.stats["restored"] += 1
                snap.stats["tokens_restored"] += int(out["n_restored"])
                server.snapshot = {"tokens": int(out["n_restored"]), "restored": True}
                return
            try:
                path.unlink()                      # made by another build or damaged: make a new one
            except OSError:
                pass
        if on_status:
            on_status("Reading the instructions and tools once; they are saved, so this is not repeated…")
        body = self._body(self._local([messages[0], {"role": "user", "content": "."}]), tools=tools, max_tokens=1,
                          temperature=0.0, stream=True)
        began = time.monotonic()
        try:
            async for _ in self._events(server, body, purpose="snapshot"):
                pass
        except LLMError:
            return                                 # the real call follows and reports any real problem
        finally:
            # 2.50.0: the reply that waited for this says so (Turn._count: "instructions" in its time account)
            server.prep_seconds = float(getattr(server, "prep_seconds", 0) or 0) + time.monotonic() - began
            server.prep_tokens = int(getattr(server, "prep_tokens", 0) or 0) + int(tokens)
        out = await self._slot(server, "save", name, slot)
        if out and int(out.get("n_saved") or 0) > 0:
            snap.stats["saved"] += 1
            server.snapshot = {"tokens": int(out["n_saved"]), "restored": False}
            snap.prune()
        else:
            server.no_snapshots = True             # this model or build cannot save its state: stop trying

    async def _events(self, server, body, purpose=None):
        """Stream one local call (see _stream) and count it: usage statistics (meter.py) when it ends or fails,
        and what the model is doing right now for Performance (telemetry.py): reading, then writing, token by
        token (2.27.0)."""
        meter = getattr(self.runtime, "meter", None)
        tele = getattr(self.runtime, "telemetry", None)
        ctx = {**(meter.context() if meter else {}), **({"purpose": purpose} if purpose else {})}
        call = tele.call_started(server, ctx) if tele else None
        # 2.60.0: the call's row in the statistics, so that the energy it took can be written beside its tokens
        kept = lambda row: tele.energy.call_row(call, row) if row and call is not None and tele.energy else None  # noqa: E731
        t0 = time.monotonic()
        ended = failed = False
        # 2.55.0: a call under no lease on a model whose replies share one pool is counted for as long as it lasts
        walk_in = getattr(self.runtime, "walk_in", None)
        counted = contextlib.ExitStack()
        if walk_in is not None:
            counted.enter_context(walk_in(server))
        slot_for = getattr(self.runtime, "slot_for", None)
        slot = slot_for(server) if slot_for else None
        if slot is not None and "id_slot" not in body:
            body = {**body, "id_slot": int(slot)}           # this lease's own reply slot (2.51.0)
        try:
            async for kind, value in self._stream(server, body):
                if kind == "end":
                    ended = True
                    if hasattr(server, "served_slots"):
                        server.served_slots.add(int(slot or 0))  # the slot holds a prompt worth keeping
                    if meter:
                        kept(meter.record_local(server, value.get("timings"), time.monotonic() - t0, purpose=purpose))
                elif call is not None:
                    tele.call_token(call)
                yield kind, value
        except LLMError as exc:
            failed = True
            if meter:
                kept(meter.record_local(server, {}, time.monotonic() - t0,
                                        status="timeout" if isinstance(exc, LLMTimeout) else "failed", error=exc,
                                        purpose=purpose))
            raise
        finally:
            counted.close()
            if not ended and not failed and meter:          # stopped by the user, or the caller went away
                kept(meter.record_local(server, {}, time.monotonic() - t0, status="stopped", purpose=purpose))
            if call is not None:
                tele.call_ended(call)

    async def _stream(self, server, body):
        """Stream one local call. Yields ('reasoning', text), ('token', text) and finally ('end', {...})."""
        first, stall = self.limits(server, body)
        calls = {}
        timings, usage, finish = {}, {}, None
        content, reasoning = [], []
        started = False
        # 2.55.0: on a model whose replies share one pool of context, the model server would let this reply fill
        # the whole pool, and when replies together outgrow it every one of them fails. The room this lease
        # booked is therefore kept here: the server says how large the prompt is before it reads it
        # (return_progress), and a reply stops where its room ends, as it did at the end of a context of its own.
        limit_for = getattr(self.runtime, "limit_for", None)
        room = limit_for(server) if limit_for else None
        if room and body.get("stream"):
            body = {**body, "return_progress": True}
        prompt_tokens, written = 0, 0
        began = time.monotonic()
        # 2.64.0: a reply that only repeats itself is ended where it is noticed (loops.py): its text, its thinking and the
        # arguments of its tool calls, each on its own
        ears = {k: Babble(strict=k == "calls" or bool(body.get("response_format"))) for k in ("text", "thought", "calls")}
        round_and_round = ""
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(None, connect=10), trust_env=False) as http:
                request = http.build_request("POST", server.base_url + "/v1/chat/completions", json=body,
                                             headers=server.headers)
                try:        # llama-server answers (even with its headers) only once it has read the prompt
                    r = await asyncio.wait_for(http.send(request, stream=True), first)
                except asyncio.TimeoutError:
                    raise LLMTimeout(f"the model did not start answering within {first:.0f} seconds",
                                     "first") from None
                try:
                    if r.status_code != 200:
                        text = (await r.aread()).decode("utf-8", errors="replace")
                        low = text.lower()
                        if r.status_code in (400, 413) and "context" in low and (
                                "exceed" in low or "too long" in low or "too large" in low or "available" in low):
                            raise LLMContextFull(f"the prompt does not fit the model's context: {text[:200]}")
                        if r.status_code == 500 and "context size has been exceeded" in low:
                            # a shared pool that filled up after all (2.55.0): the same remedy, more room or less text
                            raise LLMContextFull(f"the model's shared context is full: {text[:200]}")
                        raise LLMError(f"model server HTTP {r.status_code}: {text[:300]}")
                    if "text/event-stream" not in r.headers.get("content-type", ""):
                        # a server that answers in one piece: read it whole (still under the first-token limit)
                        try:
                            raw = await asyncio.wait_for(r.aread(), first)
                        except asyncio.TimeoutError:
                            raise LLMTimeout(f"the model sent nothing for {first:.0f} seconds", "first") from None
                        data = json.loads(raw.decode("utf-8", errors="replace") or "{}")
                        choice = (data.get("choices") or [{}])[0]
                        msg = choice.get("message") or {}
                        if msg.get("reasoning_content"):
                            yield "reasoning", msg["reasoning_content"]
                        if msg.get("content"):
                            yield "token", msg["content"]
                        tool_calls = []
                        for i, tc in enumerate(msg.get("tool_calls") or []):
                            fn = tc.get("function") or {}
                            try:
                                args = json.loads(fn.get("arguments") or "{}")
                            except json.JSONDecodeError:
                                args = {"_unparsed": fn.get("arguments")}
                            tool_calls.append({"id": tc.get("id") or f"call_{i}", "name": fn.get("name") or "",
                                               "arguments": args})
                        self._learn(server, data.get("timings") or {})
                        server.served = True
                        yield "end", {"tool_calls": tool_calls, "timings": data.get("timings") or {},
                                      "usage": data.get("usage") or {}, "finish_reason": choice.get("finish_reason"),
                                      "content": msg.get("content") or "", "reasoning": msg.get("reasoning_content") or ""}
                        return
                    lines = r.aiter_lines().__aiter__()
                    while True:
                        limit = stall if started else first
                        if room and not started and first:   # reading is reported as it goes: one limit for all of it
                            limit = max(1.0, first - (time.monotonic() - began))
                        try:
                            line = await asyncio.wait_for(lines.__anext__(), limit)
                        except StopAsyncIteration:
                            break
                        except asyncio.TimeoutError:
                            if started:
                                raise LLMTimeout(f"the model stopped writing (no token for {limit:.0f} seconds)",
                                                 "stall") from None
                            raise LLMTimeout(f"the model did not start answering within {limit:.0f} seconds",
                                             "first") from None
                        if not line.startswith("data:"):
                            continue
                        payload = line[5:].strip()
                        if payload == "[DONE]":
                            break
                        try:
                            chunk = json.loads(payload)
                        except json.JSONDecodeError:
                            continue
                        if chunk.get("error"):
                            raise LLMError(str(chunk["error"])[:300])
                        progress = chunk.get("prompt_progress")
                        if room and isinstance(progress, dict):
                            prompt_tokens = int(progress.get("total") or 0)
                            if prompt_tokens >= room:
                                raise LLMContextFull(
                                    "the prompt does not fit the context this reply has on the model: "
                                    f'{{"n_prompt_tokens": {prompt_tokens}, "n_ctx": {int(room)}}}')
                            if not started and int(progress.get("processed") or 0) < prompt_tokens:
                                continue                      # still reading: the reply has not started
                        started = True
                        timings = chunk.get("timings") or timings
                        usage = chunk.get("usage") or usage
                        for choice in chunk.get("choices") or []:
                            delta = choice.get("delta") or {}
                            if delta.get("reasoning_content"):
                                reasoning.append(delta["reasoning_content"])
                                yield "reasoning", delta["reasoning_content"]
                                if ears["thought"].add(delta["reasoning_content"]):
                                    round_and_round = "thought"
                            if delta.get("content"):
                                content.append(delta["content"])
                                yield "token", delta["content"]
                                if ears["text"].add(delta["content"]):
                                    round_and_round = "text"
                            for tc in delta.get("tool_calls") or []:
                                slot = calls.setdefault(tc.get("index", len(calls)),
                                                        {"id": tc.get("id"), "name": "", "arguments": ""})
                                if tc.get("id"):
                                    slot["id"] = tc["id"]
                                fn = tc.get("function") or {}
                                if fn.get("name"):
                                    slot["name"] += fn["name"]
                                if fn.get("arguments"):
                                    slot["arguments"] += fn["arguments"]
                                    if ears["calls"].add(fn["arguments"]):
                                        round_and_round = "calls"
                            if choice.get("finish_reason"):
                                finish = choice["finish_reason"]
                            if room and prompt_tokens and (delta.get("content") or delta.get("reasoning_content")
                                                           or delta.get("tool_calls")):
                                written += 1
                        if round_and_round and not finish:
                            finish = "repeat"
                            break
                        if room and prompt_tokens and not finish and prompt_tokens + written >= room:
                            finish = "length"                 # its room is full: stop here (closing the call stops
                            break                             # the model server writing)
                finally:
                    await r.aclose()
        except httpx.TimeoutException as exc:
            raise LLMTimeout(f"the model server did not respond ({type(exc).__name__})",
                             "stall" if started else "first") from exc
        except httpx.HTTPError as exc:
            raise LLMUnreachable(f"the model server is not reachable ({type(exc).__name__})") from exc
        tool_calls = []
        if finish == "repeat":
            if round_and_round == "calls":
                calls = {}                                # half a call, and half of that the same line
            elif round_and_round == "text":
                content = [ears["text"].kept()]
        for i, slot in sorted(calls.items()):
            try:
                args = json.loads(slot["arguments"] or "{}")
            except json.JSONDecodeError:
                args = {"_unparsed": slot["arguments"]}
            tool_calls.append({"id": slot["id"] or f"call_{i}", "name": slot["name"], "arguments": args})
        self._learn(server, timings)
        server.served = True
        yield "end", {"tool_calls": tool_calls, "timings": timings, "usage": usage, "finish_reason": finish,
                      "content": "".join(content), "reasoning": "".join(reasoning)}

    # ------------------------------------------------------------------ calls
    async def complete(self, messages, *, schema=None, tools=None, max_tokens=1024, temperature=0.2,
                       thinking=False, timeout=900, server=None, on_status=None, on_token=None, stop=None):
        """One call, returned whole. With a schema, returns the parsed object in result['json'] (or raises).
        Local models are streamed underneath, so the watchdog sees a stuck model (timeout applies to online
        models, which have their own adapters)."""
        picked = self._pick(server)
        if getattr(picked, "kind", None) == "cloud":
            return await picked.adapter.complete(messages, schema=schema, tools=tools, max_tokens=max_tokens,
                                                 temperature=temperature, thinking=thinking, timeout=timeout)
        await self.prepare(picked, messages, tools, on_status)
        # stop (2.46.0): texts at which a local model stops writing (a roundtable turn ends at the next speaker's
        # name); an online model's adapter has no such setting, and the caller cuts the reply itself
        body = self._body(self._local(messages), tools=tools, schema=schema, max_tokens=max_tokens,
                          temperature=temperature, thinking=thinking, stream=True, stop=stop)
        end = {}
        async for kind, value in self._events(picked, body):
            if kind == "end":
                end = value
            elif on_token:                     # a local model writing: the caller can show that it is alive
                on_token(kind, value)
        out = {"content": end.get("content") or "", "reasoning": end.get("reasoning") or "",
               "tool_calls": [{"id": c["id"], "type": "function",
                               "function": {"name": c["name"], "arguments": json.dumps(c["arguments"])}}
                              for c in end.get("tool_calls") or []],
               "timings": end.get("timings") or {}, "usage": end.get("usage") or {},
               "finish_reason": end.get("finish_reason")}
        if schema is not None:
            text = out["content"].strip()
            try:
                value = json.loads(text)
                validate(value, schema)
            except (json.JSONDecodeError, ValidationError) as exc:
                raise LLMError("the model wrote the same thing again and again instead of finishing its answer" if out["finish_reason"] == "repeat"
                               else f"model returned invalid JSON ({str(exc)[:160]})") from exc
            out["json"] = value
        return out

    async def json(self, messages, schema, *, max_tokens=512, retries=1, temperature=0.1, server=None, on_token=None):
        last = None
        for n in range(retries + 1):
            try:
                return (await self.complete(messages, schema=schema, max_tokens=max_tokens,
                                            temperature=temperature + 0.35 * n, server=server, on_token=on_token))["json"]
            except LLMError as exc:
                if is_recoverable(exc) or isinstance(exc, LLMContextFull):
                    raise                     # asking again does not help: the caller restarts or shrinks
                last = exc
        raise last

    async def stream(self, messages, *, tools=None, max_tokens=2048, temperature=0.4, thinking=False, timeout=1800,
                     tool_choice=None, server=None, on_status=None, think_tokens=None, parallel_tools=False):
        """Yields ('reasoning', text), ('token', text), then ('end', {...tool_calls, timings, finish_reason})."""
        picked = self._pick(server)
        if getattr(picked, "kind", None) == "cloud":
            async for item in picked.adapter.stream(messages, tools=tools, max_tokens=max_tokens,
                                                    temperature=temperature, thinking=thinking, timeout=timeout,
                                                    tool_choice=tool_choice):
                yield item
            return
        await self.prepare(picked, messages, tools, on_status)
        body = self._body(self._local(messages), tools=tools, max_tokens=max_tokens, temperature=temperature,
                          thinking=thinking, stream=True, tool_choice=tool_choice, think_tokens=think_tokens,
                          parallel_tools=parallel_tools)
        async for item in self._events(picked, body):
            yield item

    async def count_tokens(self, text, server=None):
        """Exact token count from the loaded model's tokenizer; None when it cannot be asked."""
        try:
            picked = self._pick(server)
        except LLMError:
            return None
        if getattr(picked, "kind", None) == "cloud" or not text:
            return None
        try:
            async with httpx.AsyncClient(timeout=20, trust_env=False) as http:
                r = await http.post(picked.base_url + "/tokenize", json={"content": text}, headers=picked.headers)
            if r.status_code != 200:
                return None
            tokens = r.json().get("tokens")
            return len(tokens) if isinstance(tokens, list) else None
        except (httpx.HTTPError, ValueError):
            return None


def estimate_tokens(text):
    """Rough token count without a tokenizer (good enough for budgeting)."""
    return int(len(text or "") / 3.6) + 4
