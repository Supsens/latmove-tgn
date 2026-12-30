import json

import pytest

from results_final_delivery.ssh_field_transfer import fox


def test_exact_one_based_labels_preserve_time_and_source_gate():
    rows = [
        "Jan 14 11:00:00 test sshd[31]: Accepted publickey for a from 192.0.2.1 port 4 ssh2",
        "Jan 15 11:00:00 test sshd[33]: Accepted publickey for b from 192.0.2.1 port 5 ssh2",
        "Jan 15 11:00:00 test sshd[35]: Failed password for c from 192.0.2.2 port 6 ssh2",
        "Jan 15 11:00:00 test sudo[12]: session opened",
    ]
    labels = (
        json.dumps({"line": 2, "labels": ["test-class"]})
        + "\n"
        + json.dumps({"line": 4, "labels": ["test-class"]})
    ).encode()
    events, count = fox.match("\n".join(rows).encode(), labels)
    assert [e[-1] for e in events] == [True, False]
    assert count["labeled_all_lines"] == 2 and count["eligible"] == 2


def test_misindexed_label_refused():
    with pytest.raises(ValueError):
        fox.match(b"one line", b'{"line":2,"labels":["class"]}')
