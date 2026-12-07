# Policies

| File | Policy | Information used |
|---|---|---|
| simple.py | `equal`, `proportional` | none / last observation |
| static_robust.py | `static_robust` (Ayoub '17, COMMA Eq. 3 style) | bounds only, fixed at t=0 |
| literature.py | `vmbuddies_like`, `comma_like` (simplified) | point estimates from history |
| ours.py | `ours`: **stub, our contribution** | bounds + history + remaining budget |

The clairvoyant oracle and the exact minimax references are in `solvers/minimax.py`.
