"""python -m kimilm serve --port 0 [--data-dir DIR] [--resources DIR]

The token comes from the KIMILM_TOKEN environment variable (set by the desktop app), never the command line.
Prints `KIMILM_READY <port>` when listening, so the app knows where to connect."""
import argparse
import asyncio
import contextlib
import os
import socket
import sys


def main():
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError, ValueError):
            stream.reconfigure(errors="replace", line_buffering=True)
    os.environ.setdefault("NO_PROXY", "127.0.0.1,localhost")
    parser = argparse.ArgumentParser(prog="kimilm")
    sub = parser.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve")
    s.add_argument("--port", type=int, default=0)
    s.add_argument("--data-dir")
    s.add_argument("--resources")
    args = parser.parse_args()
    if not os.environ.get("KIMILM_TOKEN"):
        raise SystemExit("KIMILM_TOKEN is not set")
    import uvicorn

    from .server import create_app
    sock = socket.socket()
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1) if os.name != "nt" else None
    sock.bind(("127.0.0.1", args.port))
    port = sock.getsockname()[1]
    os.environ["KIMILM_PORT"] = str(port)        # code run by run_python reaches its connectors here (2.19.0)
    app = create_app(args.data_dir, args.resources, os.environ["KIMILM_TOKEN"])
    # 2.48.0: the engine never passes its token to what it starts, but on Linux any program of the user could read
    # it from /proc/<engine>/environ. The copy that /proc shows is blanked (confine.hide_env); the engine keeps its own.
    from . import confine
    for name in ("KIMILM_TOKEN", "DVA_TOKEN"):
        with contextlib.suppress(Exception):
            confine.hide_env(name)
    config = uvicorn.Config(app, log_level="warning", access_log=False, timeout_graceful_shutdown=5)
    server = uvicorn.Server(config)

    async def run():
        task = asyncio.create_task(server.serve(sockets=[sock]))
        while not server.started:
            await asyncio.sleep(0.05)
            if task.done():
                break
        print(f"KIMILM_READY {port}", flush=True)
        await task
    if os.name == "nt":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    asyncio.run(run())


if __name__ == "__main__":
    main()
