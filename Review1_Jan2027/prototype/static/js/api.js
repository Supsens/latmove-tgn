// REST calls and the event stream, with automatic reconnection.
const listeners = new Set();
let up = null;
export const onLink = (fn) => listeners.add(fn);
function link(now) { if (now !== up) { up = now; listeners.forEach((fn) => fn(up)); } }

async function call(path, opt = {}, wait = 15000) {
  const stop = new AbortController(), timer = setTimeout(() => stop.abort(), wait);
  let res;
  try {
    res = await fetch(path, { ...opt, signal: stop.signal });
  } catch {
    link(false);
    throw new Error(stop.signal.aborted ? "TRAIL took too long to answer." : "TRAIL is not running. Start it again with Start-Prototype.");
  } finally {
    clearTimeout(timer);
  }
  let body = null;
  try { body = await res.json(); } catch { /* handled below */ }
  if (!res.ok || body == null || body.error) {
    const d = body && (body.error || body.detail);
    throw new Error(typeof d === "string" ? d : `Something went wrong (error ${res.status}).`);
  }
  return body;
}
export const get = (path) => call(path);
export const post = (path, data) => call(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) }, 60000);
export const del = (path) => call(path, { method: "DELETE" }, 60000);
/** Import one or more log files. Progress comes through the stream as "job" events. */
export function importLogs(files, name) {
  const form = new FormData();
  for (const f of files) form.append("files", f, f.name);
  form.append("name", name || "");
  return call("/api/import", { method: "POST", body: form }, 1800000);
}

export function stream(handlers) {
  let es, delay = 1000;
  const open = () => {
    es = new EventSource("/api/stream");
    es.onopen = () => { delay = 1000; link(true); };
    es.onerror = () => {
      es.close();
      link(false);
      setTimeout(open, delay);
      delay = Math.min(delay * 1.5, 4000);
    };
    for (const [name, fn] of Object.entries(handlers)) {
      es.addEventListener(name, (e) => {
        let data;
        try { data = JSON.parse(e.data); } catch { return; }
        fn(data);
      });
    }
  };
  open();
  addEventListener("pagehide", () => es.close());
}
