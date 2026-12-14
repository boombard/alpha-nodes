"""Alembic environment for the sources migration set (see lensgraph.db.migrate)."""

from lensgraph.db.migrate import run_online

run_online()
