"""Job handlers. Each module registers its kinds with `tourmind_common.jobs.register` and is imported here.

Example (added by the issue that owns the job kind):

    from tourmind_common.jobs import Job, register

    @register("analyze_song")
    def analyze_song(job: Job) -> None: ...
"""
from . import media, songs  # noqa: F401
from . import songs  # noqa: F401

from . import radar  # noqa: F401,E402
