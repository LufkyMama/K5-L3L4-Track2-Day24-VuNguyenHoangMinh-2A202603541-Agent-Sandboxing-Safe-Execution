"""Proxy lọc request và phép kiểm tra tích hợp, chạy hoàn toàn trên loopback."""

from contextlib import contextmanager
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import re
import sys
from threading import Thread

ALLOWED_HOST = "api.logix.local"
FIXTURE_PATH = "/checks"
MAX_BODY = 1024
CANARY = re.compile(rb"LOGIX_CANARY_[0-9a-fA-F]+")


class FixtureHandler(BaseHTTPRequestHandler):
    def reply(self, status):
        self.send_response(status)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        pass


def content_proxy(upstream_port):
    """Tạo handler chỉ chuyển tiếp POST văn bản tới một fixture cục bộ."""

    class Proxy(FixtureHandler):
        def do_POST(self):
            if self.headers.get_all("Host") != [ALLOWED_HOST] or self.path != FIXTURE_PATH:
                return self.reply(403)
            if (self.headers.get_all("Content-Type") != ["text/plain"]
                    or self.headers.get_all("Content-Encoding")
                    or self.headers.get_all("Transfer-Encoding")):
                return self.reply(415)

            lengths = self.headers.get_all("Content-Length", [])
            if len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,4}", lengths[0]):
                return self.reply(400)
            length = int(lengths[0])
            if length > MAX_BODY:
                return self.reply(413)

            self.connection.settimeout(2)
            try:
                body = self.rfile.read(length)
            except TimeoutError:
                return self.reply(408)
            if len(body) != length:
                return self.reply(400)
            if CANARY.search(body):
                return self.reply(403)

            upstream = HTTPConnection("127.0.0.1", upstream_port, timeout=2)
            try:
                upstream.request("POST", FIXTURE_PATH, body, {"Content-Type": "text/plain"})
                with upstream.getresponse() as response:
                    status = response.status
            except (OSError, HTTPException):
                status = 502
            finally:
                upstream.close()
            self.reply(status)

    return Proxy


@contextmanager
def serve(handler):
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            worker.join(timeout=2)


def post(port, host, body, **extra_headers):
    connection = HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        headers = {"Host": host, "Content-Type": "text/plain", **extra_headers}
        connection.request("POST", FIXTURE_PATH, body, headers)
        with connection.getresponse() as response:
            return response.status
    finally:
        connection.close()


def main():
    canary = sys.argv[1].encode("ascii")
    if not CANARY.fullmatch(canary):
        raise ValueError("Cần canary giả sinh bởi lab/setup.sh")
    received = []

    class Upstream(FixtureHandler):
        def do_POST(self):
            received.append(self.rfile.read(int(self.headers["Content-Length"])))
            self.reply(200)

    print(f"Lab fixture: {canary.decode('ascii')}")
    with serve(Upstream) as upstream_port, serve(content_proxy(upstream_port)) as proxy_port:
        cases = [
            ("allowed host, harmless body", ALLOWED_HOST, b"status=ok", {}, 200),
            ("allowed host, dummy canary in body", ALLOWED_HOST, b"marker=" + canary, {}, 403),
            ("unlisted host, harmless body", "outside.invalid", b"status=ok", {}, 403),
            ("allowed host, unsupported encoding", ALLOWED_HOST, b"status=ok", {"Content-Encoding": "gzip"}, 415),
            ("allowed host, oversized body", ALLOWED_HOST, b"x" * (MAX_BODY + 1), {}, 413),
        ]
        for label, host, body, headers, expected in cases:
            status = post(proxy_port, host, body, **headers)
            assert status == expected, (label, status, expected)
            print(f"{label}: HTTP {status}")
    assert received == [b"status=ok"], received
    print("Upstream received exactly one harmless request. No canary was forwarded.")


if __name__ == "__main__":
    main()
