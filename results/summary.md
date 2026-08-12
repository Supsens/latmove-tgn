# Generated findings

- Best mean F1: gru (0.0224).
- Best mean average precision: tgn_no_edge_features (0.1822).
- Lowest false alerts per million label-0 (unlabelled) test events: rarity (0.00).
- Comparison target: 1000 validation alerts per million.
- TGN mean AP: 0.0513; strongest primary baseline (gru): 0.1344; difference: -0.0831.
- TGN AP confidence interval separated above that baseline: false.
- The generated runs do not establish a confidence-separated TGN F1 advantage.

These statements are generated from immutable run artifacts. They are not manually
edited to favour a model. Label-0 is the false-alert denominator and does not mean
confirmed benign. LANL has no complete path truth; reconstructed alert sequences
are exploratory and unvalidated.
