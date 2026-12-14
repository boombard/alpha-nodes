"""Alembic environment for the finance migration set (see lensgraph.db.migrate)."""

from lensgraph.db.migrate import run_online

run_online()
