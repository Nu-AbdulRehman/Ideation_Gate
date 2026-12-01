# verdict (M11 Verdict Engine)

Plain code with no model and no network beyond HTTP. It turns six evidence-backed dimension scores into **GO / PIVOT / NO-GO / INSUFFICIENT_EVIDENCE**, with a stability check and "what would make this GO" (D§5). The rules are in `config/verdict.yaml`, mounted as the `verdict-config` ConfigMap at `VERDICT_CONFIG_PATH` (default `/etc/verdict/verdict.yaml`).

| Endpoint | Purpose |
|---|---|
| `POST /verdict` | `VerdictInput` → `Verdict` (G§2.3 plus `gate_details`, `missing`, `flips`, `abstained`) |
| `POST /whatif` | `{verdict_input, change: {dimension, score}}` → recomputed `Verdict` |
| `POST /challenge-apply` | `{verdict_input, accepted_objections[]}` → `{verdict, applied, ignored}` |
| `GET /health`, `/ready` | `/ready` returns 503 naming `verdict-config` if the rules are missing or invalid |

```bash
cd services/verdict
pip install -r requirements.txt -e '.[test]'
ruff check . && mypy src && pytest --cov
docker build -t verdict:$(git rev-parse --short HEAD) .
```

Edge rules the PDFs leave open are in `docs/decisions/0002-m11-verdict-engine-edge-rules.md`.
