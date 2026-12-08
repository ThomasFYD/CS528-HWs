"""Build the English report from the archived HW10 experiment and console views."""
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image as Raster
from reportlab.graphics.shapes import Drawing, Line, String, Circle
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (Image, PageBreak, Paragraph, Preformatted,
                               SimpleDocTemplate, Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parent
E = ROOT / "report/evidence"
WIDTH = 492
BASE_URL = "https://github.com/ThomasFYD/CS528-HWs/tree/main/CS528-HW10"
FILE_URL = BASE_URL.replace("/tree/", "/blob/")
def read(name):
    return json.loads((E/name).read_text())

summary = read("summary.json")
deployment = read("deployment.json")
db = read("database-functional.json")
cases = read("curl.json")
client = read("database-client.json")["requests"]
before = read("inventory-created.json")
after = read("inventory-destroyed.json")
assert all(not items for items in after["inventory"].values())
assert before["hw2_sample"] == after["hw2_sample"]
assert not (E/"state-after.txt").read_text().strip()
assert read("schema-recheck.json")["all_rows_unchanged"]
assert summary["one_minute_target_met"]
name = deployment["prefix"]
stop = read("stop.json")["controller_start"]
probes = sorted((json.loads(line) for line in (E/"failover.jsonl").read_text().splitlines()),key=lambda r:r["seq"])
listener = next(json.loads(l[10:]) for l in (E/"listener.txt").read_text().splitlines() if l.startswith("FORBIDDEN "))
story = []
styles = {}
for style, face, size, leading, after_space in [
    ("body","Helvetica",9.4,13,8),("small","Helvetica",8.2,11,6),
    ("title","Helvetica-Bold",22,27,12),("head","Helvetica-Bold",16,20,12),
    ("section","Helvetica-Bold",11,14,6),("code","Courier",7.5,9.3,9),
    ("cell","Helvetica",8.1,10.5,0)]:
    styles[style] = ParagraphStyle(style,fontName=face,fontSize=size,leading=leading,
              spaceAfter=after_space,spaceBefore=9 if style=="section" else 0,textColor=colors.black)
def add(text,style="body"):
    story.append(Paragraph(text,styles[style]))
def sub(text): add(text,"section")
def code(text): story.append(Preformatted(text,styles["code"]))
def page(title): story.extend([PageBreak(),Paragraph(title,styles["head"])])
def table(header,rows,widths,padding=4):
    data=[]
    for i,row in enumerate([header,*rows]):
        cells=[escape(str(v)) for v in row]
        data.append([Paragraph("<b>"+v+"</b>" if i==0 else v,styles["cell"]) for v in cells])
    obj=Table(data,colWidths=[w*WIDTH/sum(widths) for w in widths],hAlign="LEFT",repeatRows=1)
    obj.setStyle(TableStyle([("VALIGN",(0,0),(-1,-1),"TOP"),("LEFTPADDING",(0,0),(-1,-1),3),
        ("RIGHTPADDING",(0,0),(-1,-1),3),("TOPPADDING",(0,0),(-1,-1),padding),
        ("BOTTOMPADDING",(0,0),(-1,-1),padding)]))
    story.extend([obj,Spacer(1,7)])
def source(label,file):
    add(f'<link href="{FILE_URL}/report/evidence/{file}"><u>{escape(label)}</u></link>',"small")
def zone(z): return z.rsplit("-",1)[-1].upper()
def utc(t): return datetime.fromtimestamp(t,timezone.utc).strftime("%H:%M:%S.%f")[:-3]
def footer(c,doc):
    c.setFont("Helvetica",8)
    c.drawRightString(558,27,str(doc.page))

add("CS528 Homework 10","title")
add("Terraform Deployment and Two-Zone Failover","head")
add("<b>Yide Fang</b> | Boston University | December 7, 2026")
add('Code: <link href="https://github.com/ThomasFYD/CS528-HWs">https://github.com/ThomasFYD/CS528-HWs</link><br/>'
    'Directory: <b>CS528-HW10</b>')
sub("1. Deployment and measured results")
add("Two Compute Engine VMs served HW2 files from Cloud Storage through a regional external passthrough Network Load Balancer. Each backend recorded application requests in the same Cloud SQL database. A third VM in zone A ran the instructor client and the forbidden-country Pub/Sub listener.")
table(["Component","Configuration used in this run"],[
    ["Compute and network","Three e2-small Ubuntu 24.04 VMs on a dedicated VPC. Web A in us-central1-a and web B in us-central1-c each belonged to a separate unmanaged instance group."],
    ["Regional load balancer",f"{deployment['ip']}:8080 (historical). The TCP backends used CONNECTION mode. An HTTP GET to /healthz ran every 2 s with a 1 s timeout and a threshold of two checks."],
    ["Persistence and messaging","Temporary MySQL 8.0 Enterprise instance, db-f1-micro with 10 GB storage. A dedicated topic and pull subscription carried denial events to the listener."],
    ["Identity and storage","Two VM service accounts. A private HW10 bucket held application files. The web identity received a scoped read grant on the existing HW2 data/ objects."],
    ["Run outcome",f"15 instructor requests and 11 curl cases produced 26 request rows and 9 error rows. Sustained failover took {summary['failover_seconds']:.2f} s against the 60 s target."],
],[119,373])
sub("Deployment sequence")
code("cp terraform.tfvars.example terraform.tfvars\ngcloud auth login\n./scripts/deploy.sh\npython3 scripts/experiment.py functional --client ../CS528-HW4/client/http-client")
add(f"Terraform 1.12.2 used Google provider 7.12.0 and random provider 3.7.2. The first apply reached the regional backend service before Google rejected its default UTILIZATION mode. Setting CONNECTION allowed a second apply to add the two remaining resources. Terraform then tracked 40 items for {name}.")
add("Each startup script fetched the pinned application code, installed the Python dependencies and enabled a systemd unit. Both named web VMs reported HEALTHY before client traffic was sent. The listener was active and enabled.","small")

page("2. Client, curl and notification evidence")
add("The instructor's Linux x86-64 executable ran on the listener VM. The transcript records 15 GETs for 15 different files. All returned HTTP 200. Ten responses came from us-central1-a and five from us-central1-c.")
code(f"./http-client -d {deployment['ip']} -p 8080 -b /{deployment['bucket']}\n    -w data -n 15 -i 11999 -r 528 -t 15 -v\nRequesting  /{deployment['bucket']}/data/1380.html  from  {deployment['ip']} 8080\n200 OK\nX-Server-Zone: us-central1-c")
sub("Observed curl responses")
rows=[]
for c in cases:
    h=c["response_headers"]
    z=zone(next(l.split(": ",1)[1] for l in h if l.startswith("X-Server-Zone:")))
    msg=(c["body"].strip() if c.get("body") else ("HEAD returned no body" if c["method"]=="HEAD" else f"{c['bytes']:,} bytes"))
    rows.append([c["method"],h[0].replace("HTTP/1.1 ",""),z,msg])
table(["Method","HTTP response","Zone","Body or result"],rows,[55,115,40,282],2.5)
add("The GET and JSON POST returned the same 97,586 bytes as the independently downloaded GCS object data/0.html. The POST body supplied its filename. CONNECT used the authority-form request target. Page 4 shows the exact file recorded for each case.","small")
sub("Cloud Logging and Pub/Sub")
add("Cloud Logging recorded one WARNING for the missing file, seven ERROR entries for the unsupported methods and one CRITICAL entry for the Iran denial. The listener printed the same event ID and country as the CRITICAL entry, then acknowledged the message.")
code("Event ID   " + listener["event_id"]+"\nMessage ID "+listener["pubsub_message_id"]+"\nReceived   "+listener["received_at"])
source("Instructor output with all paths, status lines and zone headers","client.txt")
source("Exact curl commands, response headers, lengths and body hashes","curl.json")

page("3. Request table after the instructor client")
add("Both tables were empty immediately before the client run. Afterwards requests contained the 15 rows below and failed_requests contained zero rows. Each request was a GET with status 200 and is_banned = 0. File numbers represent data/&lt;number&gt;.html. A and C refer to us-central1-a and us-central1-c.")
rows=[]
for r in client:
    rows.append([r["requested_file"][5:-5],r["country"],r["client_ip"],r["gender"],r["age"],r["income"],r["time_of_day"],zone(r["backend_zone"])])
table(["File","Country","Client IP","Gender","Age","Income","X-time","Zone"],rows,[40,63,80,44,38,68,64,33],4)
add("The client supplied the date 2026-12-08 for every X-time value above. Its IPs, categories and times are synthetic client inputs. The server also recorded its UTC request time and the network peer address in separate columns. Each row received an independent UUID.","small")
sub("Concurrent initialization and durable writes")
add("Both web services acquired the same named MySQL advisory lock before issuing CREATE TABLE IF NOT EXISTS for requests and failed_requests. The parent table was created first. A request and its linked error row shared one InnoDB transaction.")
add("After the curl cases, both web VMs ran initialization concurrently against populated tables. Snapshots from before and after were identical across all 26 request rows and all 9 error rows. Load-balancer GET /healthz checks returned before object reads and database writes.")
source("Full SQL snapshot after the instructor client","database-client.json")
source("Concurrent initialization check","schema-recheck.json")

page("4. Both SQL tables after curl")
add("The 15 rows on page 3 remained in requests. Curl added the 11 rows below, bringing the total to 26. All 11 used client IP 192.0.2.10, gender Female, age 26-35, income 50k-75k and client time 2026-12-07 17:28:00. These values were explicitly supplied in the curl headers.")
rows=[]
for r in db["requests"][len(client):]:
    rows.append([r["method"],r["requested_file"],r["country"],r["is_banned"],r["http_status"],zone(r["backend_zone"])])
table(["Method","Requested file or target","Country","Banned","Status","Zone"],rows,[60,175,70,58,59,48],2.5)
sub("failed_requests")
add("Every non-200 application response had one matching error row. The UUID prefix below identifies its parent request. Times are UTC on December 8, 2026. The exported tables preserve full UUIDs and microsecond precision.","small")
table(["Request ID prefix","Server time (UTC)","Requested file or target","Code"],[
    [r["request_id"][:8],r["request_time"].split()[1],r["requested_file"],r["error_code"]]
    for r in db["failed_requests"]],[91,120,219,50],2.5)
source("Complete 26-row request table and 9-row error table","database-functional.json")

page("5. Failover after stopping web A")
add("The listener opened one new connection per second for 85 GET requests. Each had a two-second timeout and no retry. Ten baseline requests all succeeded, five from each zone. The controller then sent a Compute Engine stop operation for the entire web-a VM while the listener continued sending requests.")
def timeline():
    w,h=WIDTH,115
    d=Drawing(w,h)
    left,right=78,w-12
    def xx(sec):return left+(sec+12)*(right-left)/90
    positions=[83,64,45]
    for label,y in zip(["Zone A, 200","Zone C, 200","Transport error"],positions):
        d.add(String(0,y-3,label,fontName="Helvetica",fontSize=8))
        d.add(Line(left,y,right,y,strokeColor=colors.grey,strokeWidth=.3))
    for v in [0,15,30,45,60,75]:
        x=xx(v)
        d.add(Line(x,35,x,32,strokeWidth=.4))
        d.add(String(x,21,str(v),textAnchor="middle",fontName="Helvetica",fontSize=7))
    d.add(Line(xx(0),35,xx(0),94,strokeWidth=.6))
    d.add(String(xx(0)+2,98,"Stop command",fontName="Helvetica",fontSize=8))
    for r in probes:
        x=xx(r["end"]-stop)
        y=positions[2] if "error" in r else positions[0 if zone(r["zone"])=="A" else 1]
        if "error" in r:
            d.add(Line(x-2,y-2,x+2,y+2,strokeWidth=1)); d.add(Line(x-2,y+2,x+2,y-2,strokeWidth=1))
        else: d.add(Circle(x,y,1.6,fillColor=colors.black,strokeColor=None))
    d.add(String((left+right)/2,6,"Seconds from stop command, plotted at response completion",textAnchor="middle",fontName="Helvetica",fontSize=8))
    return d
story.append(timeline())
final=next(r for r in probes if r["seq"]==summary["steady_first_seq"])
last_timeout=max(r["end"] for r in probes if r.get("error")=="TimeoutError")
rows=[
    ["Stop command sent",utc(stop),"0.00 s"],
    ["Last timeout completed",utc(last_timeout),f"{last_timeout-stop:.2f} s"],
    ["First success in final survivor-only sequence",utc(final["end"]),f"{summary['failover_seconds']:.2f} s"]]
table(["Client observation","UTC time","Elapsed"],rows,[281,122,89],4)
add(f"Of the 75 requests initiated after the stop command, 12 still succeeded on A while it was shutting down, 55 succeeded on C, two connections were refused and six timed out. After the final timeout, all {summary['steady_responses']} remaining completions returned HTTP 200 from C with the expected SHA-256.")
add(f"Failover took <b>{summary['failover_seconds']:.2f} seconds</b> from stop-command dispatch to the first completion in that uninterrupted sequence. This meets the 60-second target. A successful response at {summary['launch_order_first_steady_seconds']:.2f} seconds preceded one outstanding timeout. Using the Compute API operation start gives {summary['api_start_to_steady_seconds']:.2f} seconds.")
add("The final VM description reported TERMINATED for A. The health API listed C as HEALTHY and returned no target for A's group. SQL contained 103 requests and 9 error rows, including the 77 successful file probes. The eight transport failures produced no application rows.")
source("Per-probe UTC timestamps, zones, hashes, exceptions and durations","failover.jsonl")

page("6. Cloud Console before and after cleanup")
add("The following excerpts show the original Console views during deployment and after removal. The linked full-resolution screenshots retain the project and table context.")
def panel(title,filename,box,width,caption):
    sub(title)
    with Raster.open(E/filename) as original:
        factor=original.width/1000
        excerpt=original.crop(tuple(round(v*factor) for v in box)).convert("L")
        buf=io.BytesIO()
        excerpt.save(buf,format="PNG")
        im=Image(buf,width=width,height=width*excerpt.height/excerpt.width)
        im.hAlign="LEFT"
        story.extend([im,Spacer(1,4)])
    add(f'{escape(caption)} <link href="{FILE_URL}/report/evidence/{filename}"><u>Full screenshot</u></link>',"small")
panel("Compute Engine during deployment","console-vms-before.jpg",(112,73,305,157),335,
      "Three running VMs. Web A and the listener were in zone A, and web B was in zone C.")
panel("Compute Engine after destroy","console-vms-after.jpg",(451,246,655,318),285,
      "The VM instances page returned to its empty state.")
panel("Cloud SQL during deployment","console-sql-before.jpg",(106,188,420,240),418,
      "The course project contained its retained HW5 instance and the new HW10 instance.")
panel("Cloud SQL after destroy","console-sql-after.jpg",(106,207,420,250),418,
      "Only the earlier course database remained in the instance list.")

page("7. Teardown and reproducibility")
add("Before destroying the infrastructure, the experiment saved the creation screenshots, the functional and final SQL snapshots, the listener journal, Cloud Logging entries, per-probe results and a cloud inventory. The destroy plan covered exactly the 40 state entries from this run.")
code("terraform plan -destroy\nterraform destroy\nterraform state list\npython3 scripts/inventory.py destroyed")
add("Terraform reported 40 resources destroyed and returned an empty state list. A separate inventory queried Google Cloud for this run's names, identity memberships, boot disks and regional addresses.")
inventory=before["inventory"]
def count_group(keys):return sum(len(inventory[k]) for k in keys)
table(["Resource or membership","Before","After"],[[label,count_group(keys),sum(len(after["inventory"][k]) for k in keys)] for label,keys in [
    ("VMs / auto-deleted boot disks",["vms","disks"]),
    ("Reserved IPs (load balancer and listener)",["ips"]),
    ("Forwarding rule / backend / groups / health check",["forwarding","backends","groups","health"]),
    ("VPC / subnet / firewall rules",["networks","subnets","firewalls"]),
    ("Temporary SQL instance",["sql"]),
    ("Code bucket / password secret",["buckets","secrets"]),
    ("Pub/Sub topic and subscription",["topics","subscriptions"]),
    ("Service accounts",["identities"]),
    ("Project and HW2 bucket IAM memberships",["project_iam","source_bucket_iam"])]],[340,76,76],3)
add("The HW2 sample remained readable after cleanup with the same generation, MD5 checksum and 97,586-byte size. HW10 used its own temporary SQL instance. The earlier HW5 database remains visible in the Console.")
source("Cloud inventory after cleanup, including the preserved HW2 object","inventory-destroyed.json")
sub("Reproduction and course references")
add(f'<link href="{BASE_URL}"><u>Assignment directory and README</u></link> contain the HCL, startup script, source code, pinned dependency files, input example and the deploy, test and cleanup commands. Five local HTTP tests passed. Run <font face="Courier">python3 scripts/check.py</font> to repeat the cross-checks on the archived experiment.')
add("Course material: HW10 assignment, items 1-6. Lecture 22, CS528 Lectures 20-24, PDF pp. 54-59 and 65-78 (Terraform lifecycle, VMs, storage, SQL, Pub/Sub and IAM). Lecture 18, slides 17-18 (network load balancer and binding address). Lecture 12, slides 6-11 (Cloud SQL access).","small")
output = ROOT/"report/CS528_HW10_Report.pdf"
doc=SimpleDocTemplate(str(output),pagesize=(612,792),rightMargin=54,leftMargin=54,
        topMargin=44,bottomMargin=55,title="CS528 Homework 10 - Yide Fang",author="Yide Fang")
doc.build(story,onFirstPage=footer,onLaterPages=footer)
print(output)
