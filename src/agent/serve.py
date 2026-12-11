"""Launch the HTTP API the same way the CLI starts: resolve a key first.

`uvicorn agent.api:app` on its own has no way to ask for a key, so the server
starts, `/health` reports `unavailable`, and every question returns 503. This
launcher resolves credentials (prompting if needed) and exports them into the
process before uvicorn imports the app.
"""

from __future__ import annotations

import argparse
import os
import socket
import sys

from .cli import resolve_credentials


def port_is_free(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((host, port))
        except OSError:
            return False
    return True


def main(argv: list[str] | None = None) -> int:
    from dotenv import load_dotenv

    load_dotenv()
    parser = argparse.ArgumentParser(description="Serve the Discord docs agent over HTTP")
    parser.add_argument("--host", default="127.0.0.1", help="0.0.0.0 to accept other machines")
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT", "8000")))
    parser.add_argument("--provider", help="force a provider")
    parser.add_argument("--model", help="override the model")
    args = parser.parse_args(argv)

    from .llm import BY_NAME

    try:
        provider, key = resolve_credentials(forced=BY_NAME.get(args.provider) if args.provider else None)
    except SystemExit as error:
        print(error)
        return 1

    if provider is not None:
        os.environ[provider.key_env[0]] = key
    else:
        os.environ["LLM_API_KEY"] = key
    if args.model:
        os.environ["LLM_MODEL"] = args.model

    if not port_is_free(args.host, args.port):
        print(
            f"Port {args.port} is already in use — another ./api is probably running.\n"
            f"Stop it, or start this one elsewhere: ./api --port {args.port + 1}"
        )
        return 1

    import uvicorn

    print(f"Serving on http://{args.host}:{args.port}  (one worker: thread memory is in-process)")
    uvicorn.run("agent.api:app", host=args.host, port=args.port, workers=1, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
