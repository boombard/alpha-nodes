"""Postgres access shared by the run index and the source store (milestone M14).

`engine` builds SQLAlchemy engines and checks the server version; `migrate` applies the Alembic
baselines. See documentation/design/core/artifact-store.md (Run index on Postgres) and
documentation/design/core/source-store.md (Storage).
"""
