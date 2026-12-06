"""The read-only local web server: store access, generic routes, change notices, glossary snapshots.

See documentation/design/frontend.md, Server. `access`, `generic`, `sse` and `glossary` are generic
(no finance imports); the finance routes live in `alpha_nodes.web.finance.routes` and `app`
assembles both.
"""
