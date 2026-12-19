"""Run Vite and the existing Lambda handler on loopback for development."""

import logging
import os
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
sys.path.insert(0, str(ROOT / "src"))

from local_tables import local_tables

from api.handler import lambda_handler
from common.dynamo import get_dynamodb_client
from workflow.local import process_deadlines

HOST = "127.0.0.1"
WEB_PORT = int(os.getenv("LOCAL_WEB_PORT", "5173"))
API_PORT = int(os.getenv("LOCAL_API_PORT", "3000"))
DASHBOARD = f"http://{HOST}:{WEB_PORT}"


_database_lock = Lock()  # Moto is not safe for concurrent writes.


class LocalAPI(BaseHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", DASHBOARD)
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Coordinator-Key")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, OPTIONS")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()

    def do_GET(self):
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 <= length <= 1_048_576:
            self.send_error(413)
            return
        event = {
            "rawPath": urlsplit(self.path).path,
            "requestContext": {"http": {"method": self.command}},
            "headers": {k.lower(): v for k, v in self.headers.items()},
            "body": self.rfile.read(length).decode(),
        }
        with _database_lock:
            result = lambda_handler(event, None)
        self.send_response(result["statusCode"])
        for key, value in result["headers"].items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(result["body"].encode())

    do_POST = do_PATCH = do_GET


def serve():
    with ThreadingHTTPServer((HOST, API_PORT), LocalAPI) as server:
        vite = subprocess.Popen(
            [
                "node",
                "node_modules/vite/bin/vite.js",
                "--host",
                HOST,
                "--port",
                str(WEB_PORT),
                "--strictPort",
            ],
            cwd=WEB,
            env={
                **os.environ,
                "VITE_LOCAL_SIMULATION": "1",
                "VITE_API_BASE_URL": f"http://{HOST}:{API_PORT}",
            },
        )
        try:
            client = get_dynamodb_client()
            next_check = 0
            server.timeout = 0.25
            while vite.poll() is None:
                server.handle_request()
                if time.monotonic() >= next_check:
                    try:
                        with _database_lock:
                            process_deadlines(client)
                    except Exception:
                        logging.getLogger(__name__).exception(
                            "Could not process local task deadlines"
                        )
                    next_check = time.monotonic() + 0.5
        except KeyboardInterrupt:
            pass
        finally:
            if vite.poll() is None:
                vite.terminate()
                vite.wait()
            else:
                sys.exit(vite.returncode)


if __name__ == "__main__":
    with local_tables():
        serve()
