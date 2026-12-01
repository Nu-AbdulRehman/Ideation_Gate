# M10 Scoring Model — Implementation

Owner: **Member 2** · Branch `feat/m10-*`

## Files
```
services/scorer/src/{routes.py, backends/{ollama.py, llamacpp.py}, prompt.py (shared with jobs/finetune), validate.py, fallback.py, config.py}
services/scorer/Modelfile.template   k8s/base/scorer/{deployment.yaml, service-ollama-host.yaml}
```

## Tasks
| # | Task | When |
|---|---|---|
| 1 | Stub `/score` using the agent model (so M9 can integrate) | Wed 09–12 |
| 2 | Shared `prompt.py` used by training and serving | Wed |
| 3 | Validation + retry + Groq fallback + metrics | Wed 09–12 |
| 4 | Ollama backend with imported fine-tuned GGUF; llamacpp backend | Thu 17–19 |
| 5 | Demo laptop: import Q8 into Ollama-CUDA; measure latency | Fri 20–21 (rehearsal) |

## Tests (replay)
Valid output passes; invalid JSON → retry → Groq fallback → logged; both fail → abstain (no
5xx); ids outside the evidence set dropped; prompt identical to training format (snapshot test).

## Done when
- [ ] Fine-tuned model serves `/score` on the cluster; fallback demonstrated once.
- [ ] Latency recorded for the comparison table.

## Cut if late
Serve the base model GGUF with the same API; report honestly.
