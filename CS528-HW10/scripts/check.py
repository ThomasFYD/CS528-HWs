"""Reconcile the HTTP client, MySQL tables, error logs, subscriber and failover."""
import collections
import json
import re
from datetime import datetime
from pathlib import Path
E=Path(__file__).resolve().parents[1]/"report/evidence"
def read(name): return json.loads((E/name).read_text())
def check(value,message):
    if not value: raise ValueError(message)
def reconcile(db):
    rows=db["requests"]
    req={r["request_id"]:(r["requested_file"],r["http_status"],r["request_time"]) for r in rows if r["http_status"]!=200}
    err={r["request_id"]:(r["requested_file"],r["error_code"],r["request_time"]) for r in db["failed_requests"]}
    check(len({r["request_id"] for r in rows})==len(rows) and req==err and len(err)==len(db["failed_requests"]), "SQL error join mismatch")
    check(all(r["requested_file"]!="healthz" for r in rows),"Health probes in SQL")
    return rows

def main():
    run=read("deployment.json")
    client=reconcile(read("database-client.json"))
    app=reconcile(read("database-functional.json"))
    final=reconcile(read("database-final.json"))
    curl=read("curl.json")
    check(len(client)==15 and len(curl)==11 and len(app)==26,"Incorrect functional counts")
    for r in app:
        check(all(r[k] is not None for k in ("country","client_ip","age","gender","income","client_time","time_of_day","is_banned","requested_file")),f"Missing fields for {r['request_id']}")
    lines=(E/"client.txt").read_text().splitlines()
    paths=[l.split()[1].split("/data/")[-1] for l in lines if l.startswith("Requesting  ")]
    status=[int(l[:3]) for l in lines if re.fullmatch(r"[1-5][0-9]{2} [^<>]+",l)]
    zones=[l.split(": ",1)[1] for l in lines if l.lower().startswith("x-server-zone:")]
    seen=collections.Counter((r["requested_file"].split("/")[-1],r["http_status"],r["backend_zone"]) for r in client)
    check(len(paths)==len(status)==len(zones)==15 and seen==collections.Counter(zip(paths,status,zones)),"Instructor client vs SQL mismatch")
    expected=[200,200,404]+[501]*7+[400]
    check([r["status"] for r in curl]==expected,"curl response matrix")
    source=(E/"source-sha256.txt").read_text().split()[0]
    check(all(r["sha256"]==source for r in curl[:2]),"GET/POST bytes differ from GCS")
    errors=[(e["severity"],e["jsonPayload"]) for e in read("cloud-logs.json") if "status" in e.get("jsonPayload",{})]
    recorded=collections.Counter((r["method"],r["http_status"]) for r in app if r["http_status"]!=200)
    check(recorded==collections.Counter((p["method"],p["status"]) for level,p in errors),"Cloud Logging vs SQL mismatch")
    for level,payload in errors:
        check({404:"WARNING",501:"ERROR",400:"CRITICAL"}.get(payload["status"])==level,"Incorrect HW4 severity")
    denied={p["event_id"] for level,p in errors if level=="CRITICAL"}
    seen={json.loads(l[10:])["event_id"] for l in (E/"listener.txt").read_text().splitlines() if l.startswith("FORBIDDEN ")}
    check(seen==denied and seen,"Pub/Sub delivery mismatch")
    probes=sorted([json.loads(l) for l in (E/"failover.jsonl").read_text().splitlines()],key=lambda r:r["seq"])
    check([r["seq"] for r in probes]==list(range(85)),"Incomplete probe sequence")
    action=read("stop.json")
    stop=action["controller_start"]
    before=[r for r in probes if r["end"]<stop]
    after=[r for r in probes if r["start"]>=stop]
    surviving=run["zones"]["b"]
    def success(r): return r.get("status")==200 and r.get("sha256")==source
    check({r.get("zone") for r in before if success(r)}==set(run["zones"].values()),"Both live zones not observed")
    completed=sorted(after,key=lambda r:r["end"])
    app_by_id={r["request_id"]:r for r in app}
    final_by_id={r["request_id"]:r for r in final}
    check(all(final_by_id.get(i)==r for i,r in app_by_id.items()),"Functional SQL rows changed during failover")
    probe_rows=[r for r in final if r["request_id"] not in app_by_id]
    check(all(r["client_ip"]=="192.0.2.11" and r["method"]=="GET" and r["requested_file"]=="data/0.html"
              and r["http_status"]==200 for r in probe_rows),"Unexpected failover SQL record")
    check(collections.Counter(r["backend_zone"] for r in probe_rows)==
          collections.Counter(r["zone"] for r in probes if success(r)),"Failover SQL and response counts differ")
    healthy={s["instance"].split("/")[-1] for g in read("healthy-before.json")
             for s in g["status"].get("healthStatus",[]) if s["healthState"]=="HEALTHY"}
    check(healthy=={run["vms"]["web-a"],run["vms"]["web-b"]},"Both web VMs were not recorded healthy")
    last_bad=max((i for i,r in enumerate(completed) if not success(r) or r.get("zone")!=surviving),default=-1)
    steady=completed[last_bad+1:]
    by_start_bad=max((i for i,r in enumerate(after) if not success(r) or r.get("zone")!=surviving),default=-1)
    by_start=after[by_start_bad+1:]
    check(len(steady)>=10, "Insufficient final observation interval")
    elapsed=steady[0]["end"]-stop
    check(read("stopped.json")["status"]=="TERMINATED","VM was not confirmed stopped")
    check(read("schema-recheck.json")["all_rows_unchanged"],"Initialization modified rows")
    operation=action["operation"]
    operation=operation[0] if isinstance(operation,list) else operation
    api_start=datetime.fromisoformat(operation["startTime"]).timestamp()
    check(abs(api_start-stop)<10, "Controller and Compute operation clocks differ")
    result={"api_start_to_steady_seconds":round(steady[0]["end"]-api_start,3),
        "client_status":dict(collections.Counter(r["http_status"] for r in client)),
        "application_rows":len(app),"error_rows":len(read("database-functional.json")["failed_requests"]),
        "delivered_denials":len(denied),"source_sha256":source,
        "baseline_zones":dict(collections.Counter(r.get("zone") for r in before if success(r))),
        "before":len(before),"after":len(after),"overlap":len(probes)-len(before)-len(after),
        "post_stop_errors":dict(collections.Counter(r.get("error",str(r.get("status"))) for r in after if not success(r))),
        "all_probe_errors":dict(collections.Counter(r.get("error",str(r.get("status"))) for r in probes if not success(r))),
        "post_stop_zones":dict(collections.Counter(r["zone"] for r in after if success(r))),
        "survivor":surviving,"steady_responses":len(steady),"steady_first_seq":steady[0]["seq"],
        "launch_order_first_steady_seconds":round(by_start[0]["end"]-stop,3),
        "launch_order_steady_responses":len(by_start),"failover_seconds":round(elapsed,3),"one_minute_target_met":elapsed<=60,
        "sql_final_rows":len(final),"sql_final_errors":len(read("database-final.json")["failed_requests"])}
    (E/"summary.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))
if __name__=="__main__": main()
