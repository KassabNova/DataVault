"""Background jobs and scheduler (E0 R6). Importing this package registers
every job handler."""
from app.jobs import handlers  # noqa: F401
