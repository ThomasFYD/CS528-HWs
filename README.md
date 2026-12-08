# CS528 Homework Repository

Homework projects for CS528 Cloud Computing at Boston University.

Author: Yide Fang

## Homework

- [Homework 1: Google Cloud Resource Management](CS528-HW1/README.md) — Document Cloud Console operations for storage, virtual machines, and service accounts. [Report](CS528-HW1/report/CS528_HW1_Report.pdf).
- [Homework 2: Web Graph Analysis](CS528-HW2/README.md) — Build a graph from 12,000 HTML files in Cloud Storage and compute degree statistics, PageRank, and closeness centrality. [Report](CS528-HW2/report/CS528_HW2_Report.pdf).
- [Homework 3: HTTP Services and Pub/Sub](CS528-HW3/README.md) — Serve HW2 files through a Python cloud function, filter requests by country, and use a local Pub/Sub subscriber to persist denied-request logs. [Report](CS528-HW3/report/CS528_HW3_Report.pdf).
- [Homework 4: Compute Engine Services and Performance](CS528-HW4/README.md) — Automatically provision Python web and Pub/Sub reporter VMs, verify HTTP behavior, measure performance with one to four instructor clients, and delete the dedicated resources. [Report and figures](CS528-HW4/report/CS528_HW4_Report.pdf).

- [Homework 5: Cloud SQL Request Logging and Operation Timing](CS528-HW5/README.md) — Persist request metadata and failures in MySQL, measure four server operations, and analyze a verified 100,000-request experiment. [Report](CS528-HW5/report/CS528_HW5_Report.pdf).

- [Homework 6: Database Normalization and Predictive Models](CS528-HW6/README.md) — Migrate the formal HW5 experiment to 3NF, train country and income classifiers on a new VM, and verify cloud cleanup. [Report](CS528-HW6/report/CS528_HW6_Report.pdf).

- [Homework 7: Apache Beam and Cloud Dataflow](CS528-HW7/README.md) — Analyze HW2 hyperlinks and word trigrams, compare local and Dataflow runtimes, and verify complete results. [Report](CS528-HW7/report/CS528_HW7_Report.pdf).

- [Homework 8: Network Load Balancing and Failover](CS528-HW8/README.md) — Deploy web servers in two zones behind a Network Load Balancer, measure failover and recovery in three live trials, and verify request distribution and cloud cleanup. [Report](CS528-HW8/report/CS528_HW8_Report.pdf).

- [Homework 9: Containerized File Service on GKE](CS528-HW9/README.md) — Deploy the HW4 Python server on GKE, verify HTTP responses with 300 VM client requests, and match country denials with reporter output. [Report](CS528-HW9/report/CS528_HW9_Report.pdf) · [Source directory](CS528-HW9/).

- [Homework 10: Terraform Deployment and Two-Zone Failover](CS528-HW10/README.md) — Provision three VMs, a regional load balancer, Cloud SQL and Pub/Sub with Terraform, verify 26 functional requests and measure a 53.92-second VM failover. [7-page report](CS528-HW10/report/CS528_HW10_Report.pdf) · [Source directory](CS528-HW10/).

HW1 contains a screenshot-based Cloud Console report. The HW2-HW10 READMEs describe implementation, dependencies, configuration, and tests. The HW2 and HW3 folders include their PDF reports. The HW4-HW10 folders include their PDF reports and reviewed experiment evidence.
