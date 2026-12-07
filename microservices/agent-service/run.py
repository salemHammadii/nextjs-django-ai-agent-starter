"""Local entrypoint: forces SelectorEventLoop on Windows.

The default Windows ProactorEventLoop is incompatible with psycopg's async
mode (used by the Postgres checkpointer of exercise 6). On Linux/Docker the
reference command stays `uv run uvicorn app.main:app`.

    python run.py [--host 0.0.0.0] [--port 8508] [--reload]
"""
import argparse
import asyncio
import sys

import uvicorn


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8508)
    parser.add_argument("--log-level", default="info")
    parser.add_argument("--reload", action="store_true")
    args = parser.parse_args()

    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    uvicorn.run(
        "app.main:app",
        host=args.host,
        port=args.port,
        log_level=args.log_level,
        loop="asyncio:SelectorEventLoop",
        reload=args.reload,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
