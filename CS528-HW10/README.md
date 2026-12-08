# CS528 Homework 10 — Terraform deployment and failover

Author: Yide Fang | Boston University

[7-page PDF report](report/CS528_HW10_Report.pdf) · [Experiment evidence](report/evidence/)

## Architecture

Terraform provisions a dedicated VPC, subnet, firewall rules, two web VMs in different zones of one region, two unmanaged instance groups and a regional external passthrough Network Load Balancer on TCP 8080. A third Ubuntu 24.04 x86-64 VM runs the Pub/Sub listener and the instructor's Linux HTTP client. The two service accounts, source-code bucket, Pub/Sub topic and subscription, temporary Cloud SQL for MySQL instance, application database, database user and password secret belong to this deployment. An additive conditional IAM membership grants the web identity read access to the existing HW2 bucket's `data/` objects. The state manages that membership only. Each VM uses its attached identity for Google APIs.

The startup script installs the pinned dependencies and enables a systemd service. Both web servers acquire the same MySQL advisory lock before creating missing tables in parent/child order. Each request gets a UUID, and one InnoDB transaction writes the request plus a linked error row for a non-200 result. GET /healthz returns before storage access, SQL writes and application logging. The server binds to 0.0.0.0 and returns its metadata-derived zone in X-Server-Zone. The VPC accepts application traffic from the listener and health checkers. Run the client and curl commands on the listener.

The HTTP behavior comes from HW4, the header mapping from HW5, and the two-zone topology and zone response header from HW8. The instructor client uses synthetic demographic headers. The application preserves their original categories, derives is_banned from the course's nine-country policy and stores both the supplied client time and server UTC timestamp. SQL NULL represents an absent optional demographic header.

## Files

| File | Purpose |
| --- | --- |
| [versions.tf](versions.tf), [services.tf](services.tf), [network.tf](network.tf), [vm.tf](vm.tf) | Provider versions, identity and data services, networking and virtual machines |
| [terraform.tfvars.example](terraform.tfvars.example), [startup.sh.tftpl](startup.sh.tftpl) | Non-secret inputs and automatic VM setup |
| [app/](app/), [tests/](tests/) | Web and listener code, Python dependencies and local HTTP tests |
| [scripts/](scripts/) | Deployment, experiments, SQL snapshots, verification and cleanup |

## Reproduce

Use Terraform 1.12.2 or compatible 1.x, Python 3.9+, Google Cloud CLI (gcloud), OpenSSH and the instructor's Linux x86-64 client. Authenticate an account authorized to create the listed resources, change their IAM memberships and use IAP SSH. The example project has the Compute, Cloud SQL Admin, Pub/Sub, IAM, Secret Manager, Logging, Storage and IAP APIs enabled. Supply an existing uniform-access HW2 bucket with data/0.html through data/11999.html. The authenticated account needs read access to the sample and permission to add the web identity's bucket membership. The optional TERRAFORM environment variable accepts an absolute path to the Terraform binary. The wrapper obtains a short-lived token from gcloud for each plan, apply or destroy.

From the CS528-HW10 directory in a **fresh checkout** (outputs are written under report/evidence):

```bash
cp terraform.tfvars.example terraform.tfvars
gcloud auth login
python3 -m unittest discover -s tests -v
./scripts/deploy.sh
python3 scripts/experiment.py functional --client ../CS528-HW4/client/http-client
# Save the Cloud Console creation views here, before stopping the VM.
python3 scripts/experiment.py failover
python3 scripts/check.py
./scripts/cleanup.sh
# Save the post-cleanup Console views and review inventory-destroyed.json.
```

The formal functional phase requires an empty new HW10 database. A rerun can inspect the existing snapshots. To generate a fresh dataset, use a new deployment. Keep the Terraform state local until destroy has finished. No credential, client binary, state file, private key or saved plan belongs in Git.

The functional phase requires both exact backend VM names to report HEALTHY and checks the listener service. It runs 15 instructor requests, uses curl for GET, JSON POST, a missing object, all seven unsupported methods, and a forbidden country, then exports both tables. It repeats schema initialization on both VMs concurrently and compares the complete snapshots. The failover phase sends 85 fresh connections at one-second intervals. It submits a Compute Engine stop operation for web-a after observing responses from both zones, continues probing, then records the stopped state and a second SQL export. Cleanup inventories the cloud directly as well as checking Terraform state. The inventory includes boot disks, both static addresses and additive IAM memberships.

## Course references

Lecture 22, in *CS528 Lectures 20–24*, PDF pages 54–59 and 65–78 (HCL, state, lifecycle, VM, storage, SQL, Pub/Sub and IAM). Lecture 18, slides 17–18 (regional backend service and binding to all addresses). Lecture 12, slides 6–11 (Cloud SQL and application access).

## Verified run

The [15 instructor requests](report/evidence/client.txt) all returned 200. Eleven [curl cases](report/evidence/curl.json) added two successes, one 404, seven 501s and one 400. The [functional SQL snapshot](report/evidence/database-functional.json) contains all 26 application records and exactly nine error rows. Reinitializing both backends concurrently preserved every row. Cloud Logging recorded the HW4 severities, and the [listener](report/evidence/listener.txt) printed the same denial event ID.

In the [failover experiment](report/evidence/failover.jsonl), 85 fresh connections produced 77 successful responses, two refusals and six timeouts. From dispatch of the VM stop command to the first completion in the final uninterrupted sequence of 22 responses from us-central1-c, elapsed time was **53.92 seconds**. The calculation orders observations by client completion time to account for overlapping timeouts. Final SQL contained 103 request rows and nine error rows. [Verification summary](report/evidence/summary.json).

To recheck the archived data without using GCP, run `python3 scripts/check.py`. To rebuild the report, install [the report dependencies](requirements-report.txt) into a Python environment and run `python3 build_report.py`.

The [post-destroy cloud inventory](report/evidence/inventory-destroyed.json) found zero HW10 resources or bindings in the audited categories. The Terraform state list was empty, all three boot disks and both reserved IPs were absent, and the HW2 sample retained its original generation and checksum. The prior HW5 database remained visible in the Console.
