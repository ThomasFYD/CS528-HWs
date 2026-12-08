"""Conduct the bounded HW10 run from the listener VM, saving evidence locally."""
import argparse
import concurrent.futures
import json
import re
import shlex
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
E = ROOT / "report/evidence"
WORK = ROOT / ".working"
RUN = json.loads((E / "deployment.json").read_text())
PROJECT, PREFIX, REGION = (RUN[k] for k in ("project", "prefix", "region"))
GC = ["gcloud", "--quiet", "--project=" + PROJECT]

def save(name, value):
    (E / name).write_text(json.dumps(value, indent=2) + "\n")

def output(args):
    return subprocess.check_output(args, text=True)

def ssh(role, *args, copy=False):
    zone = RUN["zones"]["b" if role == "web-b" else "a"]
    vm = RUN["vms"][role]
    opts = ["--zone=" + zone, "--tunnel-through-iap"]
    if copy:
        return GC + ["compute", "scp", *opts, *map(str,args), vm + ":~/"]
    return GC + ["compute", "ssh", vm, *opts, "--command", args[0]]

def health():
    return json.loads(output(GC + ["compute","backend-services","get-health",PREFIX+"-backends",
                                   "--region="+REGION,"--format=json"]))

def wait_healthy(filename="healthy-before.json"):
    for _ in range(65):
        result = health()
        healthy = {s["instance"].split("/")[-1] for g in result
                   for s in g.get("status",{}).get("healthStatus",[]) if s["healthState"] == "HEALTHY"}
        if healthy == {RUN["vms"]["web-a"], RUN["vms"]["web-b"]}:
            save(filename,result)
            return
        time.sleep(8)
    raise RuntimeError("Both web VMs must become healthy before HTTP testing")

def snapshot():
    cmd = "cd /opt/hw10 && set -a && . ./service.env && set +a && venv/bin/python database.py"
    return json.loads(output(ssh("web-b", cmd)))

def functional(binary):
    wait_healthy()
    for _ in range(40):
        active = subprocess.run(ssh("listener", "systemctl is-active hw10-listener"),capture_output=True,text=True)
        if active.returncode == 0: break
        time.sleep(5)
    else: raise ValueError("The listener service did not start")
    before = snapshot()
    if before["requests"] or before["failed_requests"]:
        raise ValueError("Use a fresh deployment for the formal client/curl dataset")
    save("database-before.json",before)
    subprocess.run(ssh("listener", binary, ROOT/"scripts/curl_cases.py", ROOT/"scripts/probes.py", copy=True),check=True)
    raw = "hostname; uname -m; getconf GNU_LIBC_VERSION; sha256sum " + shlex.quote(binary.name) + "; systemctl is-active hw10-listener"
    (E/"client-vm.txt").write_text(output(ssh("listener",raw)))
    cmd = [f"./{binary.name}", "-d", RUN["ip"], "-p","8080","-b","/"+RUN["bucket"],"-w","data",
           "-n","15","-i","11999","-r","528","-t","15","-v"]
    stdout = output(ssh("listener","chmod u+x " + shlex.quote(binary.name) + " && timeout 5m " + shlex.join(cmd)))
    (WORK / "client-verbose.txt").write_text(stdout)
    lines = [l for l in stdout.splitlines() if l.startswith(("Requesting  ","X-Server-Zone:")) or re.fullmatch(r"[1-5][0-9]{2} [^<>]+",l)]
    (E/"client.txt").write_text("$ " + shlex.join(cmd) + "\n" + "\n".join(lines) + "\n")
    client = snapshot()
    save("database-client.json",client)
    if len(client["requests"]) != 15: raise ValueError("Expected 15 instructor requests")
    transcript = output(ssh("listener",shlex.join(["python3","curl_cases.py",RUN["ip"]])))
    save("curl.json",[json.loads(l) for l in transcript.splitlines()])
    after = snapshot()
    save("database-functional.json",after)
    # Re-run initialization concurrently against populated tables on the two VMs.
    cmd = """cd /opt/hw10 && set -a && . ./service.env && set +a && venv/bin/python -c 'from database import Database; d=Database(); d.initialize(); d.connector.close()'"""
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda vm: output(ssh(vm, cmd)), ["web-a","web-b"]))
    identical = snapshot() == after
    save("schema-recheck.json", {"concurrent_reinitializations":2, "request_rows":len(after["requests"]),
                                 "error_rows":len(after["failed_requests"]), "all_rows_unchanged":identical})
    if not identical: raise ValueError("Concurrent initialization changed application records")
    for _ in range(20):
        journal = output(ssh("listener","sudo journalctl -u hw10-listener -o cat --no-pager"))
        errors = json.loads(output(GC + ["logging","read",f'logName="projects/{PROJECT}/logs/{PREFIX}-web"',
                                       "--freshness=2h","--limit=1000","--format=json"]))
        denied = {r["jsonPayload"]["event_id"] for r in errors if r.get("severity")=="CRITICAL"}
        seen = {json.loads(l[10:])["event_id"] for l in journal.splitlines() if l.startswith("FORBIDDEN ")}
        if denied and denied <= seen and sum("status" in r.get("jsonPayload",{}) for r in errors) >= len(after["failed_requests"]): break
        time.sleep(4)
    (E/"listener.txt").write_text(journal)
    save("cloud-logs.json",errors)

def failover():
    wait_healthy("healthy-before-failover.json")
    process = subprocess.Popen(ssh("listener","python3 -u probes.py "+RUN["ip"]), stdout=subprocess.PIPE,text=True)
    zones = set()
    stop = None
    with (E/"failover.jsonl").open("w") as records:
        for line in process.stdout:
            row = json.loads(line)
            records.write(line)
            records.flush()
            if row.get("status")==200: zones.add(row["zone"])
            if stop is None and row["seq"] >= 9 and zones == set(RUN["zones"].values()):
                stop = time.time()
                op = json.loads(output(GC + ["compute","instances","stop",RUN["vms"]["web-a"],
                    "--zone="+RUN["zones"]["a"],"--async",
                    "--format=json(name,operationType,status,insertTime,startTime,targetLink)"]))
                save("stop.json", {"controller_start":stop,"controller_return":time.time(),"operation":op})
    if process.wait() or stop is None: raise RuntimeError("Missing baseline or incomplete probe stream")
    desc = json.loads(output(GC+["compute","instances","describe",RUN["vms"]["web-a"],
                                 "--zone="+RUN["zones"]["a"],"--format=json(name,status,lastStopTimestamp)"]))
    if desc["status"] != "TERMINATED": raise ValueError(desc)
    save("stopped.json",desc)
    save("health-after.json",health())
    save("database-final.json",snapshot())

if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=["functional","failover"])
    parser.add_argument("--client", type=Path,default=ROOT.parent/"CS528-HW4/client/http-client")
    args=parser.parse_args()
    if args.phase=="functional": functional(args.client.resolve())
    else: failover()
