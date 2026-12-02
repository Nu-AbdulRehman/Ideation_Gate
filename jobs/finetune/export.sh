#!/usr/bin/env bash
# Export a trained run to GGUF (M10t design §4, G§6.2):
#   merge adapter -> fp16 HF model -> GGUF f16 -> Q8_0 (GPU) and Q4_K_M (CPU) -> SHA256SUMS.
# Weights stay in runs/<name>/ (git-ignored) and go to a GitHub Release, never into git.
#
#   LLAMA_CPP=/path/to/llama.cpp ./export.sh runs/<name> [base-model-path]
# The base model is read from the run record runs/<name>.json, so the merge uses the model the
# adapter was trained on; pass a local copy of that model as the second argument to skip the
# download.
# LLAMA_CPP must hold convert_hf_to_gguf.py and build/bin/llama-quantize.
set -euo pipefail

RUN=${1:?usage: export.sh runs/<name> [base-model-path]}
RUN=${RUN%/}
[[ -f "$RUN.json" ]] || { echo "no run record $RUN.json" >&2; exit 1; }
BASE=${2:-$("${PYTHON:-python}" -c 'import json,sys; print(json.load(open(sys.argv[1]))["base"])' "$RUN.json")}
LLAMA_CPP=${LLAMA_CPP:?set LLAMA_CPP to a llama.cpp checkout with build/bin/llama-quantize}
PY=${PYTHON:-python}
NAME=$(basename "$RUN")
QUANT="$LLAMA_CPP/build/bin/llama-quantize"

[[ -d "$RUN/adapter" ]] || { echo "no adapter in $RUN/adapter" >&2; exit 1; }
[[ -x "$QUANT" ]] || { echo "missing $QUANT (build llama.cpp first)" >&2; exit 1; }

"$PY" "$(dirname "$0")/merge.py" --base "$BASE" --adapter "$RUN/adapter" --out "$RUN/merged"
"$PY" "$LLAMA_CPP/convert_hf_to_gguf.py" "$RUN/merged" --outtype f16 \
  --outfile "$RUN/scorer-$NAME-f16.gguf"
for q in Q8_0 Q4_K_M; do
  "$QUANT" "$RUN/scorer-$NAME-f16.gguf" "$RUN/scorer-$NAME-$q.gguf" "$q"
done
(cd "$RUN" && sha256sum scorer-"$NAME"-*.gguf > SHA256SUMS && cat SHA256SUMS)
cp "$RUN/SHA256SUMS" "$RUN.SHA256SUMS"  # committed next to the run record; the GGUFs are not
