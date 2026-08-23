# Injected-chain path success (local demo slice)

LANL `redteam.txt` labels are mostly isolated auths (C17693). This experiment injects 5-hop PTH-style chains, mixes them with decoy edges, scores with the **local** TGN, then runs `reconstruct_path`.

- Trials: 20 × 5 hops
- Mean hop recall (injected edges in reconstructed path): **0.950**
- Full ordered chain recovered: **0.900**
- Mean TGN risk on injected hops: **0.441** vs decoys **0.030**

Use in the paper as a **second experiment** (analyst path), not as LANL red-team F1.
