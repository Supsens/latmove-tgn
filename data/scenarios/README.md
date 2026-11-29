# Controlled scenario dataset

This tracked CSV is a deterministic synthetic fixture for standalone adapter and
metric tests. It supplies complete three-hop RDP, SMB, and WinRM paths, but the
production experiment matrix and `run_project.ps1` do not load it. No generated
paper result contains controlled-scenario or held-out-technique metrics. It is
retained as an optional future protocol asset and is never represented as LANL
data or production traffic.
