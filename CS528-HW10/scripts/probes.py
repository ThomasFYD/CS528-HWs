"""On the listener VM, sample file responses over fresh TCP connections at 1 Hz."""
import concurrent.futures
import hashlib
import http.client
import json
import sys
import time
from datetime import datetime, timezone

ip = sys.argv[1]
def probe(seq):
    start = time.time()
    conn = http.client.HTTPConnection(ip, 8080, timeout=2)
    row = {"seq": seq, "start": start}
    try:
        conn.request("GET", "/data/0.html?trial=failover", headers={
            "Connection":"close", "X-country":"Canada", "X-client-IP":"192.0.2.11",
            "X-gender":"Male", "X-age":"36-45", "X-income":"75k-100k",
            "X-time":datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")})
        response = conn.getresponse()
        payload = response.read()
        row.update(status=response.status, zone=response.getheader("X-Server-Zone"),
                   bytes=len(payload), sha256=hashlib.sha256(payload).hexdigest())
    except (OSError, http.client.HTTPException) as exc:
        row.update(error=type(exc).__name__, detail=str(exc))
    finally:
        conn.close()
    row["end"] = time.time()
    print(json.dumps(row), flush=True)

with concurrent.futures.ThreadPoolExecutor(6) as pool:
    begin = time.monotonic()
    jobs = []
    for seq in range(85):
        time.sleep(max(0, begin + seq - time.monotonic()))
        jobs.append(pool.submit(probe, seq))
    for job in jobs:
        job.result()
