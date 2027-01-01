"""Tests of the product side: reading real log formats, live logins, saved decisions and access rules. Run: python -m pytest prototype/tests"""
import csv, io, json, os, sys, tempfile, time, zipfile
import pytest
H = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."); sys.path.insert(0, H)
os.environ["TRAIL_HOME"] = tempfile.mkdtemp(prefix="trail-test-")
import network as net, server, sources as S                        # noqa: E402
from fastapi.testclient import TestClient                           # noqa: E402

PICO = os.path.join(H, "examples", "picodomain_zeek.zip")


def read(text, name="x.log", raw=None):
    p = os.path.join(tempfile.mkdtemp(), "f"); open(p, "wb").write(raw if raw is not None else text.encode("utf8"))
    return S.read_files([(p, name)], minimum=1)


XML = """<Event xmlns='http://schemas.microsoft.com/win/2004/08/events/event'><System><Provider Name='Microsoft-Windows-Security-Auditing'/><EventID>{id}</EventID><TimeCreated SystemTime='2026-12-20T09:15:02.1234567Z'/><Computer>FILES01.corp.local</Computer></System><EventData><Data Name='SubjectUserName'>FILES01$</Data><Data Name='TargetUserName'>{u}</Data><Data Name='TargetDomainName'>CORP</Data><Data Name='LogonType'>{lt}</Data><Data Name='AuthenticationPackageName'>{a}</Data><Data Name='WorkstationName'>{w}</Data><Data Name='IpAddress'>{ip}</Data></EventData></Event>"""


def ev(id=4624, u="asha", lt=3, a="NTLM", w="PC-07", ip="10.1.1.7"):
    return XML.format(id=id, u=u, lt=lt, a=a, w=w, ip=ip)


def test_windows_xml():
    rows, rep = read("<Events>" + ev() + ev(4625) + ev(a="Kerberos", w="-", u="ravi") + ev(u="SYSTEM", lt=5) + ev(lt=2, w="FILES01", ip="127.0.0.1") + "</Events>")
    assert [r[1:] for r in rows] == [("ASHA@CORP", "PC-07", "FILES01", "NTLM", "Network", True), ("ASHA@CORP", "PC-07", "FILES01", "NTLM", "Network", False), ("RAVI@CORP", "PC-07", "FILES01", "Kerberos", "Network", True)]
    assert abs(rows[0][0] - 1797758102.123) < 1 and sum(k["count"] for k in rep["skipped"]) == 2      # the address 10.1.1.7 was learned to be PC-07


def test_same_login_in_every_format():
    want = ("ASHA@CORP", "PC-07", "FILES01", "NTLM", "Network", True)
    beat = json.dumps({"@timestamp": "2026-12-20T09:15:02.123Z", "event": {"code": "4624", "outcome": "success"}, "winlog": {"computer_name": "FILES01.corp.local", "event_data": {"TargetUserName": "asha", "TargetDomainName": "CORP", "LogonType": "3", "WorkstationName": "PC-07", "IpAddress": "10.1.1.7", "AuthenticationPackageName": "NTLM"}}})
    msg = "An account was successfully logged on.\r\n\r\nSubject:\r\n\tSecurity ID:\t\tNULL SID\r\n\tAccount Name:\t\t-\r\n\tAccount Domain:\t\t-\r\n\r\nLogon Information:\r\n\tLogon Type:\t\t3\r\n\r\nNew Logon:\r\n\tAccount Name:\t\tasha\r\n\tAccount Domain:\t\tCORP\r\n\r\nNetwork Information:\r\n\tWorkstation Name:\tPC-07\r\n\tSource Network Address:\t10.1.1.7\r\n\r\nDetailed Authentication Information:\r\n\tAuthentication Package:\tNTLM\r\n"
    f = io.StringIO(); csv.writer(f).writerows([["TimeCreated", "Id", "MachineName", "Message"], ["12/20/2026 2:45:02 PM", 4624, "FILES01.corp.local", msg]])
    splunk = "_time,EventCode,ComputerName,Account_Name,Account_Domain,Workstation_Name,Logon_Type,Authentication_Package\n2026-12-20T09:15:02Z,4624,FILES01.corp.local,asha,CORP,PC-07,3,NTLM\n"
    for text in (beat + "\n" + beat, json.dumps({"hits": {"hits": [{"_source": json.loads(beat)}]}}, indent=1), json.dumps([json.loads(beat)]), f.getvalue(), splunk, "#TYPE Selected\n" + splunk):
        rows, _ = read(text)
        assert rows[0][1:] == want, text[:80]
    assert read("", raw=("<Events>" + ev() + "</Events>").encode("utf-16"))[0][0][1:] == want


def test_linux_zeek_lanl_and_names():
    rows, rep = read("Dec 20 09:15:02 web1 sshd[812]: Accepted publickey for deploy from 10.0.0.9 port 51122 ssh2\nDec 20 09:15:09 web1 sshd[813]: Failed password for invalid user admin from 10.0.0.9 port 51123 ssh2\nDec 20 09:15:10 web1 cron[1]: x\n")
    assert [r[1:] for r in rows] == [("DEPLOY", "10.0.0.9", "WEB1", "SSH publickey", "Network", True), ("ADMIN", "10.0.0.9", "WEB1", "SSH password", "Network", False)] and rep["unnamed"] == 1
    rows, _ = read("1,U1@DOM1,U1@DOM1,C1,C2,Kerberos,Network,LogOn,Success\n2,U1@DOM1,U1@DOM1,C1,C2,?,?,LogOff,Success\n")
    assert [r[:4] for r in rows] == [(1.0, "U1@DOM1", "C1", "C2")]
    assert S.host_names("10.0.0.9 jump # note\nbad line\n") == {"10.0.0.9": "jump"}


@pytest.mark.parametrize("text", ["", "hello", "a,b\n1,2\n", "{}", "[1,2]", "<Events></Events>", "<!DOCTYPE x [<!ENTITY a 'b'>]><Events/>", '{"a":', "time,user,source,destination\nyesterday,u,a,b\n"])
def test_bad_files_give_a_clear_message(text):
    with pytest.raises(S.LogError): read(text)


@pytest.fixture(scope="module")
def web():
    with TestClient(server.app, base_url="http://127.0.0.1:8070", client=("127.0.0.1", 9)) as c: yield c


def settle(c, sid=None):
    for _ in range(200):
        s = c.get("/api/state").json()
        if not s["playing"] and (sid is None or (s["network"] or {}).get("id") == sid): return s
        time.sleep(.05)
    raise AssertionError("not finished")


def test_only_this_computer(web):
    far = TestClient(server.app, base_url="http://127.0.0.1:8070", client=("10.0.0.8", 9))
    assert far.get("/api/state").status_code == 403 and far.post("/api/ingest", json=[]).status_code == 403
    assert web.get("/api/state", headers={"host": "evil.example"}).status_code == 403
    assert web.post("/api/budget", json=dict(per_day=5), headers={"origin": "https://evil.example"}).status_code == 403
    assert web.post("/api/ingest", json=[]).status_code == 401 and web.post("/api/load", json=dict(network="../..")).status_code == 404


def test_import_decisions_and_report(web):
    r = web.post("/api/import", files=[("files", ("office.csv", open(os.path.join(H, "examples", "office_logins.csv"), "rb")))], data=dict(name="Office <b>"))
    assert r.status_code == 200, r.text
    sid = r.json()["network"]; s = settle(web, sid); c = s["cases"][0]; u = f"/api/case/{c['id']}"
    web.post(u, json=dict(verdict="confirmed", note="Asked <script> =1+1"))
    page = web.get(u + "/report").text; assert "<script>" not in page and "Office &lt;b&gt;" in page and "Confirmed attack" in page
    assert "'=" not in web.get(u + "/csv").text and web.get("/api/cases.csv").status_code == 200
    web.post("/api/load", json=dict(network="lanl-quiet")); web.post("/api/load", json=dict(network=sid)); s = settle(web, sid)
    assert s["cases"][0]["verdict"] == "confirmed"                  # kept after the network was closed
    d = web.get(u).json(); pairs = {(p["cred"], p["src"]) for p in d["path"]}
    for a, m in pairs: assert web.post("/api/ignore", json=dict(account=a, machine=m)).status_code == 200
    s = settle(web); assert len(s["ignore"]) == len(pairs)
    for q in s["cases"]:                                            # other odd logins may still open a case, but expected ones add nothing to it
        assert q["evidence"] < c["evidence"] and all(p["e"] <= 1 for p in web.get(f"/api/case/{q['id']}").json()["path"] if (p["cred"], p["src"]) in pairs)
    for a, m in pairs: web.post("/api/ignore", json=dict(account=a, machine=m, remove=True))
    assert settle(web)["cases"][0]["evidence"] == c["evidence"]
    assert web.post("/api/inject", json=dict(strategy="admin_theft", hops=4, gap=60)).status_code == 200      # a drill on your own network
    web.post("/api/control", json=dict(action="finish")); s = settle(web); assert s["injected"][0]["hops"] == 4
    web.post("/api/control", json=dict(action="reset")); assert web.get("/api/state").json()["injected"] == []
    assert web.delete(f"/api/networks/{sid}").status_code == 200 and web.delete("/api/networks/lanl-quiet").status_code == 404


def test_live_logins_give_the_same_case_as_an_import(web):
    """PicoDomain: learn from the log up to a point, then send the rest as live raw Zeek records, out of names and with repeats."""
    z = zipfile.ZipFile(PICO); recs = sorted((json.loads(x) for n in z.namelist() for x in z.read(n).decode().splitlines()), key=lambda r: r["ts"])
    rows, _ = S.read_files([(PICO, "p.zip")]); cut = S.iso(rows[int(len(rows) * .9)][0]); first = [r for r in recs if r["ts"][:19] < cut[:19]]; rest = [r for r in recs if r["ts"][:19] >= cut[:19]]
    r = web.post("/api/import", files=[("files", ("first.json", "\n".join(map(json.dumps, first)).encode()))], data=dict(name="Pico")); assert r.status_code == 200, r.text
    sid = r.json()["network"]; before = settle(web, sid); assert web.post("/api/live/start", json=dict(network=sid)).status_code == 200
    key = {"authorization": "Bearer " + server.hub.set["token"]}; used = 0
    for i in range(0, len(rest), 40):
        a = web.post("/api/ingest", json=rest[i:i + 40], headers=key).json(); used += a["used"]
        assert web.post("/api/ingest", content="\n".join(map(json.dumps, rest[i:i + 40])), headers=key).json()["used"] == 0      # sent twice, counted once
    s = settle(web, sid); assert s["processed"] == before["processed"] + used and used > 50
    print([(c["title"], round(c["times"], 2)) for c in s["cases"]])
    assert not any(h[:3] == "10." for h in server.hub.eng.hid)      # addresses got the names learned earlier
    server.hub.live = server.hub.eng = server.hub.id = None; server.hub.wake()                    # restart
    e = server.hub.live; assert e.done == s["processed"] and len(e.cases) == len(s["cases"])
    web.post("/api/live/stop"); assert web.get("/api/state").json()["live"]["network"] is None


def test_pieces_do_not_change_the_result():
    """The same logins, checked at once, by 40 and by 1, give exactly the same evidence."""
    import numpy as np
    from engine import Engine
    rows, rep = S.read_files([(PICO, "p.zip")]); cut = int(len(rows) * .9); out = []
    sid = net.build(rows[:cut], "x", rep); off = None
    for step in (10 ** 6, 40, 1):
        e = Engine(net.folder(sid)); off = e.info["offset"]; e.step(e.info["t1"])
        new = [(r[0] - off, *r[1:4], net.manner(*r[4:7])) for r in rows[cut:]]
        for i in range(0, len(new), step): e.append(new[i:i + step]); e.step(e.info["t1"])
        out.append((e.A.copy(), sorted(c["id"] for c in e.cases)))
    assert all(np.allclose(out[0][0], a, rtol=1e-3) and out[0][1] == c for a, c in out[1:])


def test_start_from_nothing(web):
    """No log to import: the collector fills the inbox until there is enough to learn from."""
    key = {"authorization": "Bearer " + server.hub.set["token"]}; t = time.time() - 86400 * 7
    rows = [dict(time=t + i * 300, user=f"u{i % 9}", source=f"PC{i % 9}", destination=f"SRV{i % 4}", auth_type="Kerberos") for i in range(700)]
    web.post("/api/ingest", json=rows[:300], headers=key); assert web.post("/api/live/start", json=dict(network="inbox")).status_code == 422
    web.post("/api/ingest", json=rows[300:], headers=key); r = web.post("/api/live/start", json=dict(network="inbox")); assert r.status_code == 200, r.text
    assert r.json()["network"]["name"] == "My network" and settle(web)["processed"] == 280
