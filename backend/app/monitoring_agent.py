#!/usr/bin/env python3
from __future__ import annotations

import argparse
import getpass
import os
import time
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

import httpx
import psutil


def collect_snapshot() -> dict[str, Any]:
    cpu = psutil.cpu_percent(interval=None, percpu=False)
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage(os.path.abspath(os.sep))
    network = psutil.net_io_counters()
    processes = []
    for process in psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent"]):
        try:
            info = process.info
            processes.append({
                "pid": info.get("pid"),
                "name": info.get("name"),
                "cpu_percent": round(float(info.get("cpu_percent") or 0), 2),
                "memory_percent": round(float(info.get("memory_percent") or 0), 2),
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    processes.sort(key=lambda item: item["memory_percent"], reverse=True)
    disk_percent = round(float((disk.used / disk.total) * 100), 2)
    return {
        "recorded_at": datetime.now(UTC).isoformat(),
        "cpu_percent": round(float(cpu), 2),
        "memory_percent": round(float(memory.percent), 2),
        "disk_percent": disk_percent,
        "uptime_seconds": max(0, int(time.time() - psutil.boot_time())),
        "network": {
            "bytes_sent": network.bytes_sent,
            "bytes_recv": network.bytes_recv,
            "packets_sent": network.packets_sent,
            "packets_recv": network.packets_recv,
        },
        "processes": processes[:20],
        "logs": [f"snapshot cpu={cpu}% memory={memory.percent}% disk={disk_percent}%"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Send host metrics to RootLens.")
    parser.add_argument(
        "--api-url",
        default=os.getenv("ROOTLENS_API_URL", "http://localhost:8000/api/v1/agents/ingest"),
        help="Full telemetry ingest URL; defaults to local RootLens.",
    )
    parser.add_argument("--token", default=os.getenv("ROOTLENS_AGENT_TOKEN"), help=argparse.SUPPRESS)
    parser.add_argument("--interval", type=float, default=60.0, help="Seconds between snapshots (minimum 15).")
    args = parser.parse_args()

    parsed_url = urlparse(args.api_url)
    local_hosts = {"localhost", "127.0.0.1", "::1"}
    if parsed_url.scheme != "https" and parsed_url.hostname not in local_hosts:
        parser.error("The telemetry URL must use HTTPS outside localhost.")
    if not parsed_url.hostname:
        parser.error("The telemetry URL must include a hostname.")

    token = args.token or getpass.getpass("RootLens agent token: ").strip()
    if not token:
        parser.error("An agent token is required.")

    while True:
        payload = collect_snapshot()
        try:
            response = httpx.post(
                args.api_url,
                json=payload,
                headers={"Authorization": f"Bearer {token}"},
                timeout=15,
            )
            response.raise_for_status()
            print(f"{datetime.now(UTC).isoformat()} -> telemetry accepted")
        except httpx.HTTPError as exc:
            print(f"{datetime.now(UTC).isoformat()} -> send failed: {exc}")
        time.sleep(max(args.interval, 15.0))


if __name__ == "__main__":
    main()