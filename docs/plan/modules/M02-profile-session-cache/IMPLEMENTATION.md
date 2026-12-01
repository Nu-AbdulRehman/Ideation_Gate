# M2 Profile, Session and Cache — Implementation

Owner: **Member 1** · Branch `feat/m2-*`

## Files
```
services/gateway/src/repositories/*.py   services/gateway/src/services/cache.py
services/gateway/migrations/ (Alembic)    k8s/base/postgres/ k8s/base/redis/ k8s/base/jobs/migrate.yaml
infra/postgres/init.sql (CREATE DATABASE app; CREATE DATABASE kb; CREATE EXTENSION vector)
```

## Tasks
| # | Task | When |
|---|---|---|
| 1 | Postgres (pgvector) + Redis in docker-compose with init.sql | Tue night |
| 2 | Postgres StatefulSet + PVC + Secret + Redis manifests | Wed 09–12 |
| 3 | Alembic setup + initial migration for all `app` tables | Thu 19–20 |
| 4 | Repositories (users, profiles, ideas, versions, verdicts, approvals) + tests | Thu 19–21 |
| 5 | `Cache` with versioned keys + hit flag + "never cache" rules + tests | Thu 21–22 |
| 6 | `migrate` Job and gateway initContainer wait | Thu 22–23 |

## Tests
Repository CRUD against the compose Postgres (fixture creates a temp schema); profile
version increments; cache key differs when any of profile/rubric/weights/engine version
changes; a failed validation is not cached; hit flag set.

## Done when
- [ ] `alembic upgrade head` from empty works; Job runs on the cluster.
- [ ] Cache hit visible in the UI badge and trace record.
- [ ] Layering: routes never import repositories directly.

## Cut if late
`conversations` table stored but not shown in the UI.
