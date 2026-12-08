"""Audit live Google Cloud resources named for this run and its IAM memberships."""
import concurrent.futures
import json
import subprocess
import sys
from pathlib import Path
from datetime import datetime, timezone

E = Path(__file__).resolve().parents[1]/"report/evidence"
run = json.loads((E/"deployment.json").read_text())
prefix,project=run["prefix"],run["project"]
commands = {
    "vms":"compute instances list", "disks":"compute disks list", "ips":"compute addresses list",
    "forwarding":"compute forwarding-rules list", "backends":"compute backend-services list",
    "groups":"compute instance-groups unmanaged list", "health":"compute health-checks list",
    "firewalls":"compute firewall-rules list", "subnets":"compute networks subnets list",
    "networks":"compute networks list", "sql":"sql instances list","topics":"pubsub topics list",
    "subscriptions":"pubsub subscriptions list","secrets":"secrets list",
    "buckets":"storage buckets list", "identities":"iam service-accounts list",
}

def query(args,fmt):
    return json.loads(subprocess.check_output(["gcloud","--quiet","--project="+project,
            *args,"--format=json("+fmt+")"],text=True) or "[]")

def inventory(item):
    key,command=item
    fields={"identities":"email","vms":"name,zone,status","disks":"name,zone","sql":"name,state",
            "ips":"name,address","buckets":"name,location"}.get(key,"name")
    return key,[row for row in query(command.split(),fields) if prefix in json.dumps(row)]

if __name__=="__main__":
    phase=sys.argv[1]
    if phase not in ("created","destroyed"): raise SystemExit("Expected created or destroyed")
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        results=dict(pool.map(inventory,commands.items()))
    for name,args in {"project_iam":["projects","get-iam-policy",project],
                      "source_bucket_iam":["storage","buckets","get-iam-policy","gs://"+run["bucket"]]}.items():
        policy=query(args,"bindings")
        results[name]=[{"role":b["role"],"members":[m for m in b["members"] if prefix in m]}
                       for b in policy["bindings"] if any(prefix in m for m in b["members"])]
    source=query(["storage","objects","describe","gs://"+run["bucket"]+"/data/0.html"],"name,size,md5_hash,generation")
    record={"utc":datetime.now(timezone.utc).isoformat(),"project":project,"prefix":prefix,"inventory":results,
            "hw2_sample":source}
    (E/f"inventory-{phase}.json").write_text(json.dumps(record,indent=2)+"\n")
    print({k:len(v) for k,v in results.items()})
    if phase=="destroyed" and any(results.values()): raise SystemExit("Residual run resources or IAM")
