"""Generate beginner YouTube guide and literature-review PDFs for this project."""

from __future__ import annotations

import textwrap
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"

A4 = (8.27, 11.69)
MARGIN = 0.62
NAVY = "#0f2744"
TEAL = "#0e7490"
INK = "#1c1917"
MUTED = "#57534e"
RULE = "#d6d3d1"


def _new_page() -> tuple:
    fig = plt.figure(figsize=A4)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    fig.patch.set_facecolor("white")
    ax.add_patch(
        plt.Rectangle((0, 0.965), 1, 0.035, transform=ax.transAxes, color=NAVY, clip_on=False)
    )
    return fig, ax


def _footer(ax, page: int, total: int, doc: str) -> None:
    ax.plot([MARGIN, 1 - MARGIN], [0.045, 0.045], color=RULE, lw=0.6)
    ax.text(MARGIN, 0.028, doc, fontsize=8, color=MUTED, va="center")
    ax.text(1 - MARGIN, 0.028, f"{page} / {total}", fontsize=8, color=MUTED, ha="right", va="center")


def _heading(ax, y: float, text: str, size: float = 14) -> float:
    ax.text(MARGIN, y, text, fontsize=size, fontweight="bold", color=NAVY, va="top")
    return y - 0.038


def _body(ax, y: float, text: str, *, width: int = 92, size: float = 9.4, color: str = INK, leading: float = 0.0165) -> float:
    for line in textwrap.wrap(text, width=width):
        if y < 0.07:
            break
        ax.text(MARGIN, y, line, fontsize=size, color=color, va="top")
        y -= leading
    return y - 0.006


def _bullet(ax, y: float, text: str, *, width: int = 88) -> float:
    lines = textwrap.wrap(text, width=width)
    if not lines:
        return y
    ax.text(MARGIN, y, "•", fontsize=10, color=TEAL, va="top")
    x = MARGIN + 0.028
    ax.text(x, y, lines[0], fontsize=9.2, color=INK, va="top")
    y -= 0.0162
    for line in lines[1:]:
        ax.text(x, y, line, fontsize=9.2, color=INK, va="top")
        y -= 0.0162
    return y - 0.004


def _link(ax, y: float, label: str, url: str) -> float:
    ax.annotate(
        label,
        xy=(MARGIN + 0.028, y),
        xycoords="axes fraction",
        fontsize=8.4,
        color="#1d4ed8",
        va="top",
        url=url,
        annotation_clip=False,
    )
    ax.text(MARGIN + 0.028, y - 0.014, url, fontsize=7.2, color=MUTED, va="top")
    return y - 0.034


def _save(pdf: PdfPages, fig, ax, page: int, total: int, doc: str) -> None:
    _footer(ax, page, total, doc)
    pdf.savefig(fig)
    plt.close(fig)


def write_youtube(path: Path) -> None:
    blocks = _youtube_content()
    figs = _render_blocks(blocks, header="Beginner YouTube guide  ·  latmove-tgn")
    with PdfPages(path) as pdf:
        total = len(figs)
        for i, (fig, ax) in enumerate(figs, start=1):
            _save(pdf, fig, ax, i, total, "Beginner YouTube guide  ·  latmove-tgn")


def write_lit_review(path: Path) -> None:
    blocks = _lit_content()
    figs = _render_blocks(blocks, header="Literature review  ·  latmove-tgn")
    with PdfPages(path) as pdf:
        total = len(figs)
        for i, (fig, ax) in enumerate(figs, start=1):
            _save(pdf, fig, ax, i, total, "Literature review  ·  latmove-tgn")


def _render_blocks(blocks: list[dict], *, header: str) -> list[tuple]:
    figs: list[tuple] = []
    fig, ax = _new_page()
    y = 0.92
    if blocks and blocks[0].get("cover"):
        cover = blocks[0]
        ax.text(MARGIN, 0.90, cover.get("kicker", ""), fontsize=9, color=TEAL, fontweight="bold", va="top")
        ax.text(
            MARGIN,
            0.855,
            cover["title"],
            fontsize=17.5,
            fontweight="bold",
            color=NAVY,
            va="top",
            linespacing=1.22,
        )
        y = 0.74
        for para in cover.get("paras", []):
            y = _body(ax, y, para)
            y -= 0.004
        for b in cover.get("bullets", []):
            y = _bullet(ax, y, b)
        figs.append((fig, ax))
        blocks = blocks[1:]
        fig, ax = _new_page()
        y = 0.92

    for block in blocks:
        if y < 0.22:
            figs.append((fig, ax))
            fig, ax = _new_page()
            y = 0.92
        if block.get("h"):
            if y < 0.28:
                figs.append((fig, ax))
                fig, ax = _new_page()
                y = 0.92
            y = _heading(ax, y, block["h"], size=block.get("hsize", 13))
        for para in block.get("paras", []):
            if y < 0.14:
                figs.append((fig, ax))
                fig, ax = _new_page()
                y = 0.92
            y = _body(ax, y, para)
        for b in block.get("bullets", []):
            if y < 0.12:
                figs.append((fig, ax))
                fig, ax = _new_page()
                y = 0.92
            y = _bullet(ax, y, b)
        for lab, url in block.get("links", []):
            if y < 0.12:
                figs.append((fig, ax))
                fig, ax = _new_page()
                y = 0.92
            y = _link(ax, y, lab, url)
        y -= 0.012
    figs.append((fig, ax))
    return figs


def _youtube_content() -> list[dict]:
    return [
        {
            "cover": True,
            "kicker": "STUDY PACK  ·  MAJOR PROJECT",
            "title": "YouTube path: understand this\nproject from scratch",
            "paras": [
                "Repository: latmove-tgn (Temporal Graph Neural Network prototype for detecting unusual authentication edges that may indicate lateral movement).",
                "Watch in this order. Each video is paired with the part of the codebase it unlocks. Click titles in a PDF reader that supports links (Adobe, Chrome, Edge).",
            ],
            "bullets": [
                "Goal: explain the problem, the LANL data, the five models, the metrics, and the dashboard — not to become a GNN researcher in one sitting.",
                "Paper numbers live in results/. The live “Launch lateral attack” page is a jury demo; do not cite those scores as LANL results.",
                "After the videos, read docs/getting-started.md in this repo.",
            ],
        },
        {
            "h": "1. What is lateral movement?",
            "paras": [
                "After an attacker gets onto one machine, they often steal or reuse credentials and authenticate to other hosts. Those hops are lateral movement (MITRE ATT&CK tactic TA0008). This project treats each authentication as a directed, timestamped edge between computers and asks whether that edge is rare given history.",
            ],
            "links": [
                (
                    "MITRE Corporation: MITRE ATT&CK Framework (official, 4 min)",
                    "https://www.youtube.com/watch?v=Yxv1suJYMI8",
                ),
                (
                    "MyDFIR: Detecting Lateral Movement — SOC analyst view (auth logs)",
                    "https://www.youtube.com/watch?v=Aa62g-8HC4Y",
                ),
                (
                    "Read (not video): CrowdStrike — What is Lateral Movement?",
                    "https://www.crowdstrike.com/en-us/cybersecurity-101/cyberattacks/lateral-movement/",
                ),
                (
                    "Read (not video): MITRE ATT&CK tactic TA0008",
                    "https://attack.mitre.org/tactics/TA0008/",
                ),
            ],
        },
        {
            "h": "2. Machine learning you need before graphs",
            "paras": [
                "You only need intuition: a model maps inputs to a score; training adjusts weights; classification on rare attacks is not like balanced homework datasets. Precision, recall, F1, ROC, and average precision (AP) show up in the dashboard. This project leads with AP because red-team authentications are extremely rare compared with normal logons.",
            ],
            "links": [
                ("3Blue1Brown: But what is a neural network?", "https://www.youtube.com/watch?v=aircAruvnKk"),
                ("StatQuest: Confusion matrix", "https://www.youtube.com/watch?v=Kdsp6soqA7o"),
                ("StatQuest: ROC and AUC", "https://www.youtube.com/watch?v=4jRBRDbJemM"),
                ("StatQuest: Sensitivity and specificity (precision/recall companion)", "https://www.youtube.com/watch?v=vP06aMoz4v8"),
            ],
        },
        {
            "h": "3. Graphs and GraphSAGE (static graph baseline)",
            "paras": [
                "A graph is nodes (hosts) plus edges (authentications). GraphSAGE learns a vector for each node by sampling and aggregating neighbors. In this repo it is the static-graph baseline: it sees structure, not a full TGN-style memory of time. Mapping: src/latmove_tgn/models/graphsage.py and Stanford CS224W.",
            ],
            "links": [
                ("Stanford CS224W: Introduction to Graph Neural Networks (Jure Leskovec)", "https://www.youtube.com/watch?v=F3PgltDzllc"),
                ("Stanford CS224W: GraphSAGE (layer / inductive embeddings)", "https://www.youtube.com/watch?v=247Mkqj_wRM"),
            ],
        },
        {
            "h": "4. Sequences: GRU (time without a full graph)",
            "paras": [
                "A GRU is a recurrent network that reads a sequence and keeps a hidden state. Here it is the sequential baseline: authentication events as a time series, without TGN memory + graph neighborhood updates. Mapping: src/latmove_tgn/models/gru.py. The original GRU paper is Cho et al., 2014 (see the literature-review PDF).",
            ],
            "links": [
                ("Illustrated Guide to LSTM and GRU (Michael Phi)", "https://www.youtube.com/watch?v=8HyCNIVRbSU"),
            ],
        },
        {
            "h": "5. Isolation Forest (traditional anomaly baseline)",
            "paras": [
                "Isolation Forest isolates rare points with random trees: outliers tend to need fewer splits. This project uses it as a classical ML baseline on hand-built past-only features (not graph message passing). Mapping: Isolation Forest via the model registry and scikit-learn. Paper: Liu, Ting, and Zhou, ICDM 2008.",
            ],
            "links": [
                ("Isolation Forest intuition (short algorithm walkthrough)", "https://www.youtube.com/watch?v=i3e-eAJ17Dk"),
                (
                    "scikit-learn user guide (read after the video; not YouTube)",
                    "https://scikit-learn.org/stable/modules/outlier_detection.html",
                ),
            ],
        },
        {
            "h": "6. Temporal Graph Networks (the main model)",
            "paras": [
                "TGN (Rossi et al., 2020) maintains a memory per node and updates it as events arrive, with time encoding and a graph embedding module. This repo’s research constraint is score-before-observe: an event is scored with memory as it existed before that event is written back. Mapping: src/latmove_tgn/models/tgn.py. Ablations drop time encoding, memory, or edge features so you can see which piece actually helps.",
            ],
            "links": [
                ("Emanuele Rossi: Temporal Graph Networks (author talk)", "https://www.youtube.com/watch?v=W1GvX2ZcUmY"),
                ("Stanford CS224W: Representation learning on dynamic graphs", "https://www.youtube.com/watch?v=RU9uTa_-ZOw"),
                ("Temporal Graph Networks from scratch (implementation-oriented)", "https://www.youtube.com/watch?v=OstnUeqoKLg"),
            ],
        },
        {
            "h": "7. Tools used to run this repository",
            "paras": [
                "Python trains models (PyTorch / PyTorch Geometric). FastAPI serves saved runs. Next.js is the dashboard. You do not need to master all three before training; watch these when you open start_app.ps1.",
            ],
            "links": [
                ("PyTorch official: Introduction to PyTorch (Beginner Series, video 1)", "https://www.youtube.com/watch?v=IC0_FRiX-sw"),
                ("codebasics: FastAPI tutorial for beginners", "https://www.youtube.com/watch?v=Wr1JjhTt1Xg"),
                ("Vercel: Next.js Conf keynote introducing the App Router (Next.js 13)", "https://www.youtube.com/watch?v=NiknNI_0J48"),
            ],
        },
        {
            "h": "8. Map videos → this repo (checklist)",
            "bullets": [
                "Problem + ATT&CK → why auth edges matter; LANL redteam.txt.gz are labels, not a full kill-chain.",
                "Metrics videos → dashboard AP vs F1; F1 can be 0 at tiny alert budgets even when ranking is useful.",
                "GraphSAGE / GRU / Isolation Forest / TGN videos → five methods in the comparison table.",
                "FastAPI + Next.js → /research replays immutable artifacts; / is the live demo for talks.",
                "Next reading: docs/getting-started.md, docs/results-guide.md, docs/dataset-protocol.md.",
                "Literature chapter: use the companion PDF in this folder, not video titles as citations.",
            ],
        },
        {
            "h": "Suggested weekend schedule",
            "bullets": [
                "Session A (2–3 h): lateral movement + 3Blue1Brown + confusion matrix / ROC.",
                "Session B (3 h): CS224W GNN intro + GraphSAGE lecture.",
                "Session C (2 h): GRU illustration + Isolation Forest short video.",
                "Session D (3 h): Rossi TGN talk + CS224W dynamic graphs; skim tgn.py.",
                "Session E (2 h): FastAPI + Next.js overviews; start_app.ps1 and click through /research.",
            ],
        },
    ]


def _lit_content() -> list[dict]:
    return [
        {
            "cover": True,
            "kicker": "MAJOR PROJECT  ·  LITERATURE REVIEW DRAFT",
            "title": "Literature review: temporal graphs\nfor lateral-movement detection",
            "paras": [
                "This chapter-style review supports the latmove-tgn prototype: event-level detection of suspicious authentications on the public LANL Comprehensive, Multi-Source Cyber-Security Events corpus, comparing a Temporal Graph Network with transparent and neural baselines under a chronological, leakage-controlled protocol.",
                "Cite the primary sources below in your thesis/report. Do not treat this PDF as a published paper; it is a structured draft aligned with the repository in docs/references.bib.",
            ],
        },
        {
            "h": "1. Problem setting",
            "paras": [
                "Lateral movement denotes post-compromise activity in which an adversary authenticates from an already controlled host to additional systems, often with stolen or reused credentials. MITRE ATT&CK groups this behaviour under tactic TA0008 (Lateral Movement), with techniques such as remote services and use of valid accounts. Detection is difficult because the same protocols (for example Windows authentication) carry both legitimate administration and attacker hops, and because labeled attacks are rare relative to benign logons.",
                "Enterprise telemetry can be viewed as a temporal graph: computers (and sometimes users) are nodes; authentications are timestamped directed edges. Ranking anomalous edges, rather than classifying balanced i.i.d. rows, matches how a security operations workflow actually spends analyst time (a small alert budget).",
            ],
        },
        {
            "h": "2. Dataset: LANL cyber security events",
            "paras": [
                "Kent (2015) released the Los Alamos National Laboratory (LANL) Comprehensive, Multi-Source Cyber-Security Events data, including a large authentication log (auth.txt) and a much smaller red-team file that marks a subset of authentications associated with a documented exercise. The corpus is widely used because it is public, long-running, and includes both background traffic and labeled red-team events. It does not provide complete attack-path ground truth or family-level technique labels for every hop; event-level joins to redteam.txt are the honest evaluation target for a first paper.",
                "This project therefore evaluates event ranking on a documented chronological subset of LANL authentications, with strict time splits and past-only features. Full 58-day processing is optional infrastructure, not a requirement to state a valid subset result. Official landing page: https://csr.lanl.gov/data/cyber1/",
            ],
        },
        {
            "h": "3. Classical anomaly detection on tabular features",
            "paras": [
                "Before graph neural models, host-pair frequencies and unsupervised outlier detectors were (and remain) strong, interpretable baselines. Pair rarity scores an authentication by how seldom that source–destination pair has been observed in the past — a transparent “first-time / rare-pair” heuristic that operators already understand.",
                "Isolation Forest (Liu, Ting, and Zhou, ICDM 2008) isolates observations with random recursive partitions; anomalies tend to require shorter path lengths in the resulting trees. In security applications it is attractive because it is unsupervised, scales to high-dimensional feature vectors, and is implemented in scikit-learn (Pedregosa et al., 2011). Its limitation on authentication graphs is representational: the model never sees neighborhood structure or a streaming node memory unless those ideas are flattened into hand-engineered features. This project keeps Isolation Forest as a baseline on causal (past-only) features so that any TGN gain must beat a standard detector, not only a straw man.",
            ],
        },
        {
            "h": "4. Sequence models: GRUs",
            "paras": [
                "Cho et al. (2014) introduced the Gated Recurrent Unit (GRU) as a simpler recurrent encoder than LSTM for sequential data. Authentication streams are sequences: a model can learn that a host’s recent logon pattern is more informative than a static feature snapshot. GRUs (and LSTMs) have been used widely in intrusion detection on flows and logs. They capture time but, used as a per-event or per-node sequence without message passing, they do not explicitly aggregate the current graph neighborhood. The GRU baseline in latmove-tgn therefore tests “time without a full dynamic graph inductive bias.”",
            ],
        },
        {
            "h": "5. Graph representation learning: GraphSAGE",
            "paras": [
                "Hamilton, Ying, and Leskovec (NeurIPS 2017) proposed GraphSAGE: inductive node embeddings obtained by sampling and aggregating features from a node’s local neighborhood. Unlike transductive matrix factorizations, GraphSAGE can embed unseen nodes — relevant when new hosts appear in enterprise graphs. Static GraphSAGE, however, typically treats the graph as a snapshot (or a coarse series of snapshots). Authentication graphs change at event granularity; collapsing time can hide the difference between a pair that was common last month and a pair that is new this hour. GraphSAGE in this repository is the structural, largely static, neural baseline against which TGN is compared.",
            ],
        },
        {
            "h": "6. Temporal Graph Networks",
            "paras": [
                "Rossi, Chamberlain, Frasca, Eynard, Monti, and Bronstein (2020) proposed Temporal Graph Networks (TGNs) for deep learning on continuous-time dynamic graphs. Core ideas include a memory state per node, a mechanism to update memory from events, time encoding, and an embedding module that combines memory with graph neighborhood information. TGN is a natural fit for authentication telemetry: each logon is an event that should both (a) be scored as possibly anomalous and (b) update what the model believes about the two hosts — but not in the reverse order if one is doing causal detection.",
                "This project’s implementation follows that event-time setting and adds an explicit research constraint: score-before-observe. Features, memories, and embeddings used to score event t must not already include event t. Ablations (no time encoding, no memory, no edge features) are included because prior work shows that “TGN” as a label is not a single inductive bias; components can help or hurt on a given dataset.",
            ],
        },
        {
            "h": "7. Graph and temporal methods for lateral movement",
            "paras": [
                "Security research has increasingly framed lateral movement as graph inference. Bowman, Saklayen, Khoury, et al. (RAID 2020) studied unsupervised graph AI for detecting lateral movement in computer networks, showing that graph structure can surface hops that look locally normal as isolated rows. Subsequent industrial and academic systems combine authentication graphs with anomaly scores or learned embeddings.",
                "Khoury, Klisura, Zanddizari, De La Torre Parra, Najafirad, and Bou-Harb (IEEE Symposium on Security and Privacy, 2024) present Jbeil: temporal graph-based inductive learning to infer lateral movement on evolving enterprise authentication graphs, also evaluated on LANL. Jbeil is a closely related recent system in the same problem family (temporal graphs, lateral movement, inductive setting). This prototype is narrower: it is a reproducible comparison of TGN versus named baselines on LANL event labels, with immutable artifacts and a replay dashboard, not a claim of a new state-of-the-art detector on every public LM benchmark.",
            ],
        },
        {
            "h": "8. Evaluation practice (why AP, not only F1)",
            "paras": [
                "Class-imbalanced detection papers that report only accuracy or a single F1 at an arbitrary threshold are easy to misread. With alert budgets of tens to thousands of alerts per million events, F1 can be zero even when the ranking of red-team edges is better than chance. Average precision (area under the precision–recall curve) summarises ranking quality without committing to one operating point. Thresholds in this project are fit on validation alert rates (for example 10 / 100 / 1,000 alerts per million) and frozen before test, which is closer to an SOC capacity constraint than maximising test F1.",
                "Sommer and Paxson’s caution about machine learning for intrusion detection (outside the closed world; see their 2010 IEEE S&P paper) still applies: network attack detection overfits to the labeled exercise, and results must not be over-generalised from one red-team period. This review therefore treats LANL numbers as evidence about this corpus and protocol, not as a universal ranking of TGN versus GRU.",
            ],
        },
        {
            "h": "9. Positioning of this work",
            "paras": [
                "Relative to the literature, latmove-tgn contributes an engineering-and-evaluation artefact rather than a new named architecture: (i) official LANL acquisition and streaming parse; (ii) chronological splits and leakage audits; (iii) a shared scoring contract across Pair Rarity, Isolation Forest, GRU, GraphSAGE, and TGN; (iv) TGN ablations; (v) immutable hashed runs and a regenerable results package; (vi) a dashboard that replays those runs. The scientific claim is allowed to be negative or mixed: if GRU or an ablation wins on mean AP, that result is kept.",
            ],
            "bullets": [
                "In scope: event-level LANL red-team ranking; subset sizes documented in configs.",
                "Out of scope as paper evidence: live demo F1 on a synthetic office graph; fabricated TGN superiority.",
                "Related systems (Jbeil, RAID 2020 graph LM, ATT&CK TA0008) belong in the related-work section as problem cousins, not as numbers copied into the results table.",
            ],
        },
        {
            "h": "10. Primary references (use these in the report)",
            "paras": [
                "Kent, A. D. (2015). Comprehensive, Multi-Source Cyber-Security Events. Los Alamos National Laboratory. https://csr.lanl.gov/data/cyber1/",
                "Rossi, E., Chamberlain, B., Frasca, F., Eynard, D., Monti, F., & Bronstein, M. (2020). Temporal Graph Networks for Deep Learning on Dynamic Graphs. arXiv:2006.10637. https://arxiv.org/abs/2006.10637",
                "Hamilton, W. L., Ying, R., & Leskovec, J. (2017). Inductive Representation Learning on Large Graphs. NeurIPS. https://arxiv.org/abs/1706.02216",
                "Liu, F. T., Ting, K. M., & Zhou, Z.-H. (2008). Isolation Forest. IEEE ICDM.",
                "Cho, K., van Merriënboer, B., Gulcehre, C., Bahdanau, D., Bougares, F., Schwenk, H., & Bengio, Y. (2014). Learning Phrase Representations using RNN Encoder–Decoder for Statistical Machine Translation. EMNLP.",
                "MITRE. ATT&CK tactic TA0008: Lateral Movement. https://attack.mitre.org/tactics/TA0008/",
                "Bowman, B., Laprade, C., Ji, Y., & Huang, H. H. (2020). Detecting Lateral Movement in Enterprise Computer Networks with Unsupervised Graph AI. RAID. https://www.usenix.org/conference/raid2020/presentation/bowman",
                "Khoury, J., Klisura, D., Zanddizari, H., De La Torre Parra, G., Najafirad, P., & Bou-Harb, E. (2024). Jbeil: Temporal Graph-Based Inductive Learning to Infer Lateral Movement in Evolving Enterprise Networks. IEEE Symposium on Security and Privacy. https://doi.org/10.1109/SP54263.2024.00009",
                "Sommer, R., & Paxson, V. (2010). Outside the Closed World: On Using Machine Learning for Network Intrusion Detection. IEEE Symposium on Security and Privacy.",
                "Fey, M., & Lenssen, J. E. (2019). Fast Graph Representation Learning with PyTorch Geometric. ICLR Workshop. https://arxiv.org/abs/1903.02428",
                "Repository BibTeX for the implemented stack: docs/references.bib (Kent, Rossi, Hamilton, Liu, Cho, Pedregosa, Fey).",
            ],
        },
        {
            "h": "11. Suggested structure for your submitted literature review",
            "bullets": [
                "Introduction: TA0008 + why authentication graphs.",
                "Dataset literature: Kent 2015 and known LANL limitations.",
                "Baselines: rarity, Isolation Forest, GRU, GraphSAGE.",
                "Dynamic GNNs: TGN 2020 and CS224W-style dynamic graph lectures as pedagogy only.",
                "Security-specific LM graphs: RAID 2020, Jbeil 2024.",
                "Evaluation: imbalance, AP, alert budgets, Sommer & Paxson caveats.",
                "Gap: reproducible, ablation-honest TGN comparison on a documented LANL subset with frozen artifacts — the gap this project fills.",
            ],
        },
    ]


def main() -> None:
    DOCS.mkdir(parents=True, exist_ok=True)
    yt = DOCS / "beginner-youtube-guide.pdf"
    lit = DOCS / "literature-review.pdf"
    write_youtube(yt)
    write_lit_review(lit)
    print(f"Wrote {yt}")
    print(f"Wrote {lit}")


if __name__ == "__main__":
    main()
