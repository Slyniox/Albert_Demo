#!/usr/bin/env python3
"""Start the Albert API and browser gateway as separate local processes."""

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parent
CONFIG_FILE = ROOT / "backend" / "manager" / "config.json"


def main() -> int:
    with CONFIG_FILE.open("r", encoding="utf-8") as config_file:
        config = json.load(config_file)

    api_host = os.environ.get("ALBERT_API_HOST", config["chat_proxy"]["host"])
    api_port = int(os.environ.get("ALBERT_API_PORT", config["chat_proxy"]["port"]))
    proxy_host = config["chat_proxy"].get("client_host", "127.0.0.1")
    os.environ.setdefault(
        "ALBERT_PROXY_URL",
        f"http://{proxy_host}:{api_port}/v1/chat/completions",
    )

    commands = [
        (
            "Albert API",
            [
                sys.executable,
                "-m",
                "uvicorn",
                "backend.manager.proxy:app",
                "--host",
                api_host,
                "--port",
                str(api_port),
            ],
        ),
        ("Albert web UI", [sys.executable, "-m", "backend.web.gateway"]),
    ]

    processes = []
    try:
        for name, command in commands:
            print(f"Starting {name}...", flush=True)
            processes.append((name, subprocess.Popen(command, cwd=ROOT)))

        print("Albert UI: http://127.0.0.1:3000", flush=True)
        print(f"Albert API: http://{api_host}:{api_port}", flush=True)
        while all(process.poll() is None for _, process in processes):
            time.sleep(0.25)

        for name, process in processes:
            if process.poll() is not None:
                print(f"{name} exited with status {process.returncode}.", flush=True)
        return next(
            (process.returncode for _, process in processes if process.returncode),
            0,
        )
    except KeyboardInterrupt:
        return 0
    finally:
        for _, process in processes:
            if process.poll() is None:
                process.send_signal(signal.SIGTERM)
        for _, process in processes:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    raise SystemExit(main())
