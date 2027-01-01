"""Reduce NF-UNSW-NB15-v3 and NF-CICIDS2018-v3 to the columns the project uses.
Every flow is kept. Hosts become integer ids; nothing is filtered by label."""
import glob, json, os, time
import duckdb
T0 = time.time()
def log(*a): print(f"[{time.time()-T0:6.1f}s]", *a, flush=True)
os.makedirs("/tmp/duck", exist_ok=True)
con = duckdb.connect("/tmp/duck/w.db")
con.execute("SET temp_directory='/tmp/duck/tmp'; SET memory_limit='24GB'; SET threads=4; SET preserve_insertion_order=false")
OUT = "/kaggle/working"; census = {}
for name in ("NF-UNSW-NB15-v3", "NF-CICIDS2018-v3"):
    path = glob.glob(f"/kaggle/input/**/{name}.csv", recursive=True)[0]
    key = name.split("-")[1].lower()
    cols = [c[0] for c in con.execute(f"DESCRIBE SELECT * FROM read_csv('{path}', header=true, sample_size=20000)").fetchall()]
    log(name, cols)
    con.execute(f"""CREATE OR REPLACE TABLE f AS SELECT FLOW_START_MILLISECONDS::BIGINT ms, FLOW_END_MILLISECONDS::BIGINT ms_end,
        IPV4_SRC_ADDR::VARCHAR s, IPV4_DST_ADDR::VARCHAR d, L4_SRC_PORT::INTEGER sport, L4_DST_PORT::INTEGER dport,
        PROTOCOL::INTEGER proto, L7_PROTO::DOUBLE l7, IN_BYTES::BIGINT in_bytes, OUT_BYTES::BIGINT out_bytes,
        IN_PKTS::BIGINT in_pkts, OUT_PKTS::BIGINT out_pkts, TCP_FLAGS::INTEGER flags, Label::INTEGER y, Attack::VARCHAR attack
        FROM read_csv('{path}', header=true, sample_size=200000)""")
    con.execute("CREATE OR REPLACE TABLE h AS SELECT row_number() OVER (ORDER BY name)-1 id, name FROM (SELECT s AS name FROM f UNION SELECT d FROM f)")
    con.execute(f"COPY h TO '{OUT}/{key}_hosts.parquet' (FORMAT parquet, COMPRESSION zstd)")
    con.execute(f"""COPY (SELECT ms, ms_end, a.id::INTEGER src, b.id::INTEGER dst, sport, dport, proto::USMALLINT proto, l7::FLOAT l7,
        in_bytes, out_bytes, in_pkts, out_pkts, flags::USMALLINT flags, y::UTINYINT y, attack
        FROM f JOIN h a ON a.name=f.s JOIN h b ON b.name=f.d ORDER BY ms, src, dst) TO '{OUT}/{key}.parquet' (FORMAT parquet, COMPRESSION zstd)""")
    census[name] = {
        "rows": con.execute("SELECT count(*), sum(y), min(ms), max(ms) FROM f").fetchone(),
        "hosts": con.execute("SELECT count(*) FROM h").fetchone()[0],
        "families": con.execute("SELECT attack, count(*), count(DISTINCT s), count(DISTINCT d), min(ms), max(ms) FROM f GROUP BY 1 ORDER BY 2 DESC").fetchall(),
        "days": con.execute("SELECT strftime(make_timestamp(ms*1000),'%Y-%m-%d') dd, count(*), sum(y) FROM f GROUP BY 1 ORDER BY 1").fetchall(),
        "columns": cols}
    json.dump(census, open(f"{OUT}/netflow_census.json", "w"), indent=1, default=str)
    log(name, census[name]["rows"], census[name]["families"])
log("done", [(f, round(os.path.getsize(f"{OUT}/{f}")/1e6, 1)) for f in os.listdir(OUT)])
