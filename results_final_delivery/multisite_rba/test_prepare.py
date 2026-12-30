import io
import zipfile

import pytest

from results_final_delivery.multisite_rba.prepare import normalize


HEADER = 'Login Timestamp,IP Address,Login Successful,Is Account Takeover,Is Attack IP,User ID\n'


def test_prefix_extends_tied_second_and_does_not_parse_sentinel_labels():
    data = HEADER + (
        '2020-02-03 12:00:00.500,10.1.2.3,True,False,True,secret\n'
        '2020-02-03 12:00:01.001,10.1.2.4,False,True,False,secret\n'
        '2020-02-03 12:00:01.999,10.1.2.3,True,False,True,secret\n'
        '2020-02-03 12:00:02,10.1.2.4,invalid,invalid,invalid,secret\n'
    )
    events, labels = normalize(io.StringIO(data), min_rows=2)
    assert events.columns == ['event_id', 'timestamp', 'source_host', 'destination_host',
                              'authentication_type', 'logon_type', 'success']
    assert events['event_id'].to_list() == [1, 2, 3]
    assert events['timestamp'].to_list() == [1580731200, 1580731201, 1580731201]
    assert events['source_host'].to_list() == ['rba-src-1', 'rba-src-2', 'rba-src-1']
    assert events['destination_host'].to_list() == ['rba-sso'] * 3
    assert events['success'].to_list() == [True, False, True]
    assert labels.to_dict(as_series=False) == {'event_id': [1, 2, 3], 'label': [0, 1, 0],
                                              'attack_ip_proxy': [1, 0, 1]}


def test_missing_sentinel_cannot_prove_complete_terminal_second():
    data = HEADER + '2020-02-03 12:00:00,10.1.2.3,True,False,True,x\n'
    with pytest.raises(ValueError, match='boundary'):
        normalize(io.StringIO(data), min_rows=1)


def test_backward_seconds_fail_closed():
    data = HEADER + ('2020-02-03 12:00:01,10.1.2.3,True,False,True,x\n'
                     '2020-02-03 12:00:00,10.1.2.4,True,False,False,x\n')
    with pytest.raises(ValueError, match='chronology'):
        normalize(io.StringIO(data), min_rows=1)


def test_skips_licensed_zip_metadata_not_an_alternate_dataset():
    from results_final_delivery.multisite_rba.prepare import extract_csv

    archive = io.BytesIO()
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr('LICENSE', 'CC BY 4.0')
        z.writestr('README.md', 'Official release')
        z.writestr('images/', '')
        z.writestr('images/login-overview.png', b'not inspected')
        z.writestr('rba-dataset.csv', HEADER)
    assert extract_csv(archive.getvalue()) == ('rba-dataset.csv', HEADER.encode())
