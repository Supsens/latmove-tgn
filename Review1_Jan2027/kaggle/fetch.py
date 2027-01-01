"""Fast parallel download of one Kaggle notebook output file. usage: fetch.py owner/kernel file dest [connections]"""
import os, sys, threading, time, requests
from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import ApiListKernelSessionOutputRequest
ref, name, dest, n = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 16
api = KaggleApi(); api.authenticate()
def link():
    with api.build_kaggle_client() as k:
        r = ApiListKernelSessionOutputRequest(); r.user_name, r.kernel_slug = ref.split("/")
        return next(f.url for f in k.kernels.kernels_api_client.list_kernel_session_output(r).files if f.file_name == name)
url = link()
size = int(requests.get(url, headers={"Range": "bytes=0-0"}, timeout=30).headers["Content-Range"].split("/")[1])
CH = 4 << 20; todo = list(range(0, size, CH))[::-1]; got = 0; lock = threading.Lock(); T = time.time()
part = dest + ".part"; open(part, "wb").truncate(size)
def work():
    global got
    s = requests.Session()
    with open(part, "r+b") as f:
        while True:
            with lock:
                if not todo: return
                a = todo.pop()
            b = min(a + CH, size) - 1
            for _ in range(8):
                try:
                    d = s.get(url, headers={"Range": f"bytes={a}-{b}"}, timeout=60).content
                    if len(d) == b - a + 1: break
                except requests.RequestException: time.sleep(1)
            else: raise SystemExit("failed chunk")
            f.seek(a); f.write(d)
            with lock: got += len(d)
ts = [threading.Thread(target=work) for _ in range(n)]; [t.start() for t in ts]
while any(t.is_alive() for t in ts):
    time.sleep(5); print(f"{got/1e6:.0f}/{size/1e6:.0f} MB {got/1e6/(time.time()-T):.1f} MB/s", flush=True)
assert got == size; os.replace(part, dest); print("done", flush=True)
