"""Production process boundaries for DocOS."""

import ctypes
import os
import resource
import secrets
import select
import tempfile

from gunicorn.workers.sync import SyncWorker


# Workers import the app separately. Without one shared key, a form from one worker fails on another.
# Production still refuses to start without a configured key.
_production = os.environ.get("FLASK_ENV", "").lower() in {"production", "prod"} or os.environ.get("RENDER") or os.environ.get("RENDER_SERVICE_ID")
if not (_production or os.environ.get("DOCOS_SECRET_KEY") or os.environ.get("SECRET_KEY")):
    os.environ["DOCOS_SECRET_KEY"] = secrets.token_urlsafe(48)

bind = f"0.0.0.0:{os.environ.get('PORT', '5001')}"
workers = int(os.environ.get("DOCOS_WEB_WORKERS", "2"))


class PromptSyncWorker(SyncWorker):
    """Drop connections that send nothing, because each worker serves one connection at a time.

    Browsers open spare connections in advance. Without a proxy in front, one per worker would freeze the site.
    """

    def handle(self, listener, client, addr):
        if select.select([client], [], [], IDLE_CONNECTION_SECONDS)[0]:
            super().handle(listener, client, addr)
        else:
            client.close()


IDLE_CONNECTION_SECONDS = 2
worker_class = PromptSyncWorker
threads = 1
timeout = int(os.environ.get("DOCOS_WEB_TIMEOUT_SECONDS", "180"))
graceful_timeout = 20
keepalive = 5
max_requests = int(os.environ.get("DOCOS_WEB_MAX_REQUESTS", "100"))
max_requests_jitter = int(os.environ.get("DOCOS_WEB_MAX_REQUESTS_JITTER", "20"))
limit_request_line = 4094
limit_request_fields = 80
limit_request_field_size = 8190
accesslog = "-"
errorlog = "-"
worker_tmp_dir = os.environ.get("DOCOS_WORKER_TMP_DIR", tempfile.gettempdir())


def _disable_process_dumping():
    try:
        libc = ctypes.CDLL(None)
        libc.prctl(4, 0, 0, 0, 0)  # PR_SET_DUMPABLE
    except (AttributeError, OSError):
        pass


def on_starting(_server):
    _disable_process_dumping()


def post_fork(server, _worker):
    _disable_process_dumping()
    memory_mb = int(os.environ.get("DOCOS_WEB_WORKER_MEMORY_MB", "512"))
    try:
        memory_bytes = memory_mb * 1024 * 1024
        if hasattr(resource, "RLIMIT_AS"):
            resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))
        resource.setrlimit(resource.RLIMIT_NOFILE, (512, 512))
    except (OSError, ValueError) as exc:
        server.log.warning("Could not apply one or more DocOS worker limits: %s", exc)
