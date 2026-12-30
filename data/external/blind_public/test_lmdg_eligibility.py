import importlib.util
from pathlib import Path


def test_non_auth_labels_and_attempts_are_not_confirmed_logins(tmp_path):
    target = Path(__file__).resolve().parents[3] / 'scripts' / 'blind_public_adapter.py'
    assert target.exists(), 'LMDG source eligibility audit not yet implemented'
    spec = importlib.util.spec_from_file_location('audit', target)
    audit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(audit)
    (tmp_path / 'Host-WorkStation-A_Log-Security_Sc-1_Ver-1_Tri-2_Stp-1_StpSucc-1.csv').write_text(
        'RecordId,EventID,TimeCreated\n1,4688,2024-10-31T19:23:28\n2,4648,2024-10-31T19:23:29\n3,4625,2024-10-31T19:23:30\n')
    (tmp_path / 'Host-WorkStation-B_Log-Security_Sc-1_Ver-1_Tri-2_Stp-2_StpSucc-1.csv').write_text(
        'RecordId,EventID,TimeCreated\n9,4624,2024-10-31T20:23:28\n')
    result = audit.inventory(tmp_path)
    assert (result['step_files'], result['labeled_rows'], result['unique_trials']) == (2, 4, 1)
    assert result['success_logon_ids'] == 1
    assert result['failure_logon_ids'] == 1
    assert result['explicit_credential_attempt_ids'] == 1
    assert result['has_directed_host_pairs'] is False
