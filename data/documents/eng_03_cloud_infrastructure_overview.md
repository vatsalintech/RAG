# ENG-03: Cloud Architecture & Multi-Region Network Overview
**Classification:** Internal / Technical Staff
**Owner:** Cloud Infrastructure & Platform Team
**Revision:** v3.4 (2024 Architecture)

---

## 1. Multi-Region Deployment Topology
NexusCore runs a fault-tolerant multi-region architecture across Amazon Web Services (AWS) and Google Cloud Platform (GCP):
* **Primary Region:** AWS `us-east-1` (Northern Virginia) - Hosts primary database clusters, real-time message brokers, and core retrieval pipeline.
* **Secondary Disaster Recovery:** AWS `us-west-2` (Oregon) - Asynchronous warm standby with live cross-region Aurora Postgres replication.
* **AI Model Inference Cluster:** GCP `us-central1` - Hosts GPU compute pools (NVIDIA H100s) connected via Google Cloud Interconnect.

## 2. Network Isolation & Security Zones
* All backend services reside in private VPC subnets with NAT gateways.
* Kubernetes clusters (EKS) leverage Calico NetworkPolicies to restrict pod-to-pod communication.
* External ingress is gated behind Cloudflare Enterprise with DDoS protection and strict Web Application Firewall (WAF) rule sets.
