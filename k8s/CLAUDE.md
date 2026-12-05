# Kubernetes: diagnosis order

Moved from the root `CLAUDE.md` so it loads only when work touches this folder. The root file's HARD rules still apply.

- Diagnose cluster problems in this order, always: `kubectl get pods -n idea-validator` →
  `kubectl describe pod <name> -n idea-validator` (read Events) → `kubectl logs <pod>
  -n idea-validator` (add `--previous` for a crashed container).
