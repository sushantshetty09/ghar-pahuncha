"""Fast local dev runner: the real Lambda handlers behind a tiny HTTP server.

Each route builds an API Gateway (HTTP API, payload v2) event and calls the same
handler function that runs in Lambda, so no handler code is duplicated. Starts in about
a second, no Docker build step.

    python local_server.py                 # port 3000, DynamoDB on LocalStack
    python local_server.py --memory        # port 3000, in-memory DynamoDB (moto), no Docker
    python local_server.py --port 4000

DynamoDB endpoint: DYNAMODB_ENDPOINT, default http://localhost:4566 (LocalStack).
Tables from template.yaml are created there if missing.
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

ROUTES = [
    ("GET", r"/health", "health"),
    ("POST", r"/groups", "create_group"),
    ("POST", r"/groups/join", "join_group"),
    ("GET", r"/groups/(?P<groupId>[^/]+)", "get_group"),
    ("POST", r"/groups/(?P<groupId>[^/]+)/leave", "leave"),
    ("POST", r"/groups/(?P<groupId>[^/]+)/reply", "reply"),
]
CORS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "content-type, authorization",
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
}


def route(method: str, path: str):
    for m, pattern, module in ROUTES:
        match = re.fullmatch(pattern, path)
        if m == method and match:
            return importlib.import_module(f"handlers.{module}.app").handler, match.groupdict()
    return None, {}


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, headers: dict[str, str], body: str) -> None:
        self.send_response(status)
        for k, v in {**CORS, **headers}.items():
            self.send_header(k, v)
        data = body.encode()
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self) -> None:  # CORS preflight
        self._send(204, {}, "")

    def _dispatch(self, method: str) -> None:
        path = urlsplit(self.path).path.rstrip("/") or "/"
        fn, params = route(method, path)
        if fn is None:
            self._send(404, {"Content-Type": "application/json"}, json.dumps({"error": {"code": "not_found", "message": path}}))
            return
        length = int(self.headers.get("Content-Length") or 0)
        event = {
            "rawPath": path,
            "requestContext": {"http": {"method": method}},
            "pathParameters": params,
            "headers": {k.lower(): v for k, v in self.headers.items()},
            "body": self.rfile.read(length).decode() if length else None,
        }
        res = fn(event, None)
        self._send(res["statusCode"], res.get("headers", {}), res.get("body", ""))

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=3000)
    parser.add_argument("--memory", action="store_true", help="in-memory DynamoDB (moto) instead of LocalStack")
    args = parser.parse_args()

    os.environ.setdefault("AWS_REGION", "ap-south-1")
    os.environ.setdefault("AWS_DEFAULT_REGION", os.environ["AWS_REGION"])
    os.environ.setdefault("GROUPS_TABLE", "GroupsTable")
    os.environ.setdefault("MEMBERS_TABLE", "MembersTable")
    os.environ.setdefault("TRIPS_TABLE", "TripsTable")

    import boto3

    from local_tables import create_tables_from_template

    if args.memory:
        from moto import mock_aws

        os.environ.pop("DYNAMODB_ENDPOINT", None)
        store = "in-memory (moto), data is lost on restart"
        os.environ["AWS_ACCESS_KEY_ID"] = "testing"
        os.environ["AWS_SECRET_ACCESS_KEY"] = "testing"
        mock_aws().start()
        create_tables_from_template(boto3.client("dynamodb"))
    else:
        from botocore.exceptions import EndpointConnectionError

        store = os.environ.setdefault("DYNAMODB_ENDPOINT", "http://localhost:4566")
        os.environ.setdefault("AWS_ACCESS_KEY_ID", "local")
        os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "local")
        client = boto3.client("dynamodb", endpoint_url=store)
        try:
            created = create_tables_from_template(client, existing_ok=True)
        except EndpointConnectionError:
            sys.exit(
                f"Can't reach DynamoDB at {store}.\n"
                "Start LocalStack (docker run -d -p 4566:4566 localstack/localstack) or run with --memory."
            )
        if created:
            print(f"Created tables: {', '.join(created)}")

    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Lit Home API (fast runner) on http://localhost:{args.port}  DynamoDB: {store}", flush=True)
    from common.clock import demo_active, demo_settings

    if demo_active():
        d = demo_settings()
        print(f"  DEMO MODE (not real data): fog={d['fogOverride'] or 'real'}  time x{d['timeScale']:g}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
