# 0004 — Plain SQL migrations instead of Alembic

| | |
|---|---|
| **Title** | Migration tool for the `app` (M2) and `kb` (M6) databases |
| **Status** | DECIDED (Member 1, 2026-12-02) |
| **Context** | D§4 M2 asks for migrations. The plan named Alembic, but no service uses an ORM: repositories are plain SQL through psycopg. |
| **Options** | (1) Alembic with `op.execute()` scripts. (2) Ordered `NNNN_name.sql` files applied by a 25-line runner (`libs/common/migrate.py`) that records each file in `schema_migrations`, in one transaction, under an advisory lock. (3) `CREATE TABLE IF NOT EXISTS` at service start. |
| **Decision** | (2). |
| **Why** | (1) adds SQLAlchemy and Alembic to two images only to run raw SQL, plus its own env.py and version-id files. (3) can't change an existing table and races when two replicas start. (2) is ordered, recorded, atomic, and safe under concurrent Jobs. |
| **Cost** | No auto-generated migrations and no down-migrations; a fix is a new forward file. |
| **AI use** | Drafted with Claude Code (`ponytail`); accepted. |
