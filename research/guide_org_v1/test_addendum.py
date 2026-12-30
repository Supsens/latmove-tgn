from research.guide_org_v1.addendum import render_tex


def test_paper_reproduces_measured_contrasts_and_handles_tie():
    base = dict(auroc=0.7, macro_ap=0.5, competitive_hits=4, competitive_reviewed=10, ap=0.6)
    comp = [dict(arm=k, **base) for k in ("history_xgb", "temporal_gnn")]
    contrast = dict(
        left="temporal_gnn", right="history_xgb", estimate=0.0, ci_lower=-0.05, ci_upper=0.03
    )
    ev = dict(
        comparison=comp,
        uncertainty=[contrast],
        incidents=70,
        positives=22,
        organizations=6,
        prevalence=22 / 70,
        macro_ap_organizations=5,
        lateral=[dict(arm="temporal_gnn", incidents=2, positives=1, reviewed=1, hits=0)],
    )
    cohort = [
        dict(
            split=s,
            observed_incidents="80",
            labeled_incidents="70",
            labeled_orgs="6",
            any_history="22",
        )
        for s in ("train", "validation", "test")
    ]
    tex = render_tex(ev, cohort)
    assert "0.6000" in tex and "-0.0500" in tex and "+0.0300" in tex
    assert "includes zero" in tex and "tied" in tex
    assert "Train & 80 & 70 & 6 & 22" in tex
    assert "@@" not in tex and tex.count(r"\begin{document}") == 1
