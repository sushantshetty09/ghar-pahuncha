"""Fast local dev runner: the real Lambda handlers behind a tiny HTTP server.

Each route builds an API Gateway (HTTP API, payload v2) event and calls the same
handler function that runs in Lambda, so no handler code is duplicated. Starts in about
a second, no Docker build step.

    python local_server.py                 # port 3000, DynamoDB on LocalStack
    python local_server.py --memory        # port 3000, in-memory DynamoDB (moto), no Docker
    python local_server.py --port 4000

DynamoDB endpoint: DYNAMODB_ENDPOINT, default http://localhost:4566 (LocalStack).
Tables from template.yaml are created there if missing.

The overdue checker (the job EventBridge runs every minute on AWS) runs here in a background
loop every 5 s, every second with DEMO_TIME_SCALE, and prints each decision. --no-checker
turns it off. Settings and API keys are read from backend/.env if it exists.
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import re
import sys
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

ROUTES = [
    ("GET", r"/health", "health"),
    ("POST", r"/groups", "create_group"),
    ("POST", r"/groups/join", "join_group"),
    ("GET", r"/groups/(?P<groupId>[^/]+)", "get_group"),
    ("POST", r"/groups/(?P<groupId>[^/]+)/leave", "leave"),
    ("POST", r"/groups/(?P<groupId>[^/]+)/reply", "reply"),
    ("GET", r"/debug/hood", "debug_hood"),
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
        url = urlsplit(self.path)
        path = url.path.rstrip("/") or "/"
        fn, params = route(method, path)
        if fn is None:
            self._send(404, {"Content-Type": "application/json"}, json.dumps({"error": {"code": "not_found", "message": path}}))
            return
        length = int(self.headers.get("Content-Length") or 0)
        event = {
            "rawPath": path,
            "requestContext": {"http": {"method": method}},
            "pathParameters": params,
            "queryStringParameters": dict(parse_qsl(url.query)) or None,
            "headers": {k.lower(): v for k, v in self.headers.items()},
            "body": self.rfile.read(length).decode() if length else None,
        }
        res = fn(event, None)
        self._send(res["statusCode"], res.get("headers", {}), res.get("body", ""))

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")


def load_dotenv(path: Path) -> list[str]:
    """KEY=value lines from backend/.env, without overriding the real environment. Returns names."""
    if not path.exists():
        return []
    loaded = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and value and key not in os.environ:
            os.environ[key] = value
            loaded.append(key)
    return loaded


def serialise_moto() -> None:
    """moto isn't thread-safe (a failed transaction restores a whole-table snapshot), and the
    server and the checker run on several threads. DynamoDB treats each request atomically, so
    do the same: one request at a time."""
    from botocore.client import BaseClient

    lock = threading.Lock()
    real = BaseClient._make_api_call

    def one_at_a_time(self, operation, params):
        with lock:
            return real(self, operation, params)

    BaseClient._make_api_call = one_at_a_time


def describe_agent() -> str:
    from agent.model import ModelUnavailable, build_model, provider_name

    try:
        model = build_model()
    except ModelUnavailable as err:
        return f"off ({err}); the rules decide alone"
    model_id = model.get_config().get("model_id")
    return f"{provider_name()} / {model_id}"


def checker_loop(interval: float) -> None:
    source = f"local loop · every {interval:g}s (EventBridge Scheduler on AWS)"
    from common.db import get_repository
    from handlers.checker import run_checks

    while True:
        time.sleep(interval)
        try:
            for d in run_checks(get_repository(), source=source):
                stamp = datetime.now().strftime("%H:%M:%S")
                if d["action"] in ("late", "skipped"):
                    print(f"[checker {stamp}] {d['name']}: {d['action']}", flush=True)
                    continue
                floor = " (hard floor)" if d.get("hardFloor") else ""
                print(
                    f"[checker {stamp}] {d['name']}: candidate {d['candidate']}{floor} -> {d['action']} "
                    f"by {d['decidedBy']} via {d['path']}\n    reason: {d['reason']}"
                    + (f"\n    message: {d['message']}" if d["message"] else "")
                    + (f"\n    notified: {d['notified']}" if d.get("notified") else ""),
                    flush=True,
                )
        except Exception as err:  # noqa: BLE001 - keep the loop alive
            print(f"[checker] error: {err}", flush=True)


def main() -> None:
    # Windows consoles aren't UTF-8 by default; messages can contain emoji.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=3000)
    parser.add_argument("--memory", action="store_true", help="in-memory DynamoDB (moto) instead of LocalStack")
    parser.add_argument("--no-checker", action="store_true", help="don't run the overdue checker loop")
    args = parser.parse_args()
    from_env_file = load_dotenv(ROOT / ".env")
    import logging

    notify_log = logging.StreamHandler(sys.stdout)
    notify_log.setFormatter(logging.Formatter("[notify] %(message)s"))
    logging.getLogger("lithome.notify").addHandler(notify_log)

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
        serialise_moto()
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
    if from_env_file:
        print(f"  read from backend/.env: {', '.join(sorted(from_env_file))}", flush=True)
    if not args.no_checker:
        from common.clock import time_scale

        interval = 1.0 if time_scale() >= 5 else 5.0
        threading.Thread(target=checker_loop, args=(interval,), daemon=True, name="checker").start()
        print(f"  checker: every {interval:g}s  agent: {describe_agent()}", flush=True)
    from common.notify import sns_enabled

    print(f"  email: {'SNS' if sns_enabled() else 'off (logs who would be emailed)'}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
