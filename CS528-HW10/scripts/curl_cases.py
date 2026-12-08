"""Run on the listener. Print one compact curl transcript per case."""
import hashlib
import json
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

ip = sys.argv[1]
base = f"http://{ip}:8080"
for method, route, country, expected in [
    ("GET", "/data/0.html", "Canada", 200), ("POST", "/", "Canada", 200),
    ("GET", "/data/hw10-missing.html", "Canada", 404),
    *((m, "/data/0.html", "Canada", 501) for m in ("PUT", "DELETE", "HEAD", "CONNECT", "OPTIONS", "TRACE", "PATCH")),
    ("GET", "/data/0.html", "Iran", 400)
]:
    with tempfile.TemporaryDirectory() as directory:
        headers, body = [Path(directory) / name for name in ("headers", "body")]
        command = ["curl", "-sS", "--max-time", "15", "-H", "Connection: close",
                   "-H", "X-client-IP: 192.0.2.10", "-H", "X-gender: Female",
                   "-H", "X-age: 26-35", "-H", "X-income: 50k-75k",
                   "-H", "X-time: 2026-12-07 17:28:00", "-H", "X-country: " + country]
        if method == "HEAD":
            command.append("--head")
        else:
            command.extend(["-X", method])
        if method == "POST":
            command.extend(["-H", "Content-Type: application/json", "-d", '{"filename":"data/0.html"}'])
        if method == "CONNECT":
            command.extend(["--request-target", ip + ":8080"])
        command.append(base + route)
        subprocess.run(command + ["-D", str(headers), "-o", str(body)], check=True)
        lines = headers.read_text().splitlines()
        status = int(lines[0].split()[1])
        content = b"" if method == "HEAD" else body.read_bytes()
        row = dict(command=shlex.join(command), method=method, path=route, country=country,
                   response_headers=lines, status=status, bytes=len(content),
                   sha256=hashlib.sha256(content).hexdigest())
        if status != 200:
            row["body"] = content.decode()
        print(json.dumps(row), flush=True)
        if status != expected:
            raise RuntimeError(f"Expected {expected} for {method}, received {status}")
