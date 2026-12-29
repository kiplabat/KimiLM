#!/usr/bin/env python3
"""A stand-in for kimilm/voice_worker.py: the same messages, no models. The ear "hears" what the sound says in letters:
a piece of sound holding `{"event": …}` as text is that event. The mouth gives a tenth of a second of silence for every
phrase; a phrase with "slowly" in it takes a second."""
import json
import struct
import sys
import threading
import time

out, lock, stop = sys.stdout.buffer, threading.Lock(), [0]


def send(letter, data):
    with lock:
        out.write(letter + struct.pack(">I", len(data)) + data)
        out.flush()


def say(**m):
    send(b"J", json.dumps(m).encode())


def read():
    head = sys.stdin.buffer.read(5)
    if len(head) < 5:
        sys.exit(0)
    data = sys.stdin.buffer.read(struct.unpack(">I", head[1:])[0])
    return head[:1], json.loads(data) if head[:1] == b"J" else data


which = sys.argv[1]
conf = read()[1]
say(event="ready", seconds=0)
while True:
    letter, data = read()
    if which == "ear":
        if letter == b"A":
            text = data.decode("utf-8", "ignore").strip("\0 ")
            if text.startswith("{"):
                say(**json.loads(text))
        elif data.get("do") == "learn":
            say(event="learned", id=data["id"], text=open(data["audio"], encoding="utf-8").read(), spotted=False)
        else:
            say(event="told", **data)
    elif letter == b"J" and data.get("do") == "say":
        if "slowly" in data["text"]:
            time.sleep(1)
        pcm = b"\0\0" * 2400
        if data.get("keep"):
            open(data["keep"][:-4] + ".lips", "w").write("[[0, 10, 0.8]]")
            open(data["keep"], "wb").write(pcm)
        else:
            say(event="lips", n=data["n"], rows=[[0, 1, 1.0], [0.05, 10, 0.8]], seconds=0.1)
            send(b"A", struct.pack(">I", data["n"]) + pcm)
        say(event="said", n=data["n"], seconds=0.1, took=0.1, kept=bool(data.get("keep")))
