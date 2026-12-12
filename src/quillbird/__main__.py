"""`quillbird` command-line entry point: runs the web server."""

from __future__ import annotations

import argparse

import uvicorn

from .config import get_settings


def main() -> None:
    settings = get_settings()
    parser = argparse.ArgumentParser(prog="quillbird", description="Run the QuillBird server.")
    parser.add_argument("--host", default=settings.host)
    parser.add_argument("--port", type=int, default=settings.port)
    parser.add_argument("--reload", action="store_true", help="Auto-reload on code changes (dev).")
    args = parser.parse_args()
    if bool(settings.tls_certfile) != bool(settings.tls_keyfile):
        parser.error("Set both QUILLBIRD_TLS_CERTFILE and QUILLBIRD_TLS_KEYFILE, or neither.")
    uvicorn.run(
        "quillbird.main:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        reload=args.reload,
        ssl_certfile=str(settings.tls_certfile) if settings.tls_certfile else None,
        ssl_keyfile=str(settings.tls_keyfile) if settings.tls_keyfile else None,
        proxy_headers=True,
        forwarded_allow_ips=settings.forwarded_allow_ips,
        server_header=False,
        date_header=False,
    )


if __name__ == "__main__":
    main()
