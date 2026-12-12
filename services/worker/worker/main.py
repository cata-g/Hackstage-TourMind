"""TourMind Python worker: runs the jobs from the `jobs` table (Tour Memory and the agents).

Job handlers register themselves with `@register("<kind>")` in `worker/handlers/`.
"""
import json
import logging
import os
import shutil
import signal
import threading

from tourmind_common import jobs

from worker import handlers  # noqa: F401  (imports the handler modules, which register themselves)

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("worker")

_stop = threading.Event()


def main() -> None:
    signal.signal(signal.SIGTERM, lambda *_: _stop.set())
    signal.signal(signal.SIGINT, lambda *_: _stop.set())
    log.info(json.dumps({"event": "worker_started", "ffmpeg": shutil.which("ffmpeg") is not None,
                         "kinds": sorted(jobs.HANDLERS)}))
    jobs.run_forever(os.environ["DATABASE_URL"], should_stop=_stop.is_set)
    log.info(json.dumps({"event": "worker_stopped"}))


if __name__ == "__main__":
    main()
