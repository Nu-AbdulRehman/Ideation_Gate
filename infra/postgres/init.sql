-- Runs once on an empty Postgres volume (compose and the StatefulSet's init ConfigMap).
-- One server, two databases (design §1 principle 5): `app` (M2) and `kb` (M6, pgvector).
CREATE EXTENSION IF NOT EXISTS vector;
CREATE DATABASE kb;
\connect kb
CREATE EXTENSION IF NOT EXISTS vector;
