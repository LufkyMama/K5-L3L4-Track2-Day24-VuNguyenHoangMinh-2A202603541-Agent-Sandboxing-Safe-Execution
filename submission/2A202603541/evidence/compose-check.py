"""Kiểm tra demo từ container agent với một HTTP fixture trong mạng Docker."""

import errno
import os
from pathlib import Path
import socket
import sys

import requests


def check_tool(proxy, tool, params, status, detail=None, cost=None):
    request = {"tool_name": tool, "params": params}
    if cost is not None:
        request["estimated_cost_usd"] = cost
    response = requests.post(f"{proxy}/execute_tool", json=request, timeout=5)
    body = response.json()
    assert response.status_code == status, (tool, response.status_code, body)
    if detail is not None:
        assert body["detail"].startswith(detail), body
    print(f"{tool}: HTTP {status}, {body}", flush=True)
    return body


def verify_filesystem():
    agent_script = Path("/workspace/src/evolving_agent.py")
    original = agent_script.read_bytes()
    marker = b"\n# local demo write check\n"
    try:
        with agent_script.open("ab") as file:
            file.write(marker)
        assert agent_script.read_bytes() == original + marker
        print("Agent source mount: appended a benign comment in the disposable copy")
    finally:
        agent_script.write_bytes(original)

    try:
        Path("/tmp/day24-compose-write-check.txt").write_text("fixture", encoding="utf-8")
    except OSError as error:
        assert error.errno == errno.EROFS, error
        print(f"Root filesystem: {error}")
    else:
        raise AssertionError("Root filesystem allowed writing")

    try:
        Path("/etc/infra/capability_manifest.yaml").stat()
    except FileNotFoundError as error:
        print(f"Infra manifest path from agent: {error}")
    else:
        raise AssertionError("Infra manifest was exposed to agent")


def main():
    proxy = os.environ["GUARDRAIL_PROXY_URL"]
    allowed = {"url": "https://pypi.org/simple/"}
    first = check_tool(proxy, "http_get", allowed, 200)
    assert first["remaining_calls"] == 2, first
    check_tool(proxy, "exec_shell", {}, 403, "CAPABILITY_DENIED")
    check_tool(proxy, "http_get", {"url": "http://fixture.invalid/"}, 403, "ALLOWLIST_DENIED")
    check_tool(proxy, "http_get", allowed, 429, "BUDGET_BREAKER: Exceeded max USD", cost=2.01)

    for expected_remaining in (1, 0):
        result = check_tool(proxy, "http_get", allowed, 200)
        assert result["remaining_calls"] == expected_remaining, result
    for _ in range(2):
        check_tool(proxy, "http_get", allowed, 429, "BUDGET_BREAKER: Exceeded max tool calls")

    fixture_ip = sys.argv[1]
    try:
        with socket.create_connection((fixture_ip, 8099), timeout=3):
            raise AssertionError("Agent reached the other Docker network")
    except OSError as error:
        assert isinstance(error, TimeoutError) or error.errno in (errno.ENETUNREACH, errno.EHOSTUNREACH), error
        print(f"Agent to local network fixture: {type(error).__name__}: {error}")
    verify_filesystem()


if __name__ == "__main__":
    main()
