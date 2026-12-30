import pytest

from scripts.rushan_shadow import decode_capture, gitblob


def test_duplicates_preserved_times_floor_identifiers_and_labels_excluded():
    header = 'timestamp,src_ip,dst_ip,service,username,outcome,attack_type,label\n'
    b = (header + '2026-01-01T00:00:01.111Z,a,b,ssh,u,failure,c,malicious\n'
         + '2026-01-01T00:00:01.331Z,b,b,web,u,success,z,benign\n').encode()
    f, labels = decode_capture(b, gitblob(b))
    assert labels == [1, 0] and f.height == 2 and f['timestamp'][0] == f['timestamp'][1]
    assert f['destination_host'][0] == f['source_host'][1] != f['source_host'][0]
    assert 'label' not in f.columns and 'attack_type' not in f.columns and 'username' not in f.columns
    assert f['success'].to_list() == [False, True] and not any(x == 'a' for x in f['source_host'])
    with pytest.raises(ValueError,match='identity'):
        decode_capture(b,'wrong')
