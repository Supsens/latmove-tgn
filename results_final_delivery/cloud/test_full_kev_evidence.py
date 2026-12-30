from pathlib import Path
import importlib.util
import pytest


def test_partial_or_wrong_count_never_yields_full_scorecard():
    code = Path(__file__).with_name("audit_full_kev.py")
    assert code.exists(), "missing full-result gate"
    spec = importlib.util.spec_from_file_location("full_kev",code)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for receipt in ({"status":"partial","rows":{"validation":18109,"test":90000}},
                    {"status":"complete","rows":{"validation":18109,"test":89999}}):
        with pytest.raises(ValueError):
            mod.full_gate(receipt, "external")
    mod.full_gate({"status":"complete","rows":{"validation":18109,"test":90000}}, "external")
