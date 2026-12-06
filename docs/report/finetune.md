## 8. Fine-tuning the scorer (M10t, G§6)

**Run.** Qwen2.5-1.5B-Instruct (revision 989aa79) with LoRA (r 16, alpha 32), fp16, on an RX 6700 XT. 340 training rows and 60 hand-checked test rows (30 per member, split by idea, no idea in both). 3 epochs, 117 steps, 5,000 s, final training loss 0.285. The merged model was exported to GGUF (f16 and Q8_0, 1.6 GB) and imported into Ollama as `scorer-lora`. The weights are not in git; the run record and checksums are in the submission folder.

**Evaluation (G§6.3), partial.** The full comparison on the 60 test rows did not finish before the deadline (the hosted model was not run at all). It was run on the **first 20 test rows only**, base against fine-tuned, with the same prompt and no gold label shown to either model:

| model | n | MAE | within 1 | valid JSON | errors | real ids | abstain agree | latency s |
|---|---|---|---|---|---|---|---|---|
| base (Qwen2.5-1.5B-Instruct) | 20 | 1.833 | 0.333 | 0.737 | 1 | 1.0 | 0.737 | 0.91 |
| fine-tuned (scorer-lora) | 20 | 0.600 | 0.700 | 1.0 | 0 | 1.0 | 0.600 | 1.55 |

The fine-tuned model is closer to the human scores (MAE 0.6 against 1.83) and always returns valid JSON, but it agrees less often on when to abstain (0.60 against 0.74). Twenty rows is too few to call this a reliable result. Its worst misses are cases where it scores 3 or 4 and the human gave 1 or 2 (for example demand_pain on idea_82e698427c43, human 2, model 4), which fits the skewed training labels. The hosted-model column is missing.

**Known limits.** The labelled rows are heavily skewed (for example `demand_pain` has only levels 2 and abstain in training), so the model is expected to over-predict those values. The test set was hand-checked by the two members only, with no third check.
