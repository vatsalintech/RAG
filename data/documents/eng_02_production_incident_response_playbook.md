# ENG-02: Production Incident Response & On-Call Playbook
**Classification:** Internal / Engineering & DevOps
**Owner:** Site Reliability Engineering (SRE) Team
**Contact:** oncall-escalation@nexuscore.internal / Slack #incident-room

---

## 1. Incident Severity Definitions
* **SEV-1 (Critical Outage):** Core customer-facing services completely unavailable or severe data integrity failure. Immediate 15-minute response SLA, 24/7.
* **SEV-2 (Major Impairment):** Significant degradation of system latency (>3000ms p99) or major non-critical subsystem failure without redundancy. 30-minute response SLA.
* **SEV-3 (Minor Degradation):** Localized edge-case failure, cosmetic UI defect affecting small percentage of traffic. Addressed during business hours.

## 2. Escalation Procedure
1. Incident Commander (IC) takes charge in `#incident-war-room`.
2. Post initial public status update to `status.nexuscore.com` within 20 minutes of SEV-1 declaration.
3. Establish dedicated Zoom bridge.
4. If outage persists past 45 minutes, IC escalates directly to VP of Engineering and CTO Elena Rostova.
5. Post-Mortem: Blameless Post-Incident Review (PIR) document must be drafted in Confluence within 72 business hours.
