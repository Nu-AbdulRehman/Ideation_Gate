| model | n | MAE | within 1 | valid JSON | usable | errors | real ids | abstain agree | latency s | $/score |
|---|---|---|---|---|---|---|---|---|---|---|
| base | 20 | 1.833 | 0.333 | 0.737 | 1.0 | 1 | 1.0 | 0.737 | 0.91 | 0.0 |
| finetuned | 20 | 0.6 | 0.7 | 1.0 | 1.0 | 0 | 1.0 | 0.6 | 1.55 | 0.0 |

Worst misses (model score vs human score):
- base: idea_df60b357ddab/feasibility human 5.0 model 0.5; idea_379fd921deae/competition human 4.0 model 0.5; idea_77c6d8039ab0/feasibility human 4.0 model 0.5; idea_3c1194aaa5d2/feasibility human 4.0 model 0.5; idea_c5992f455be4/competition human 2.0 model 0.5
- finetuned: idea_82e698427c43/demand_pain human 2.0 model 4.0; idea_1e7985cfdac2/differentiation human 1.0 model 3.0; idea_0160f8209e06/differentiation human 2.0 model 4.0; idea_c5992f455be4/competition human 2.0 model 2.0; idea_66a311261b8d/competition human 2.0 model 2.0
