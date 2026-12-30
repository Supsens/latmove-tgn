from . import adapter as a

CAP = "192.0.2.11"


def test_ssh_uses_reported_address_only_and_loopback_not_attacker_host():
    row = ["Jun 25 15:36:16 ubuntu sshd[127]: Accepted password for nobody from 127.0.0.1 port 3003 ssh2",
           "Maintain Access", "Lateral Movement", "Benign", "APT"]
    e = a.ssh(row, CAP)
    assert e["timestamp"] == 1624635376 and e["source_host"] == e["destination_host"]
    assert e["success"] and e["label"] == 1 and e["authentication_type"] == "SSH"
    assert a.ssh([row[0].replace("127.0.0.1", "-"), *row[1:]], CAP) is None
    assert a.ssh([row[0].replace("Accepted password for", "session opened for"), *row[1:]], CAP) is None
    assert e["fingerprint"] == a.ssh([row[0],"foo","Benign","other","bar"], CAP)["fingerprint"]


def test_windows_embedded_tags_are_removed_and_missing_endpoint_not_inferred():
    msg = ("An account failed to log on.,Normal,Benign,Benign,None\n"
           "Network Information:\n Workstation Name: -\n Source Network Address: 192.0.2.19,Normal,Benign,Benign,None\n"
           " Authentication Package: NTLM\n Logon Type: 3")
    row = ["Audit Failure", "6/25/2021 3:36:16 PM","Microsoft-Windows-Security-Auditing","4625","Logon",
           msg,"Normal","Benign","Benign","None"]
    e = a.windows(row,CAP)
    assert not e["success"] and e["label"] == 0 and e["source_host"] != e["destination_host"]
    assert e["logon_type"] == "Network" and e["authentication_type"]=="NTLM"
    assert a.windows([*row[:5],msg.replace("192.0.2.19","-"),*row[6:]],CAP) is None
    assert a.windows([*row[:3],"4648",*row[4:]],CAP) is None


def test_dedup_by_crossfile_occurrence_and_quarantine_disagreement():
    e = {"fingerprint":"a","label":1,"timestamp":3}
    x = {"fingerprint":"b","label":1,"timestamp":3}
    rows, dupes, conflicts = a.merge_exports([[e,e,x],[e,{**x,"label":0}]])
    assert len(rows)==2 and dupes==1 and conflicts==1
    assert rows[0]["fingerprint"]==rows[1]["fingerprint"]=="a"


def test_input_cache_rejects_modified_rows(tmp_path):
    obj={"kind":"auth","cap":"192.0.2.5","rows":[],"metadata":{"git_blob":"abc"}}
    p=tmp_path/"processed.json"
    a.cache_write(p,obj)
    assert a.cache_read(p,"abc")==obj
    p.write_bytes(p.read_bytes().replace(b'"rows":[]',b'"rows":[{}]'))
    import pytest
    with pytest.raises(ValueError,match="cache"):
        a.cache_read(p,"abc")


def test_six_column_multiline_windows_export_has_explicit_embedded_publisher_labels():
    prefix=["Audit Success","6/25/2021 3:36:16 PM","Microsoft-Windows-Security-Auditing","4624","Logon"]
    msg="An account was successfully logged on.,Normal,Benign,Benign,None\nSource Network Address: 192.0.2.99"
    labeled=a.windows([*prefix,msg], CAP)
    assert labeled is not None and labeled["label"]==0
    assert labeled["fingerprint"] == a.windows([*prefix,msg,"Normal","Benign","Benign","None"], CAP)["fingerprint"]
    assert a.windows([*prefix,msg.replace(",Normal,Benign,Benign,None","")],CAP) is None
    assert a.windows([*prefix,msg,"Other","Lateral Movement","Benign","APT"], CAP) is None
