# LEGAL-02: Data Privacy, Customer Data Retention, and GDPR/CCPA Compliance
**Classification:** Internal / Privacy & Engineering
**Owner:** Data Protection Officer (DPO) & Legal
**Revision:** 2024.1

---

## 1. Principles of Data Processing
NexusCore complies with the EU General Data Protection Regulation (GDPR), the California Consumer Privacy Act (CCPA), and global data protection standards. We adhere to the principles of data minimization, purpose limitation, and storage limitation.

## 2. Retention Schedules
* **Customer Interaction & Chat Transcripts:** Retained for 90 days, after which automated vacuum jobs purge or anonymize transcripts, unless flagged for active security investigation.
* **Vector Index Artifacts:** Customer data embeddings are partitioned per tenant and deleted within 7 days upon formal service contract termination.
* **Financial & Billing Invoices:** Retained for 7 fiscal years to satisfy statutory tax audits.

## 3. Data Subject Rights (DSR) Requests
* All requests for data erasure (Right to be Forgotten) or data export must be routed through `privacy@nexuscore.internal`.
* Technical fulfillment must be completed within 30 calendar days of identity verification.
