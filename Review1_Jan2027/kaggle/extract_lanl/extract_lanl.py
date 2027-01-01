"""Extract every remote LogOn from the full LANL authentication log.

Output (all in /kaggle/working):
  groups.parquet   first occurrence of each (hour, users, hosts, types, outcome) key,
                   with n = raw events it stands for and n_red = red-team events in it
  users.parquet    user id -> name
  hosts.parquet    host id -> name
  flows_hour.parquet  per (hour, src, dst) totals of completed network flows
  census.json      counts used in the paper
No label is used for filtering or sampling: every remote LogOn row is represented.
"""
import glob, json, os, time
import duckdb

T0 = time.time()
def log(*a): print(f"[{time.time()-T0:7.1f}s]", *a, flush=True)

root = os.path.dirname(glob.glob("/kaggle/input/**/auth.txt", recursive=True)[0])
log("input", root, os.listdir(root))
os.makedirs("/tmp/duck", exist_ok=True)
con = duckdb.connect("/tmp/duck/work.db")
con.execute("SET temp_directory='/tmp/duck/tmp'; SET memory_limit='24GB'; SET preserve_insertion_order=false; SET threads=4;")
OUT = "/kaggle/working"

def csv(name, cols):
    spec = "{" + ",".join(f"'{c}':'{t}'" for c, t in cols) + "}"
    return (f"read_csv('{root}/{name}', header=false, delim=',', quote='', escape='', "
            f"columns={spec}, auto_detect=false, parallel=true)")

AUTH = csv("auth.txt", [("t","INTEGER"),("su","VARCHAR"),("du","VARCHAR"),("sc","VARCHAR"),("dc","VARCHAR"),
                         ("atype","VARCHAR"),("ltype","VARCHAR"),("orient","VARCHAR"),("ok","VARCHAR")])
RED = csv("redteam.txt", [("t","INTEGER"),("su","VARCHAR"),("sc","VARCHAR"),("dc","VARCHAR")])
FLOW = csv("flows.txt", [("t","INTEGER"),("dur","INTEGER"),("sc","VARCHAR"),("sp","VARCHAR"),("dc","VARCHAR"),
                          ("dp","VARCHAR"),("proto","VARCHAR"),("pk","BIGINT"),("by","BIGINT")])

con.execute(f"CREATE TABLE red AS SELECT t,su,sc,dc,count(*) AS dup FROM {RED} GROUP BY ALL")
log("red keys", con.execute("SELECT count(*), sum(dup), min(t), max(t) FROM red").fetchone())

con.execute(f"""CREATE TABLE ev AS
  SELECT t,su,du,sc,dc,
         CASE WHEN atype LIKE 'MICROSOFT_AUTH%' THEN 'MSV1_0' ELSE atype END AS atype, ltype, ok='Success' AS ok
  FROM {AUTH} WHERE orient='LogOn' AND sc<>dc""")
log("remote LogOn rows", con.execute("SELECT count(*), min(t), max(t) FROM ev").fetchone())

con.execute("CREATE TABLE users AS SELECT row_number() OVER (ORDER BY name)-1 AS id, name FROM (SELECT su AS name FROM ev UNION SELECT du FROM ev)")
con.execute("CREATE TABLE hosts AS SELECT row_number() OVER (ORDER BY name)-1 AS id, name FROM (SELECT sc AS name FROM ev UNION SELECT dc FROM ev)")
con.execute("CREATE TABLE atypes AS SELECT row_number() OVER (ORDER BY c DESC)-1 AS id, name, c FROM (SELECT atype AS name, count(*) c FROM ev GROUP BY 1)")
con.execute("CREATE TABLE ltypes AS SELECT row_number() OVER (ORDER BY c DESC)-1 AS id, name, c FROM (SELECT ltype AS name, count(*) c FROM ev GROUP BY 1)")
log("dictionaries", [con.execute(f"SELECT count(*) FROM {x}").fetchone()[0] for x in ("users","hosts","atypes","ltypes")])

con.execute("""CREATE TABLE g AS
  SELECT min(e.t)::INTEGER AS t, su.id::INTEGER AS su, du.id::INTEGER AS du, s.id::INTEGER AS src, d.id::INTEGER AS dst,
         a.id::UTINYINT AS atype, l.id::UTINYINT AS ltype, e.ok AS ok, count(*)::INTEGER AS n,
         count(r.t)::INTEGER AS n_red, min(r.t)::INTEGER AS t_red
  FROM ev e JOIN users su ON su.name=e.su JOIN users du ON du.name=e.du
       JOIN hosts s ON s.name=e.sc JOIN hosts d ON d.name=e.dc
       JOIN atypes a ON a.name=e.atype JOIN ltypes l ON l.name=e.ltype
       LEFT JOIN red r ON r.t=e.t AND r.su=e.su AND r.sc=e.sc AND r.dc=e.dc
  GROUP BY e.t//3600, su.id, du.id, s.id, d.id, a.id, l.id, e.ok""")
log("groups", con.execute("SELECT count(*), sum(n), sum(n_red), count(*) FILTER (n_red>0) FROM g").fetchone())
con.execute(f"COPY (SELECT * FROM g ORDER BY t, src, dst, su) TO '{OUT}/groups.parquet' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 500000)")
for x in ("users","hosts","atypes","ltypes"):
    con.execute(f"COPY (SELECT * FROM {x} ORDER BY id) TO '{OUT}/{x}.parquet' (FORMAT parquet, COMPRESSION zstd)")
log("groups written", os.path.getsize(f"{OUT}/groups.parquet")/1e6, "MB")

census = {
  "remote_logon_rows": con.execute("SELECT count(*) FROM ev").fetchone()[0],
  "groups": con.execute("SELECT count(*) FROM g").fetchone()[0],
  "red_rows_raw": con.execute("SELECT sum(dup) FROM red").fetchone()[0],
  "red_unique_keys": con.execute("SELECT count(*) FROM red").fetchone()[0],
  "red_events_matched_remote": con.execute("SELECT sum(n_red) FROM g").fetchone()[0],
  "red_keys_matched_remote": con.execute("SELECT count(*) FROM (SELECT DISTINCT r.* FROM red r JOIN ev e ON r.t=e.t AND r.su=e.su AND r.sc=e.sc AND r.dc=e.dc)").fetchone()[0],
  "red_by_source": con.execute("SELECT sc, count(*), count(DISTINCT dc), count(DISTINCT su), min(t), max(t) FROM red GROUP BY 1 ORDER BY 2 DESC").fetchall(),
  "red_by_type": con.execute("SELECT e.atype, e.ltype, e.ok, count(*) FROM red r JOIN ev e ON r.t=e.t AND r.su=e.su AND r.sc=e.sc AND r.dc=e.dc GROUP BY ALL ORDER BY 4 DESC").fetchall(),
  "rows_by_day": con.execute("SELECT t//86400 AS day, sum(n)::BIGINT, count(*), sum(n_red)::BIGINT, count(*) FILTER (n_red>0) FROM g GROUP BY 1 ORDER BY 1").fetchall(),
  "atypes": con.execute("SELECT * FROM atypes ORDER BY id").fetchall(),
  "ltypes": con.execute("SELECT * FROM ltypes ORDER BY id").fetchall(),
}
json.dump(census, open(f"{OUT}/census.json","w"), indent=1)
log("census", {k: v for k, v in census.items() if not isinstance(v, list)})

con.execute(f"""COPY (
  SELECT (t//3600)::INTEGER AS hour, s.id::INTEGER AS src, d.id::INTEGER AS dst, count(*)::INTEGER AS flows,
         sum(pk)::BIGINT AS packets, sum("by")::BIGINT AS bytes,
         (sum(CASE WHEN proto='6' THEN 1 ELSE 0 END)/count(*))::FLOAT AS tcp, count(DISTINCT dp)::INTEGER AS ports
  FROM {FLOW} f JOIN hosts s ON s.name=f.sc JOIN hosts d ON d.name=f.dc WHERE f.sc<>f.dc
  GROUP BY 1,2,3 ORDER BY 1) TO '{OUT}/flows_hour.parquet' (FORMAT parquet, COMPRESSION zstd)""")
log("flows written", os.path.getsize(f"{OUT}/flows_hour.parquet")/1e6, "MB")
con.close()
log("done", [(f, round(os.path.getsize(f"{OUT}/{f}")/1e6, 1)) for f in os.listdir(OUT)])
