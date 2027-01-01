"""Writes sample_logins.csv: a small made-up office (38 machines, 30 accounts, two working days) with one break-in near the end."""
import csv, os, random
r = random.Random(5); rows = []
people = [(f"U{i:02d}@OFFICE", f"PC-{i:02d}", r.sample(["FILES", "MAIL", "PRINT", "HR-DB", "WEB", "GIT"], 3)) for i in range(1, 31)]
for day in range(2):
    for u, pc, srv in people:
        for _ in range(r.randint(50, 70)):
            rows.append((day * 86400 + int(r.triangular(8, 19, 13) * 3600), u, pc, r.choice(srv), "Kerberos"))
t = 86400 + 18 * 3600                                               # the break-in: U07's password used from PC-22, hopping machine to machine
for a, b in zip(["PC-22", "PC-03", "PC-18", "HR-DB", "DC-01"], ["PC-03", "PC-18", "HR-DB", "DC-01", "BACKUP"]):
    t += r.randint(60, 200); rows.append((t, "U07@OFFICE", a, b, "NTLM"))
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "examples", "office_logins.csv"), "w", newline="") as f:
    w = csv.writer(f); w.writerow(["time", "credential", "source", "destination", "auth_type", "logon_type", "outcome"])
    for x in sorted(rows):
        w.writerow([*x, "Network", "Success"])
