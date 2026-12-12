"""TourMind Python worker.

Skeleton only: the `jobs` queue loop (SELECT ... FOR UPDATE SKIP LOCKED) and the handler registry come in #4.
"""
import json
import logging
import shutil
import signal
import time

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("worker")

_running = True


def _stop(*_):
    global _running
    _running = False


def main() -> None:
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    log.info(json.dumps({"event": "worker_started", "ffmpeg": shutil.which("ffmpeg") is not None}))
    while _running:
        time.sleep(1)
    log.info(json.dumps({"event": "worker_stopped"}))


if __name__ == "__main__":
    main()
