"""Tool calls a model wrote as text instead of making them (2.69.0).

Small models often answer a question that needs a tool with the call itself, as Python in a code block:

    ```python
    circuit(name="Charger", parts=[{"id": "R1", "kind": "res", "r": 5}], nets=[…])
    ```

Nothing ran, and the same reply then told what the simulation "showed". `find` reads such calls, so that they are run and
their real results are what the model goes on with. It reads literals only (numbers, texts, lists, dicts, names set
earlier in the same reply): no code is ever executed here.

`claims` says whether a reply tells of work or results; the caller knows that no tool ran."""
import ast
import json
import re

FENCE = re.compile(r"```[ \t]*([\w+-]*)[ \t]*\n(.*?)(?:```|\Z)", re.S)
CLOSED = re.compile(r"```[ \t]*[\w+-]*[ \t]*\n.*?```", re.S)
WORDS = {"true": True, "false": False, "null": None}


class _No(Exception):
    pass


def _value(node, names):
    if isinstance(node, ast.Constant) and node.value is not Ellipsis and not isinstance(node.value, (bytes, complex)):
        return node.value
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return [_value(x, names) for x in node.elts]
    if isinstance(node, ast.Dict) and all(k is not None for k in node.keys):
        return {str(_value(k, names)): _value(v, names) for k, v in zip(node.keys, node.values)}
    if isinstance(node, ast.Name):
        if node.id in names:
            return names[node.id]
        if node.id in WORDS:
            return WORDS[node.id]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        v = _value(node.operand, names)
        if isinstance(v, (int, float)):
            return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, ast.BinOp):
        a, b = _value(node.left, names), _value(node.right, names)
        if all(isinstance(x, (int, float)) and abs(x) < 1e15 for x in (a, b)):
            try:
                if isinstance(node.op, ast.Pow) and abs(b) <= 30:
                    v = a ** b
                    if isinstance(v, (int, float)):
                        return v
                for op, f in ((ast.Mult, lambda: a * b), (ast.Div, lambda: a / b), (ast.Add, lambda: a + b), (ast.Sub, lambda: a - b)):
                    if isinstance(node.op, op):
                        return f()
            except (ZeroDivisionError, OverflowError):
                pass
    raise _No


def _python(code, tools, names):
    try:
        tree = ast.parse(code.strip())
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return []
    out = []

    def call(node):
        if isinstance(node, ast.Await):
            node = node.value
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "print" and len(node.args) == 1:
            node = node.args[0]
        if not isinstance(node, ast.Call):
            return
        name = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else ""
        if name not in tools:
            return
        props = list((tools[name].get("properties") or {}))
        try:
            args = {props[i]: _value(a, names) for i, a in enumerate(node.args) if i < len(props)}
            for k in node.keywords:
                got = _value(k.value, names)
                args.update(got if k.arg is None and isinstance(got, dict) else {k.arg: got} if k.arg else {})
        except (_No, RecursionError):
            return
        out.append((name, args))

    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                names[node.targets[0].id] = _value(node.value, names)
            except (_No, RecursionError):
                call(node.value)
        elif isinstance(node, ast.Expr):
            call(node.value)
    return out


def _json(code, tools):
    try:
        data = json.loads(code.strip())
    except (ValueError, RecursionError):
        return []
    out = []
    for d in data if isinstance(data, list) else [data]:
        if not isinstance(d, dict):
            return []
        d = d.get("function") if isinstance(d.get("function"), dict) else d
        name, args = d.get("name") or d.get("tool"), next((d[k] for k in ("arguments", "parameters", "args") if k in d), None)
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                return []
        if name not in tools or not isinstance(args, dict):
            return []
        out.append((name, args))
    return out


def find(text, tools):
    """tools: {name: its JSON schema}. Returns (calls, text): calls as [(name, arguments)], in order and each once; the
    text is what stood before the first one (what followed was written without knowing any result)."""
    names, got, first = {}, [], None
    blocks = [(m.start(), m.group(1).lower(), m.group(2)) for m in FENCE.finditer(text)]
    if not blocks:                                           # the whole reply is a call, with nothing around it
        bare = text.strip()
        if re.match(r"[\w.]+\(|[\[{]", bare):
            blocks = [(0, "", bare)]
    for at, lang, code in blocks:
        calls = [] if lang == "python" else _json(code, tools)
        if not calls and lang in ("", "python", "py", "tool_code", "tool", "tool_call", "code", "text"):
            calls = _python(code, tools, names)
        if calls:
            first = at if first is None else first
            got += calls
    if not got:
        return [], text
    kept = {}
    for name, args in got:                                   # a draft and its better version: the last one counts
        # … but set(speed) and set(road), or open(a) and open(b), are different things
        simple = all(not isinstance(v, (list, dict)) for v in args.values())
        key = (name, json.dumps(args, sort_keys=True)) if simple or len(args) < 3 else (name, "")
        kept.pop(key, None)
        kept[key] = (name, args)
    before = text[:first].strip()
    if len(before) > 900:                                    # thinking aloud: its first paragraph says what is being done
        before = before.split("\n\n", 1)[0][:900]
    return list(kept.values())[-8:], before


def closed(text):
    """Is there a finished code block? (Only then is it worth looking while the text is still being written.)"""
    return bool(CLOSED.search(text))


DID = re.compile(r"\b(?:I|we)(?:'ve| have)?(?: now| then| also| successfully)?\s+(?:designed|simulated|built|created|made|ran|run|tested|changed|added|set|opened|drew|measured|optimi[sz]ed|improved)\b"
                 r"|\bsimulation (?:results?|shows?|showed|confirm\w*)|\bresults? (?:show|showed|confirm|indicate)"
                 r"|\bwhat I did\b|\b(?:was|is|are|were) (?:simulated|measured|tested)\b", re.I)


def claims(text):
    return bool(DID.search(text or ""))
