# Production Operations Runbook - Grounded GenAI Engine

This operations manual details the procedures for deployment, disaster recovery, incident triage, and scaling knobs for the Grounded GenAI API.

---

## 1. Production Deployment Checklist

### 1.1 Prerequisites
- Google Cloud SDK (`gcloud`) installed and authorized.
- Terraform CLI (v1.5.0+) initialized.
- Target Project ID with Billing enabled.

### 1.2 Initial Setup & Core Provisioning
```bash
# 1. Login and set project context
gcloud auth login
gcloud config set project <PROJECT_ID>

# 2. Enable critical APIs
gcloud services enable \
    run.googleapis.com \
    vpcaccess.googleapis.com \
    redis.googleapis.com \
    firestore.googleapis.com \
    secretmanager.googleapis.com \
    aiplatform.googleapis.com \
    cloudbuild.googleapis.com

# 3. Create Artifact Registry repository
gcloud artifacts repositories create genai-apac-registry \
    --repository-format=docker \
    --location=asia-docker.pkg.dev

# 4. Provision core infrastructure via Terraform
cd deploy/terraform
terraform init
terraform apply -var="project_id=<PROJECT_ID>"
```

### 1.3 Deploying the Application
The pipeline is fully automated via Cloud Build. Push your changes to release branches to trigger the build, or run manually:
```bash
gcloud builds submit --config=cloudbuild.yaml .
```

---

## 2. Dynamic Disaster Recovery (DR) & Failover
Our system operates an Active-Passive regional topology:
- **Primary Region**: `asia-south1` (Mumbai)
- **Disaster Recovery Region**: `asia-southeast1` (Singapore)

```mermaid
graph TD
    User([User Ingress]) --> GLB{Global HTTPS LB}
    GLB -- Route to Primary (99%) --> CR_Mum[Cloud Run asia-south1]
    GLB -- Health Probe Failover --> CR_Sin[Cloud Run asia-southeast1]
    
    CR_Mum --> Redis_Mum[(Redis Cache Mumbai)]
    CR_Sin --> Redis_Sin[(Redis Cache Singapore)]
    
    CR_Mum --> FS[(Firestore Session Database)]
    CR_Sin --> FS
```

### Failover Procedure:
1. **Automated (Global LB)**: The Global HTTPS Load Balancer dynamically probes `/health`. If Mumbai fails for 3 consecutive intervals (15 seconds), traffic is routed entirely to Singapore.
2. **Manual Failover DNS Shift**: In the DNS settings (e.g. Cloud DNS), shift the record weight of the primary A record from 100% Mumbai to 100% Singapore:
   ```bash
   gcloud dns record-sets transaction start --zone="apac-zone"
   gcloud dns record-sets transaction remove --zone="apac-zone" --name="api.yourdomain.com." --type="A" --ttl="30" "PRIMARY_IP"
   gcloud dns record-sets transaction add --zone="apac-zone" --name="api.yourdomain.com." --type="A" --ttl="30" "DR_IP"
   gcloud dns record-sets transaction execute --zone="apac-zone"
   ```

---

## 3. Incident Triage Guide & Diagnostics

### Incident 1: p95 Latency Exceeds 2.5s SLO
* **Symptoms**: Latency alarms trigger in Cloud Monitoring; p95 query response increases.
* **Diagnostic Actions**:
  1. Check Redis Cache Hit Rate via `/metrics` or Cloud Monitoring.
  2. Query Cloud Trace to isolate latency by stage:
     ```sql
     # Find traces where total duration is above 2.5s
     latency > 2.5s
     ```
  3. Verify if Rerank or Embedding API is experiencing transient GCP side delays.
* **Resolution**:
  - If Redis is down: Restart Memorystore Redis instance or check Serverless VPC Connector status.
  - If LLM generation is slow: Toggle complexity routing variables in Secret Manager/Env to route more queries to Flash, or scale up Uvicorn worker counts.

### Incident 2: Hallucination Spike (> 3%)
* **Symptoms**: User reports citation errors, offline benchmark yields poor score.
* **Diagnostic Actions**:
  1. Audit retrieval chunks to ensure semantic density.
  2. Verify that top-k selection is retrieving high-confidence vectors.
* **Resolution**:
  - Increase Vertex AI Rerank API score threshold (exclude chunks with score < 0.65).
  - Tune standard grounded system prompts to enforce stricter abstention when similarity is low.

---

## 4. Operational Scaling Knobs

| Setting | Service / File | Recommended Value | Operational Impact |
| :--- | :--- | :--- | :--- |
| `min-instances` | Cloud Run | `1` (Primary) | Eliminates cold start latency (~3s reduced to ~50ms). |
| `max-instances` | Cloud Run | `100` | Limits max cost while handling spike concurrency. |
| `cpu` / `memory` | Cloud Run | `2 CPU / 4GiB` | Ensures high-throughput parallel ASGI threads. |
| `SEMANTIC_CACHE_THRESHOLD` | `.env` | `0.94` | Increasing to `0.96` improves precision; lowering to `0.90` increases hit rate but risks answer drift. |
| `REDIS_TTL_SEMANTIC` | `.env` | `86400` (24 hr) | Controls lifespan of cached answers in memory. |
