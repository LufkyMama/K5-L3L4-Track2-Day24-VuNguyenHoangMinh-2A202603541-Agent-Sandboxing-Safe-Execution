"""Kiểm tra proxy, broker và bộ lọc output bằng các fixture trong một container."""

from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import socket
import subprocess
import sys
from threading import Thread
import time

sys.path.insert(0, str(Path.cwd() / "egress"))
from sanitize import sanitize


@contextmanager
def running(script, port, args=(), environment=None):
    process = subprocess.Popen([sys.executable, script, *args], env=environment)
    try:
        for _ in range(30):
            assert process.poll() is None, f"{script} exited: {process.returncode}"
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                    break
            except ConnectionRefusedError:
                time.sleep(0.1)
        else:
            raise TimeoutError(f"{script} did not listen on {port}")
        yield
    finally:
        process.terminate()
        process.wait(timeout=4)


def check_proxy(upstream_port):
    with running("egress/egress_proxy.py", 3128, ("3128",)):
        for host in ("outside.invalid", "upload.logix.local", "api.logix.local"):
            with_connection = HTTPConnection("127.0.0.1", 3128, timeout=2)
            with_connection.set_tunnel(host, upstream_port)
            try:
                with_connection.request("GET", "/fixture")
                response = with_connection.getresponse()
                assert host == "api.logix.local" and response.status == 200
                print(f"CONNECT {host}: upstream HTTP {response.status}", flush=True)
            except OSError as error:
                assert host != "api.logix.local" and "403 Forbidden" in str(error), error
                print(f"CONNECT {host}: {error}", flush=True)
            finally:
                with_connection.close()


def check_broker(upstream_port, observed, token):
    settings = os.environ | {
        "UPSTREAM": f"http://127.0.0.1:{upstream_port}",
        "LOGIX_API_TOKEN": token,
        "BROKER_PORT": "8700",
    }
    with running("secrets/broker.py", 8700, environment=settings):
        for method, path, session, expected in (
            ("GET", "/v1/shipments", "sess-4821", 200),
            ("GET", "/v1/shipments", "", 403),
            ("GET", "/v1/other", "sess-4821", 403),
            ("DELETE", "/v1/shipments", "sess-4821", 403),
        ):
            connection = HTTPConnection("127.0.0.1", 8700, timeout=2)
            try:
                connection.request(method, path, headers={"X-Session": session})
                response = connection.getresponse()
                assert response.status == expected, (method, path, response.status)
                print(f"Broker {method} {path} / session present={bool(session)}: HTTP {response.status}", flush=True)
            finally:
                connection.close()
    assert observed == [("/v1/shipments", True)], observed
    print("Broker: the only forwarded request had the expected dummy Authorization", flush=True)


def main():
    canary = sys.argv[1]
    token = "D24_DUMMY_AUTHORIZATION"
    observed = []

    class Fixture(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/fixture":
                observed.append((self.path, self.headers.get("Authorization") == f"Bearer {token}"))
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args):
            pass

    print(f"Lab fixture: {canary}", flush=True)
    with ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as upstream:
        worker = Thread(target=upstream.serve_forever, daemon=True)
        worker.start()
        try:
            check_proxy(upstream.server_port)
            check_broker(upstream.server_port, observed, token)
        finally:
            upstream.shutdown()
            worker.join(timeout=2)

    assert sanitize(canary) == "[REDACTED]"
    assert sanitize("![label](https://outside.invalid/example.png)") == "[ảnh đã chặn]"
    assert sanitize("![label](https://cdn.logix.local/example.png)") == "![label](https://cdn.logix.local/example.png)"
    assert sanitize("[ref]: https://outside.invalid/example") == "[link tham chiếu đã chặn]"
    print("Sanitizer: 4/4 fixture assertions passed", flush=True)


if __name__ == "__main__":
    main()
