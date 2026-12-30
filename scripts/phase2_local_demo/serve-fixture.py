"""Run the real Uvicorn factory, exiting on an isolated verification marker."""

import asyncio
import sys
from pathlib import Path

import uvicorn


async def main():
    server = uvicorn.Server(uvicorn.Config(
        "latmove_tgn.api.live_app:create_app", factory=True, host="127.0.0.1",
        port=8014, workers=1, timeout_graceful_shutdown=3, access_log=False,
    ))
    stop_marker = Path(sys.argv[1])

    async def stop():
        while not stop_marker.exists():
            await asyncio.sleep(0.1)
        server.should_exit = True

    watcher = asyncio.create_task(stop())
    try:
        await server.serve()
    finally:
        watcher.cancel()
    return 0 if server.started else 3


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
