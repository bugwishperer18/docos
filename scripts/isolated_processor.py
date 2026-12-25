#!/usr/bin/env python3
"""Execute one DocOS document request in a bounded child process."""

import json
import os
import resource
import signal
import sys
from pathlib import Path

from werkzeug.datastructures import MultiDict


def apply_resource_limits():
    if os.environ.get("DOCOS_PROCESSOR_LIMITS_ENABLED") != "1":
        return
    memory_bytes = int(os.environ.get("DOCOS_PROCESSOR_MEMORY_MB", "512")) * 1024 * 1024
    cpu_seconds = int(os.environ.get("DOCOS_PROCESSOR_CPU_SECONDS", "150"))
    if hasattr(resource, "RLIMIT_AS"):
        resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))
    resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds + 5))
    resource.setrlimit(resource.RLIMIT_NOFILE, (256, 256))


def main():
    if len(sys.argv) != 3:
        raise SystemExit("Usage: isolated_processor.py REQUEST_JSON RESPONSE_JSON")
    apply_resource_limits()
    manifest_path = Path(sys.argv[1])
    metadata_path = Path(sys.argv[2])
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    from app import app, stop_running_engines

    def stop_job(_signum, _frame):
        stop_running_engines()
        os._exit(1)

    signal.signal(signal.SIGTERM, stop_job)
    signal.signal(signal.SIGXCPU, stop_job)

    data = MultiDict(manifest.get("form", []))
    handles = []
    try:
        for item in manifest.get("files", []):
            handle = open(item["path"], "rb")  # noqa: SIM115 - closed together after the request.
            handles.append(handle)
            data.add(item["field"], (handle, item["filename"], item["content_type"]))
        app.config["TESTING"] = False
        with app.test_client() as client:
            response = client.post(manifest["path"], data=data, content_type="multipart/form-data")
            body = response.get_data()
            Path(manifest["response_path"]).write_bytes(body)
            metadata = {
                "status": response.status_code,
                "headers": {
                    name: response.headers.get(name, "")
                    for name in ("Content-Type", "Content-Disposition")
                },
            }
            metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
            response.close()
    finally:
        for handle in handles:
            handle.close()


if __name__ == "__main__":
    main()
