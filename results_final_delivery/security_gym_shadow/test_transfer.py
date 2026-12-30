import sqlite3
import numpy as np


def test_only_explicit_ssh_decisions_with_source_are_replayed():
    from results_final_delivery.security_gym_shadow.transfer import eligible
    db = sqlite3.connect(":memory:")
    db.execute("create table events (id integer, timestamp text, source text, raw_line text, src_ip text, is_malicious integer, campaign_id text)")
    vals = [(1,"auth_log","logger sshd[71]: Failed password for test from local","198.51.100.2",1,"one"),
            (2,"auth_log","sshd: Accepted publickey for test from local","198.51.100.2",0,None),
            (3,"auth_log","sshd[71]: pam_unix session opened","198.51.100.2",0,None),
            (4,"web_access","sshd: Failed password for test from local","198.51.100.2",1,"one"),
            (5,"auth_log","sshd: Failed password for test from local",None,1,"one"),
            (6,"auth_log","sshd: Failed password for test from local","not-ip",1,"one"),
            (7,"auth_log","sshd: Failed password for test from local","192.168.2.201",1,"one"),
            (8,"auth_log","sshd: note: Failed password for test from local","198.51.100.2",0,None)]
    db.executemany("insert into events values(?,?,?,?,?,?,?)",
                   [(i,"2025-04-01T00:00:01.123+00:00",s,r,ip,y,k) for i,s,r,ip,y,k in vals])
    f, y, campaigns, counts = eligible(db)
    assert f.height==3 and f["success"].to_list()==[False,True,False]
    assert f["source_host"][0]==f["source_host"][1] and f["source_host"][2]==f["destination_host"][2]
    assert "198.51.100.2" not in f["source_host"].to_list()
    assert f["timestamp"].n_unique()==1 and y.tolist()==[1,0,1]
    assert list(campaigns)==["one",None,"one"]
    assert counts==dict(auth_log_rows=7, unknown_decision=2, missing_or_invalid_source=2, invalid_label=0, eligible=3)


def test_rank_ties_and_unmatched_are_counted_at_original_cutoff():
    from results_final_delivery.security_gym_shadow.transfer import summarize
    y=np.array([1,0,1,0]); camps=np.array(["a",None,"b",None])
    metrics=summarize(y,camps,np.array([.8,.8,.5,.2]),np.array([1,1,0,0],bool))
    assert metrics["largest_tie"]==2 and metrics["distinct_scores"]==3
    assert (metrics["matches"],metrics["unmatched"],metrics["misses"],metrics["campaigns_matched"])==(1,1,1,1)


def test_independent_ap_integrates_grouped_equal_scores():
    from results_final_delivery.security_gym_shadow.verify import tied_ap
    assert abs(tied_ap(np.array([1,0,1]),np.array([.7,.7,.1]))-(.5*.5+.5*2/3)) < 1e-14
    assert tied_ap(np.array([0]),np.array([.5])) is None
