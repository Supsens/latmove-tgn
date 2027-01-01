"""Reads real login logs and turns them into one simple form: who logged in, from which machine, to which machine, when and how.

Supported: Windows Security log (.evtx, XML, CSV exports), Winlogbeat / Elastic / Splunk / Sentinel exports (JSON or CSV),
Linux sshd logs, Zeek kerberos / ntlm / rdp / ssh logs, the LANL format, and any CSV with time, user, source and destination.
Nothing here leaves the computer.
"""
import csv, gzip, io, json, os, re, subprocess, sys, tempfile, zipfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import datetime, timezone

ALIAS = {
    "time": "time timestamp @timestamp _time ts timecreated timegenerated datetime date eventtime event_time event.created date_and_time systemtime _timestamp",
    "user": "credential user username user.name targetusername targetuser account account_name accountname source_user src_user winlog.event_data.targetusername event_data.targetusername user_name login client targetaccount",
    "domain": "domain targetdomainname user.domain winlog.event_data.targetdomainname event_data.targetdomainname account_domain domainname src_user_domain",
    "src": "source src source_host src_host source_computer src_computer workstationname workstation workstation_name winlog.event_data.workstationname event_data.workstationname source.domain source_workstation from hostname source_machine",
    "src_ip": "source_ip src_ip ipaddress source.ip winlog.event_data.ipaddress event_data.ipaddress id.orig_h source_network_address client_ip sourceip sourceaddress source_address",
    "dst": "destination dst destination_host dest dest_host dst_host destination_computer dst_computer computer computer_name computername winlog.computer_name host.name machinename server destination.domain to dvc host server_nb_computer_name destination_machine",
    "dst_ip": "destination_ip dest_ip dst_ip destination.ip id.resp_h destinationip destinationaddress",
    "event": "eventid event_id event.code winlog.event_id eventcode event_code",
    "logon": "logon_type logontype winlog.event_data.logontype event_data.logontype winlog.logon.type logon",
    "auth": "auth_type authentication_type authenticationpackagename authentication_package winlog.event_data.authenticationpackagename event_data.authenticationpackagename auth_method",
    "ok": "outcome success event.outcome status result action successful",
    "message": "message event_message description",
}
ALIAS = {k: v.split() for k, v in ALIAS.items()}
LOGON = {"2": "Interactive", "3": "Network", "4": "Batch", "5": "Service", "7": "Unlock", "8": "NetworkCleartext", "9": "NewCredentials", "10": "RemoteInteractive", "11": "CachedInteractive"}
SYSTEM = {"", "-", "SYSTEM", "ANONYMOUS LOGON", "LOCAL SERVICE", "NETWORK SERVICE", "N/A", "NULL"}
LOCAL = {"", "-", "127.0.0.1", "::1", "LOCALHOST", "N/A", "NULL", "LOCAL", "0.0.0.0"}
IP = re.compile(r"^(\d{1,3}(\.\d{1,3}){3}|[0-9a-fA-F:]*:[0-9a-fA-F:.]+)$")
SSH = re.compile(r"^(?P<t>\w{3}\s+\d+\s[\d:]{8}|\d{4}-\d\d-\d\dT\S+)\s(?P<h>\S+)\ssshd(?:-session)?(?:\[\d+\])?:\s(?P<r>Accepted|Failed)\s(?P<m>\S+)\sfor\s(?:invalid user\s)?(?P<u>\S*)\sfrom\s(?P<ip>\S+)")
HINT = ("Each login needs a time, a user, a source machine and a destination machine. "
        "TRAIL reads Windows Security logs (.evtx, XML, CSV, JSON), Linux sshd logs, Zeek logs, and any CSV with those four columns.")


class LogError(ValueError):
    pass


# ---------- small cleaners ----------
def machine(x):
    x = str(x or "").strip().strip("\\").strip('"')
    x = x[7:] if x.lower().startswith("::ffff:") else x
    return x if IP.match(x) else x.split(".")[0].upper()


def account(user, domain=""):
    user, domain = str(user or "").strip().strip('"'), str(domain or "").strip()
    if "\\" in user:
        domain, user = user.split("\\", 1)
    elif "@" in user:
        user, domain = user.split("@", 1)
    elif "/" in user:                                             # Zeek kerberos: client/REALM
        user, domain = user.split("/", 1)
    domain = "" if domain in ("-", "N/A") else domain.split(".")[0].upper()
    return (user.upper() + (f"@{domain}" if domain else "")) if user.upper() not in SYSTEM and not re.match(r"(?i)(dwm|umfd)-\d+$", user) else ""


DATES = ("%m/%d/%Y %I:%M:%S %p", "%m/%d/%Y %H:%M:%S", "%m/%d/%Y %H:%M", "%d-%m-%Y %H:%M:%S", "%Y/%m/%d %H:%M:%S", "%d/%b/%Y:%H:%M:%S %z", "%b %d, %Y @ %H:%M:%S.%f", "%d-%m-%Y %H:%M", "%d-%m-%Y %I:%M:%S %p")


def when(x, day_first=False):
    """Seconds since 1970, or seconds from the start of the log when the log uses small numbers. Times without a zone are local."""
    if isinstance(x, (int, float)):
        return x / 1000 if x > 1e11 else float(x)
    x = str(x).strip().strip('"')
    try:
        v = float(x); return v / 1000 if v > 1e11 else v
    except ValueError:
        pass
    m = re.match(r"^/Date\((\d+)\)/$", x)                          # PowerShell JSON
    if m:
        return int(m[1]) / 1000
    try:
        return datetime.fromisoformat(re.sub(r"(\.\d{6})\d+", r"\1", x).replace("Z", "+00:00")).timestamp()
    except ValueError:
        pass
    for f in DATES:
        try:
            return datetime.strptime(x, f.replace("%m/%d", "%d/%m") if day_first else f).timestamp()
        except ValueError:
            continue
    m = re.match(r"^(\w{3})\s+(\d+)\s([\d:]{8})$", x)              # syslog has no year: take the latest one that is not in the future
    if m:
        now = datetime.now()
        for y in (now.year, now.year - 1):
            try:
                t = datetime.strptime(f"{y} {m[1]} {m[2]} {m[3]}", "%Y %b %d %H:%M:%S")
            except ValueError:
                continue
            if (t - now).total_seconds() < 86400:
                return t.timestamp()
    raise ValueError(f"cannot read the time {x[:40]!r}")


# ---------- one record -> one login ----------
def flatten(d, pre=""):
    out = {}
    for k, v in d.items():
        k = f"{pre}{k}"
        if isinstance(v, dict):
            out.update(flatten(v, k + "."))
        elif v is not None and not isinstance(v, list):
            out[k.strip().lower().replace(" ", "_")] = v
    return out


def unwrap(d):
    for k in ("_source", "result"):
        if isinstance(d.get(k), dict):
            d = d[k]
    return d


def from_message(text):
    """Windows writes a readable message. Event Viewer and Get-WinEvent CSV exports often contain only that."""
    grab = lambda part, key: (re.search(rf"{key}:\s*([^\r\n\t]*)", part) or [None, ""])[1].strip()
    fail = "failed to log on" in text
    who = re.split(r"New Logon:|Account For Which Logon Failed:", text, maxsplit=1)
    who = who[1] if len(who) > 1 else text
    return dict(user=grab(who, "Account Name"), domain=grab(who, "Account Domain"), src=grab(text, "Workstation Name"), src_ip=grab(text, "Source Network Address"),
                logon=grab(text, "Logon Type"), auth=grab(text, "Authentication Package"), event="4625" if fail else "4624")


class Reader:
    """Collects logins and remembers what was skipped and why, so the import can be explained."""

    def __init__(self, names=None, known=None):
        self.rows, self.skipped, self.seen, self.day_first = [], Counter(), 0, False
        self.fixed = {ip: machine(n) for ip, n in (names or {}).items()}
        self.known = known or {}                                 # address -> name from earlier logs of this network
        self.learned = defaultdict(Counter)                       # address -> machine names seen with it

    def add(self, rec):
        self.seen += 1
        r = {k: v for k, v in flatten(rec).items() if v != ""}
        g = {f: next((r[a] for a in al if a in r), "") for f, al in ALIAS.items()}
        msg = str(g["message"])
        if "Logon Type:" in msg and not g["user"]:
            g.update({k: v for k, v in from_message(msg).items() if v})
        ev = str(g["event"]).split(".")[0].strip()
        if ev and ev not in ("4624", "4625") and ev.isdigit() and len(ev) == 4:
            self.skipped["not a login event"] += 1; return
        if g["ok"] == "" and isinstance(r.get("server_nb_computer_name"), str):
            g["ok"] = True
        src, sip, dst, dip = machine(g["src"]), machine(g["src_ip"]), machine(g["dst"]), machine(g["dst_ip"])
        for name, ip in ((src, sip), (dst, dip)):
            if IP.match(ip) and name and not IP.match(name) and ip not in LOCAL:
                self.learned[ip][name] += 1
        src = sip if src in LOCAL else src; dst = dip if dst in LOCAL else dst
        if "id.orig_h" in r and IP.match(sip):                    # network sensors see addresses; the name map fills in names later
            src = sip; dst = dip or dst
        u = account(g["user"], g["domain"])
        if not g["time"] and g["time"] != 0:
            self.skipped["no time"] += 1; return
        if not u:
            self.skipped["no user, or a built-in system account"] += 1; return
        if not dst or dst in LOCAL:
            self.skipped["no destination machine"] += 1; return
        if src in LOCAL or src == dst:
            self.skipped["local login, not from another machine"] += 1; return
        if str(g["logon"]).strip() == "5":
            self.skipped["service start"] += 1; return
        try:
            t = when(g["time"], self.day_first)
        except (ValueError, OverflowError, OSError):
            self.skipped["time not readable"] += 1; return
        o = str(g["ok"]).strip().lower()
        bad = ev == "4625" or o in ("false", "0", "f", "no", "denied") or o.startswith("fail") or "0xc000" in o
        kerb = "service" in r and "id.orig_h" in r
        auth = str(g["auth"]).strip() or ("Kerberos" if kerb else "NTLM" if "server_nb_computer_name" in r else "")
        lt = str(g["logon"]).strip()
        self.rows.append((t, u, src, dst, auth or "Kerberos", LOGON.get(lt, lt if lt and not lt.isdigit() else "Network"), not bad))

    def done(self, minimum=1):
        """Replace addresses by machine names where the log shows which name an address has; then sort by time."""
        name = self.known | {ip: c.most_common(1)[0][0] for ip, c in self.learned.items()} | self.fixed; self.name = name
        out, same = [], 0
        for t, u, s, d, a, l, ok in self.rows:
            s, d = name.get(s, s), name.get(d, d)
            if s == d:
                same += 1; continue
            out.append((t, u, s, d, a, l, ok))
        if same:
            self.skipped["local login, not from another machine"] += same
        out.sort(key=lambda r: r[0])
        if len(out) < minimum:
            why = "; ".join(f"{n:,} {k}" for k, n in self.skipped.most_common(3))
            raise LogError(f"Found {len(out):,} usable logins in {self.seen:,} records; at least {minimum:,} are needed. " + (f"Skipped: {why}. " if why else "") + HINT)
        self.named = len(name)
        return out

    def report(self, rows):
        return dict(records=self.seen, used=len(rows), skipped=[dict(why=k, count=n) for k, n in self.skipped.most_common()],
                    machines=len({x for r in rows for x in (r[2], r[3])}), accounts=len({r[1] for r in rows}), failed=sum(not r[6] for r in rows),
                    addresses_named=getattr(self, "named", 0), unnamed=len({x for r in rows for x in (r[2], r[3]) if IP.match(x)}), start=rows[0][0], end=rows[-1][0])


# ---------- files ----------
def read_xml(f, rd):
    """Streams <Event> elements, as written by Event Viewer and wevtutil."""
    for _, e in ET.iterparse(f, events=("end",)):
        if e.tag.split("}")[-1] != "Event":
            continue
        r = {}
        for x in e.iter():
            tag = x.tag.split("}")[-1]
            if tag == "EventID": r["eventid"] = x.text
            elif tag == "Computer": r["computer"] = x.text
            elif tag == "TimeCreated": r["timecreated"] = x.get("SystemTime")
            elif tag == "Data" and x.get("Name"): r[x.get("Name")] = x.text or ""
        for k in ("SubjectUserName", "SubjectDomainName", "Status"):
            r.pop(k, None)
        rd.add(r); e.clear()


def read_evtx(path, rd):
    if sys.platform != "win32":
        raise LogError("A .evtx file can be opened only on Windows. Export it as XML or CSV first.")
    q = "*[System[(EventID=4624 or EventID=4625)]]"
    with tempfile.TemporaryFile() as out:
        p = subprocess.run(["wevtutil", "qe", os.path.abspath(path), "/lf:true", "/f:xml", "/e:Events", f"/q:{q}"], stdout=out, stderr=subprocess.PIPE, timeout=900)
        if p.returncode:
            raise LogError("Windows could not read this .evtx file: " + p.stderr.decode(errors="ignore").strip()[:200])
        out.seek(0)
        raw = out.read(4); out.seek(0)
        text = io.TextIOWrapper(out, encoding="utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8", errors="ignore")
        try:
            read_xml(text, rd)
        finally:
            text.detach()


def read_text(f, rd):
    head = f.read(65536); f.seek(0)
    first = head.lstrip("\ufeff \r\n\t")
    if "<!ENTITY" in head or "<!DOCTYPE" in head:
        raise LogError("This XML file contains definitions that are not allowed.")
    if first.startswith("<"):
        return read_xml(f, rd)
    if first.startswith("[") and not first.startswith("[{") and "{" not in first[:200]:
        raise LogError("This file is not a login log. " + HINT)
    if first.startswith("["):
        for r in json.load(f):
            if isinstance(r, dict): rd.add(unwrap(r))
        return
    if first.startswith("{"):
        try:
            for line in f:
                if line.strip():
                    r = json.loads(line)
                    if isinstance(r, dict) and "hits" in r and isinstance(r["hits"], dict): raise ValueError
                    if isinstance(r, dict): rd.add(unwrap(r))
            return
        except ValueError:                                         # one pretty-printed object, for example an Elasticsearch answer
            f.seek(0); d = json.load(f); rd.__init__(rd.fixed)
            d = d.get("hits", {}).get("hits") or d.get("events") or d.get("value") or d.get("Events") or []
            for r in d: rd.add(unwrap(r))
            return
    if first.startswith("#separator") or "#fields" in first[:400]:  # Zeek, tab separated
        cols = []
        for line in f:
            if line.startswith("#fields"): cols = line.rstrip("\n").split("\t")[1:]
            elif not line.startswith("#") and cols: rd.add({k: v for k, v in zip(cols, line.rstrip("\n").split("\t")) if v not in ("-", "(empty)")})
        return
    lines = first.splitlines()
    if sum("sshd" in x for x in lines[:400]) or re.match(r"^\w{3}\s+\d+\s\d\d:", first):
        for line in f:
            m = SSH.match(line)
            if m: rd.add(dict(time=m["t"], user=m["u"], src_ip=m["ip"], destination=m["h"], auth_type="SSH " + m["m"], logon_type="Network", outcome="success" if m["r"] == "Accepted" else "failed"))
            else: rd.seen += 1; rd.skipped["not a login event"] += 1
        return
    c = lines[0].split(",") if lines else []
    if len(c) == 9 and c[0].strip().isdigit():                      # LANL auth.txt
        for r in csv.reader(f):
            if len(r) == 9 and r[7] == "LogOn":
                rd.add(dict(time=r[0], credential=r[1], source=r[3], destination=r[4], auth_type=r[5] if r[5] != "?" else "", logon_type=r[6] if r[6] != "?" else "", outcome=r[8]))
            else: rd.seen += 1; rd.skipped["not a login event"] += 1
        return
    while lines and lines[0].startswith("#TYPE"):                   # Export-Csv of old PowerShell
        f.seek(0); f.readline(); lines = lines[1:]
        f = io.StringIO(f.read())
    d = max(",;\t|", key=(lines[0] if lines else "").count)
    rows = csv.DictReader(f, delimiter=d)
    known = {a for al in ALIAS.values() for a in al}
    if not rows.fieldnames or not any((k or "").strip().lower().replace(" ", "_") in known for k in rows.fieldnames):
        raise LogError("No known columns found. " + HINT)
    buf = [r for _, r in zip(range(3000), rows)]
    tcol = next((k for a in ALIAS["time"] for k in rows.fieldnames if (k or "").strip().lower().replace(" ", "_") == a), None)
    if tcol:
        rd.day_first = any(re.match(r"^(1[3-9]|2\d|3[01])/\d", str(r.get(tcol) or "")) for r in buf)
    for src in (buf, rows):
        for r in src:
            r.pop(None, None); rd.add({k: v for k, v in r.items() if k})


def read_file(path, name, rd):
    low = name.lower()
    with open(path, "rb") as b:
        magic = b.read(8)
    if magic.startswith(b"ElfFile"):
        return read_evtx(path, rd)
    if magic.startswith(b"PK"):
        z = zipfile.ZipFile(path); total = sum(i.file_size for i in z.infolist())
        if total > 4e9:
            raise LogError("This zip unpacks to more than 4 GB. Import a shorter period.")
        for i in z.infolist():
            if i.is_dir(): continue
            with tempfile.TemporaryDirectory() as t:
                p = os.path.join(t, "part")
                with z.open(i) as a, open(p, "wb") as o:
                    while chunk := a.read(1 << 20): o.write(chunk)
                read_file(p, i.filename, rd)
        return
    op = (lambda: gzip.open(path, "rb")) if magic[:2] == b"\x1f\x8b" else (lambda: open(path, "rb"))
    with op() as b:
        enc = "utf-16" if magic[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
        f = io.TextIOWrapper(b, encoding=enc, errors="replace", newline="")
        if magic[:2] == b"\x1f\x8b":
            f = io.StringIO(f.read())
        try:
            read_text(f, rd)
        except (json.JSONDecodeError, ET.ParseError, UnicodeError) as x:
            raise LogError(f"{os.path.basename(name)} looks damaged or has an unknown format ({type(x).__name__}). " + HINT)


def read_files(files, names=None, minimum=500, known=None):
    """files: [(path, original name)]. Returns (logins sorted by time, report)."""
    rd = Reader(names, known); bad = []
    for p, n in files:
        try:
            read_file(p, n, rd)
        except LogError as x:
            if len(files) == 1: raise
            bad.append(f"{n}: {x}")
    rows = rd.done(minimum)
    return rows, rd.report(rows) | dict(problems=bad[:5], names=rd.name)


def host_names(text):
    """'10.0.0.5 FILES' per line, like a hosts file."""
    out = {}
    for line in (text or "").splitlines():
        p = line.split("#")[0].replace(",", " ").split()
        if len(p) >= 2 and IP.match(p[0]): out[p[0]] = p[1]
    return out


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat()
