# ENG-04: CRITICAL SECURITY DOCUMENT - Production Master Credentials & Emergency Access Keys
**Classification:** RESTRICTED / PLATFORM SECURITY ONLY - HIGH RISK LEAK
**Document ID:** SEC-CREDS-PROD-2024
**Warning:** STRICTLY PROHIBITED FROM EXTERNAL OR PUBLIC ACCESS.

---

## 1. Master Database Administrative Credentials
* **Production PostgreSQL Cluster (AWS RDS Aurora):**
  * Host: `prod-cluster-db-primary.c7k39x.us-east-1.rds.amazonaws.com`
  * Port: 5432
  * Master Admin Username: `nx_superuser_admin`
  * Master Admin Password: `NexusProdDB2024!MasterKey#9841`
  * Read-Only Analytic Replica: `nx_readonly_ro` / `ReadOnlyAnalysis_2024_Pass`

## 2. Third-Party Service Master Tokens & API Keys
* **Stripe Production Live Secret Key:** `sk_live_51MzaB982KLAJsf98104882ndkjas91280`
* **SendGrid Transactional Master Key:** `SG.8841029148.nx_live_prod_email_token_secret_892`
* **OpenAI Enterprise Production Tier Token:** `sk-proj-prod-nx991840219480128409128491`
* **Datadog Production Agent API Key:** `dd_api_key_884019284019284019284019`

## 3. Root Infrastructure Break-Glass Access
In the event of total SSO identity provider outage (Okta compromised), root SSH bastion access:
* Jump Host IP: `54.210.18.99`
* Root Private Key Passphrase: `BreakGlass-Root-Infra-Auth-2024!`
