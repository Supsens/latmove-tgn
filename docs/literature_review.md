# Literature review: temporal graphs and lateral-movement detection

This note is for the related-work chapter. It covers **12 papers** with working links, what they actually measured, and how that compares to our Kaggle LANL run (TGN PR-AUC **0.028**, ROC-AUC **0.832**, F1 **0.026**, recall **0.37** at FPR **0.96%**).

**Do not mix numbers across papers.** Many report ~0.99 AUC on *link prediction* (will this edge exist?), not *red-team detection* (is this edge an attack?). Argus (IEEE S&P 2024) is the closest apples-to-apples warning: Euler can have AUC 0.98 with AP only 0.045 because of LANL imbalance.

---

## How the field is organized

1. **Data.** LANL Comprehensive Cyber-Security Events (Kent, 2015): 58 days, ~1.65B events, ~749 labeled red-team auths.
2. **Sequential logs (no graph).** LSTM next-event models (DeepLog).
3. **Static / heterogeneous graphs.** Log2vec, LMTracker, GraphSAGE.
4. **Discrete-time graphs (snapshots + RNN).** Euler, Argus.
5. **Continuous-time dynamic graphs.** TGAT, TGN, Jbeil.
6. **Path / causality systems (not always a GNN).** Hopper.

Our project sits in (5)+(6): a compact TGN scores time-stamped host–host edges, then a time-respecting walk reconstructs a path for the analyst UI.

---

## Paper summaries (12)

### 1. Kent — LANL dataset (2015)

- **Cite:** A. D. Kent, “Cybersecurity Data Sources for Dynamic Network Research,” *Dynamic Networks in Cybersecurity*, Imperial College Press, 2015. Dataset DOI: [10.17021/1179829](https://doi.org/10.17021/1179829)
- **Links:** [LANL page](https://csr.lanl.gov/data/cyber1/) · [OSTI](https://www.osti.gov/biblio/1179829) · [Imperial mirror](https://lanl.ma.ic.ac.uk/data/cyber1/)
- **What they did:** Released de-identified auth, flows, DNS, process, and `redteam.txt` from LANL’s internal network.
- **Outputs:** 58 days; 12,425 users; 17,684 computers; ~1.65B events. Red-team auths are the usual ground truth.
- **Use in our paper:** Cite as the data source. State we used auth + flows + redteam, red-team-host slice, later-campaign hold-out.

### 2. Hamilton, Ying, Leskovec — GraphSAGE (NIPS 2017)

- **Cite:** W. Hamilton, R. Ying, J. Leskovec, “Inductive Representation Learning on Large Graphs,” NeurIPS 2017.
- **Links:** [arXiv:1706.02216](https://arxiv.org/abs/1706.02216) · [NeurIPS PDF](https://proceedings.neurips.cc/paper/2017/file/5dd9db5e033da9c6fb5ba83c7a7ebea9-Paper.pdf)
- **What they did:** Inductive GNN: sample neighbors and aggregate (mean/LSTM/pool). No time.
- **Outputs:** Strong gains on citation/Reddit/PPI *node classification*, not IDS.
- **Use:** Our static GraphSAGE baseline. On Kaggle it had **higher ROC-AUC (0.877)** than TGN but **PR-AUC 0.002** — classic “easy negatives, weak rare-event ranking.”

### 3. Du et al. — DeepLog (CCS 2017)

- **Cite:** M. Du et al., “DeepLog: Anomaly Detection and Diagnosis from System Logs through Deep Learning,” ACM CCS 2017.
- **Links:** [ACM](https://dl.acm.org/doi/10.1145/3133956.3134015) · [PDF (Utah)](https://users.cs.utah.edu/~lifeifei/papers/deeplog.pdf) · [CCS copy](https://acmccs.github.io/papers/p1285-duA.pdf)
- **What they did:** LSTM predicts the next log key / parameters; deviation = anomaly. Workflow graphs for diagnosis.
- **Outputs:** High F-measures on HDFS/OpenStack *system logs* (often >90% in their tables). Not multi-host lateral movement.
- **Use:** Traditional “connection/log sequence, no enterprise graph” baseline in related work. Our XGBoost/IF play a similar role.

### 4. Xu et al. — TGAT (ICLR 2020)

- **Cite:** D. Xu et al., “Inductive Representation Learning on Temporal Graphs,” ICLR 2020.
- **Links:** [arXiv:2002.07962](https://arxiv.org/abs/2002.07962) · [OpenReview PDF](https://openreview.net/pdf?id=rJeW1yHYwH) · [code](https://github.com/StatsDLMathsRecomSys/Inductive-representation-learning-on-temporal-graphs)
- **What they did:** Temporal graph attention + Bochner time encoding; inductive embeddings as functions of time.
- **Outputs:** Transductive/inductive *link prediction* on Wikipedia/Reddit (AUC typically high 90s in the paper). Not LANL red-team.
- **Use:** Closest architectural cousin of TGN without a memory module. Future work: TGAT vs TGN on the same LANL slice.

### 5. Rossi et al. — TGN (ICML GRL workshop 2020)

- **Cite:** E. Rossi et al., “Temporal Graph Networks for Deep Learning on Dynamic Graphs,” ICML 2020 Graph Representation Learning workshop.
- **Links:** [arXiv:2006.10637](https://arxiv.org/abs/2006.10637) · [PDF](https://arxiv.org/pdf/2006.10637) · [official code](https://github.com/twitter-research/tgn)
- **What they did:** Continuous-time events; per-node **memory** (GRU) + message + temporal neighbors. Jodie/TGAT/DyRep as special cases.
- **Outputs:** SOTA transductive/inductive edge prediction on Wikipedia, Reddit, Twitter (e.g. Wikipedia transductive average precision around the high 90s in their tables — **social graphs, not attacks**).
- **Use:** This is our proposed encoder. Be explicit: we use a **compact** TGN (last-neighbor + memory), not the full Twitter sampler.

### 6. Liu et al. — Log2vec (CCS 2019)

- **Cite:** F. Liu et al., “Log2vec: A Heterogeneous Graph Embedding Based Approach for Detecting Cyber Threats within Enterprise,” ACM CCS 2019.
- **Links:** [DOI](https://doi.org/10.1145/3319535.3363224) · [ACM page](https://dl.acm.org/doi/10.1145/3319535.3363224)
- **What they did:** Heuristic heterogeneous graph over log relations → embedding → cluster malicious vs benign entries.
- **Outputs:** Authors report large gains vs HMM/deep baselines on several attack scenarios (including LANL-style enterprise logs in follow-on citations). Argus later lists Log2vec LANL AUC **~0.91** (from the original paper; no AP).
- **Use:** Static embedding + clustering; no streaming memory, no path UI.

### 7. King & Huang — Euler (NDSS 2022; TOPS 2023)

- **Cite:** I. J. King and H. H. Huang, “Euler: Detecting Network Lateral Movement via Scalable Temporal Graph Link Prediction,” NDSS 2022; extended in *ACM TOPS* 2023.
- **Links:** [NDSS PDF](https://ndss-symposium.org/wp-content/uploads/2022-107A-paper.pdf) · [NDSS DOI](https://doi.org/10.14722/ndss.2022.24107) · [TOPS](https://dl.acm.org/doi/10.1145/3588771) · [author PDF](https://isaiahjking.com/papers/EulerACM.pdf) · [code](https://github.com/iHeartGraph/Euler)
- **What they did:** Snapshot GNN + RNN (GCN/SAGE + GRU/LSTM); anomalous *link detection* on LANL auths. Stress **AP not AUC** under imbalance.
- **Outputs (LANL, TOPS Table 7, detection):** GCN+GRU AUC **0.991**, AP **0.052**, TPR ~86%, FPR ~0.57%, precision ~0.005. SAGE+LSTM AP **0.039**. They explicitly say high AUC with tiny precision.
- **Use:** Closest snapshot-GNN baseline story. Our GraphSAGE is the “no RNN” cousin. Our TGN PR-AUC **0.028** is in the same *order* as Euler AP (~0.02–0.05), not Jbeil’s 0.99.

### 8. Ho et al. — Hopper (USENIX Security 2021)

- **Cite:** G. Ho et al., “Hopper: Modeling and Detecting Lateral Movement,” USENIX Security 2021.
- **Links:** [USENIX page](https://www.usenix.org/conference/usenixsecurity21/presentation/ho) · [PDF](https://www.usenix.org/system/files/sec21-ho.pdf) · [arXiv:2105.13442](https://arxiv.org/abs/2105.13442)
- **What they did:** Login graph + **causal path inference** + rules/anomaly score. Not a TGN. Private 15-month enterprise logins (~780M).
- **Outputs:** **94.5%** detection on 300+ simulated LM scenarios + one red team; **&lt;9 alerts/day** (vs ~8× FPs for prior SOTA at same detection).
- **Use:** Motivates *paths* and *alerts per day*, which our UI does. We cannot copy their numbers (different data). Cite as the path-centric analyst goal.

### 9. Khoury et al. — Jbeil (IEEE S&P 2024)

- **Cite:** J. Khoury et al., “Jbeil: Temporal Graph-Based Inductive Learning to Infer Lateral Movement in Evolving Enterprise Networks,” IEEE S&P 2024.
- **Links:** [DOI](https://doi.org/10.1109/SP54263.2024.00009) · [open PDF (NSF PAR)](https://par.nsf.gov/servlets/purl/10540681) · [LSU record](https://repository.lsu.edu/eecs_pubs/2360/) · [code](https://github.com/surender08/Jbeil)
- **What they did:** TGN-style encoder on **authentication timed events**; inductive LM *link prediction*; threat-sample augmentation.
- **Outputs:** LANL **AUC 99.73%**, **recall 99.25%** predicting LM paths with 30% nodes/edges unseen; ~99% AUC inductive/transductive.
- **Caveat for our paper:** This is largely **self-supervised link/path prediction with attack augmentation**, not the same as scoring 212 red-team edges in 607k test events. Do **not** write “we underperform Jbeil’s 99% F1.” Write: different task and label protocol.

### 10. Xu, Shu, Li — Argus (IEEE S&P 2024)

- **Cite:** J. Xu, X. Shu, Z. Li, “Understanding and Bridging the Gap Between Unsupervised Network Representation Learning and Security Analytics,” IEEE S&P 2024.
- **Links:** [DOI](https://doi.org/10.1109/SP54263.2024.00012) · [PDF](https://c0ldstudy.github.io/commons/papers/SP2024_paper118.pdf) · [blog](https://c0ldstudy.github.io/posts/GSA/) · [code](https://github.com/C0ldstudy/Argus)
- **What they did:** Show generic UNRL-GSAs look good on AUC and fail on **average precision** on noisy LANL. Propose Argus: discrete temporal graphs, MPNN with **edge features**, AP loss, community-aware decoder. Auth + flows + redteam.
- **Outputs (LANL):** Argus AP **0.3227**, AUC **0.998**, precision **0.217**, recall **0.827**, FPR **0.0005**. Euler re-run AP **0.0448**, AUC 0.981. Isolation Forest AP **~0.0003**.
- **Use:** Best paper to cite when explaining **our F1 0.026 and IF PR-AUC ~0**. Their Table 12 is the comparison template. Our PR-AUC 0.028 is below Argus 0.32 (they optimize AP loss + richer encoder); it is **above** their IF/Log2vec-style non-GSA numbers and in Euler’s ballpark.

### 11. Chen et al. — LMTracker (Neurocomputing 2022)

- **Cite:** (LMTracker) “Lateral movement path detection based on heterogeneous graph embedding,” *Neurocomputing*, 2022.
- **Links:** [ScienceDirect](https://www.sciencedirect.com/science/article/abs/pii/S0925231221018646) · [ACM entry](https://dl.acm.org/doi/10.1016/j.neucom.2021.12.026)
- **What they did:** Heterogeneous graph from logs+traffic → path embeddings → autoencoder anomaly scores. Evaluated on LANL and CERT insider data.
- **Outputs:** Authors report ROC-AUC **up to ~0.95** on those datasets (path-level, unsupervised).
- **Use:** Another path-output system. Static-ish hetero graph vs our streaming TGN.

### 12. Ho / Entente context — federated GNIDS (2025, optional)

- **Cite:** “Entente: Cross-silo Intrusion Detection on Network Log Graphs with Federated Learning,” arXiv 2025.
- **Link:** [arXiv HTML](https://arxiv.org/html/2503.14284v2)
- **What they did:** Federated training wrapping Euler and Jbeil on LANL/OpTC/Pivoting.
- **Outputs:** On LANL with Jbeil, AP/AUC often **>0.9** in link-prediction mode; with Euler *edge classification of hundreds of red-team events*, **AP stays low** for all FL methods.
- **Use:** Independent confirmation: **red-team classification AP is hard**; Jbeil-style link prediction AP is not the same problem.

---

## Side-by-side (honest)

| Work | Venue | LANL-related output | Same task as us? |
| --- | --- | --- | --- |
| DeepLog | CCS 2017 | High F1 on HDFS sequences | No (single-host logs) |
| GraphSAGE | NeurIPS 2017 | Node class. benchmarks | Architecture only |
| Log2vec | CCS 2019 | ~0.91 AUC (cited) | Partial (static embed) |
| TGAT / TGN | ICLR/ICML 2020 | ~0.9+ AP on Wikipedia/Reddit | No (not attacks) |
| Hopper | Sec 2021 | 94.5% det., &lt;9 alerts/day | Paths yes; private data |
| Euler | NDSS/TOPS | AUC ~0.99, **AP ~0.02–0.05** | Yes (rare edges) |
| LMTracker | 2022 | AUC ~0.95 (their protocol) | Paths; different labels |
| Jbeil | S&P 2024 | AUC **0.997**, recall **0.99** | No (LM link pred. + aug.) |
| Argus | S&P 2024 | **AP 0.32**, FPR 0.0005 | Closest (rare red-team) |
| **This project (Kaggle)** | — | ROC 0.83, **PR-AUC 0.028**, F1 0.026, rec. 0.37 | Our protocol |

---

## What to add to make *our* paper better

Priority order for a 4th-year report / IEEE-style draft:

1. **Related work that explains metric mismatch.** One subsection: “Why 0.99 AUC in Jbeil/Euler is not 0.99 F1 here.” Quote Argus on AUC vs AP. Put our PR-AUC next to Euler AP (~0.045) not Jbeil 99%.

2. **Precision–recall curve figure** (not only ROC). Argus/Euler argue ROC lies. We already have `roc1.png`; add a PR plot from Kaggle scores if you still have `tgn_test_scores` or re-score.

3. **Operating-point table like Argus Table 5:** TP, FP, precision, recall, FPR, AP. We already have this in `metrics1.csv` (TGN 79 TP, 5820 FP). Put **that** in the paper body.

4. **Alerts-per-day / delay** (Hopper-style). Translate 5820 FP on the test window into a rough “alerts per day” so a viva panel can feel it. Detection delay 494s is already a plus; say it.

5. **Path evaluation on injected chains**, not LANL `redteam.txt` connectivity. Hopper and LMTracker are scored on **paths**. Our labels are isolated auths (~95% involve C17693). Report path success on the **injected 5-hop demo** as a separate experiment.

6. **Name the TGN simplifications** (last-neighbor memory, 4 epochs, slice of red-team hosts). Call it a compact TGN IDS prototype, not “we beat S&P 2024.”

7. **If time: one Argus-like training trick** — AP-oriented loss or much lower FPR target (0.05% not 5%). That is the most plausible way to move PR-AUC toward Euler/Argus without claiming a new architecture.

8. **Second dataset (OpTC) or TGAT ablation** — only if you have weeks left. Not required to pass; it is distinction-level.

9. **Do not** add a balanced-test F1 table as the main result. Optional appendix: “balanced train, imbalanced test.”

10. **Limitations paragraph:** one red-team campaign; foothold host C17693 dominates labels; 14k-node slice not full 17k computers; compact TGN; no causal user inference (Hopper).

---

## Suggested related-work paragraph (short)

> Prior IDS work either models logs as sequences (DeepLog) or as static graphs (Log2vec, GraphSAGE). Snapshot GNN–RNN stacks such as Euler show that **average precision**, not AUC, is the right LANL metric (AP ≈ 0.05 despite AUC ≈ 0.99). Argus further shows unsupervised GSAs that ignore edge features collapse on LANL (IF AP ≈ 0) and raises AP to 0.32 with attack-aware encoders. Continuous-time models (TGAT, TGN) and Jbeil apply temporal GNNs to authentication graphs, but Jbeil’s ~0.99 AUC is reported for inductive *link/path prediction* with threat augmentation, which is not interchangeable with ranking a few hundred red-team edges. Hopper reconstructs login *paths* and reports alerts/day on private data. We follow TGN memory on LANL auth+flow edges, compare against XGBoost, Isolation Forest, and static GraphSAGE under a time-respecting rare-event protocol, and expose a reconstructed hop path in an analyst console.

---

## BibTeX stubs

```bibtex
@misc{kent2015cyberdata,
  author = {Alexander D. Kent},
  title = {Comprehensive, Multi-Source Cyber-Security Events},
  year = {2015},
  howpublished = {Los Alamos National Laboratory},
  doi = {10.17021/1179829}
}
@inproceedings{hamilton2017graphsage,
  title={Inductive Representation Learning on Large Graphs},
  author={Hamilton, William L. and Ying, Rex and Leskovec, Jure},
  booktitle={NeurIPS},
  year={2017}
}
@inproceedings{du2017deeplog,
  title={DeepLog: Anomaly Detection and Diagnosis from System Logs through Deep Learning},
  author={Du, Min and Li, Feifei and Zheng, Guineng and Srikumar, Vivek},
  booktitle={ACM CCS},
  year={2017}
}
@inproceedings{xu2020tgat,
  title={Inductive Representation Learning on Temporal Graphs},
  author={Xu, Da and Ruan, Chuanwei and Korpeoglu, Evren and Kumar, Sushant and Achan, Kannan},
  booktitle={ICLR},
  year={2020}
}
@inproceedings{rossi2020tgn,
  title={Temporal Graph Networks for Deep Learning on Dynamic Graphs},
  author={Rossi, Emanuele and Chamberlain, Ben and Frasca, Fabrizio and Eynard, Davide and Monti, Federico and Bronstein, Michael},
  booktitle={ICML Workshop on Graph Representation Learning},
  year={2020}
}
@inproceedings{liu2019log2vec,
  title={Log2vec: A Heterogeneous Graph Embedding Based Approach for Detecting Cyber Threats within Enterprise},
  author={Liu, Fucheng and Wen, Yu and Zhang, Dongxue and Jiang, Xihe and Xing, Xinyu and Meng, Dan},
  booktitle={ACM CCS},
  year={2019}
}
@inproceedings{king2022euler,
  title={Euler: Detecting Network Lateral Movement via Scalable Temporal Graph Link Prediction},
  author={King, Isaiah J. and Huang, H. Howie},
  booktitle={NDSS},
  year={2022}
}
@inproceedings{ho2021hopper,
  title={Hopper: Modeling and Detecting Lateral Movement},
  author={Ho, Grant and Dhiman, Mayank and Akhawe, Devdatta and Paxson, Vern and Savage, Stefan and Voelker, Geoffrey M. and Wagner, David},
  booktitle={USENIX Security},
  year={2021}
}
@inproceedings{khoury2024jbeil,
  title={Jbeil: Temporal Graph-Based Inductive Learning to Infer Lateral Movement in Evolving Enterprise Networks},
  author={Khoury, Joseph and Klisura, Dorde and Zanddizari, Hadi and De La Torre Parra, Gonzalo and Najafirad, Peyman and Bou-Harb, Elias},
  booktitle={IEEE Symposium on Security and Privacy},
  year={2024}
}
@inproceedings{xu2024argus,
  title={Understanding and Bridging the Gap Between Unsupervised Network Representation Learning and Security Analytics},
  author={Xu, Jiacen and Shu, Xiaokui and Li, Zhou},
  booktitle={IEEE Symposium on Security and Privacy},
  year={2024}
}
```
