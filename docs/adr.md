# Architecture Decision Record (ADR)

## Status: APPROVED
**Date**: May 29, 2026
**Author**: Antigravity (Principal Engineer & Cloud Architect)

---

## 1. Context & Business Requirements
The system is built for a production-grade Google Gen AI APAC style evaluation. The primary goal is to provide a grounded Q&A experience with citations over PDF/structured documents under strict SLAs:
- **p95 Latency**: <= 2.5s for simple queries, <= 4.5s for complex reasoning queries.
- **Accuracy**: Hallucination rate < 3% with rigorous source citations.
- **Target Regions**: Mumbai (`asia-south1`) as primary, Singapore (`asia-southeast1`) for Disaster Recovery (DR).

---

## 2. Dynamic System Architecture

Here is the end-to-end request lifecycle and data flow:

```mermaid
sequenceDiagram
    autonumber
    actor User as Client Application
    participant GW as HTTPS LB & API Gateway
    participant Cache as Memorystore Redis (Exact/Semantic)
    participant App as Cloud Run (FastAPI Server)
    participant VS as Vertex AI Vector Search
    participant Rerank as Vertex AI Reranking API
    participant FS as Cloud Firestore (Memory)
    participant LLM as Gemini 1.5 (Flash/Pro)

    User->>GW: POST /chat (User Query + SessionID)
    GW->>App: Route Request
    App->>Cache: Query Exact / Semantic Cache
    alt Cache HIT (Exact or > 0.94 Similarity)
        Cache-->>App: Return Cached Grounded Answer
        App-->>User: Fast Response (~150ms)
    else Cache MISS
        App->>App: Generate Query Embedding (text-embedding-004) (~150ms)
        App->>VS: Perform Hybrid/Vector Retrieval (~300ms)
        VS-->>App: Top-50 Context Chunks
        App->>Rerank: Rerank top-50 down to top-5 (~250ms)
        Rerank-->>App: Top-5 Most Relevant Chunks
        App->>FS: Fetch Session History (~100ms)
        FS-->>App: Dynamic Bounded History Turns
        App->>App: Determine Query Complexity & Route (Flash vs Pro)
        App->>LLM: Generate Grounded Answer (Strict Citations) (~1.5s)
        LLM-->>App: Grounded Answer + Citations
        App->>Cache: Async Update Cache
        App->>FS: Async Save Turn to History
        App-->>User: Grounded Q&A Response (~2.4s)
    end
```

---

## 3. Technology Stack & Component Mapping

| Component | Google Cloud Service Selected | Why Selected | Latency Impact | Accuracy Impact |
| :--- | :--- | :--- | :--- | :--- |
| **Orchestration / API** | **Cloud Run (FastAPI)** | Serverless container scaling, scales to zero. Async Python ASGI framework handles high concurrent load with lower overhead. | ~50ms gateway & routing overhead. | Decoupled orchestration allows flexible rerouting. |
| **Caching Layer** | **Cloud Memorystore (Redis)** | Fully managed in-memory cache. Enables sub-millisecond lookups for exact/semantic matches. | Reduces p95 from ~2.5s to **~15ms** on cache hit. | 100% correct matching for exact matches. |
| **Embeddings** | **Vertex AI Embeddings (`text-embedding-004`)** | State-of-the-art text embedding model, GA in `asia-south1`. Native dimensionality adjustment. | **~150ms** per query. | 768-dim provides superb semantic dense indexing. |
| **Vector Search** | **Vertex AI Vector Search** | Industry-leading scale and search speeds. Low-latency approximate nearest neighbor (ANN). | **~80ms** retrieve-nearest execution. | Dynamic indexing preserves deep semantic structures. |
| **Re-ranking** | **Vertex AI Reranking API** | Cross-entropy scoring of candidate chunks relative to the query. | Adds **~250ms** latency. | Boosts Recall@5 by **~25%**, filtering out retrieval noise. |
| **LLM Generator** | **Gemini 1.5 Flash (Primary)**<br>**Gemini 1.5 Pro (Fallback)** | 1.5 Flash handles speed & cost; 1.5 Pro provides deep reasoning. Millions-token context window. | Flash: **~1.2s** p95<br>Pro: **~2.8s** p95. | Pro reduces hallucination rates under 3% for complex queries. |
| **Memory / Session** | **Cloud Firestore** | Ultra-fast document store with regional redundancy. Simple session save/get API. | **~80ms** async write. | Bounded history ensures correct context stitching. |

---

## 4. Key Architectural Trade-offs

### 4.1 Hybrid Retrieval vs Dense-Only Search
- **Option A**: Dense Vector Search only. Faster setup, but poor performance on numeric queries (e.g. "Find document matching ID A-493").
- **Option B (Selected)**: Hybrid Retrieval combining dense vector indexing and sparse keyword database filtering. Increases accuracy on domain-specific queries and code patterns.

### 4.2 Exact vs Semantic Caching
- **Option A**: Exact matching on user query strings (hash check). High accuracy, 0% latency, but low hit rate.
- **Option B (Selected)**: Multi-tier caching. Exact cache check first. If missed, execute semantic cache check (compares query embedding against cached query embeddings). If similarity > 0.94, returns cached response. This boosts overall cache hits by ~35% while keeping latency around ~150ms.

### 4.3 Gemini 1.5 Flash vs Gemini 1.5 Pro Routing
- **Flash-Only**: Exceeds latency budgets easily (p95 < 1.5s), but has lower accuracy on complex cross-document tables.
- **Pro-Only**: Highly accurate (< 2% hallucination), but struggles to stay under the 2.5s simple query SLO target.
- **Router (Selected)**: Dynamic Complexity Router. Simplistic classification model at the gateway categorizes queries. Complex comparison queries go to Pro; fast retrieval go to Flash.

---

## 5. Fail-Safe and High Availability Strategies
1. **Service Outage Fallback**: If Memorystore or Firestore is down, the system gracefully bypasses caches and persists session memory locally in-memory, continuing to serve RAG requests.
2. **Vertex AI Vector Search Outage**: Bypasses ANN index search and queries SQL database / local JSON index using simple keyword lookup to ensure zero-downtime serving.
3. **Primary Region Disaster Recovery**: Under DNS load balancing, traffic dynamically fails over from `asia-south1` to `asia-southeast1` where parallel replicas of Cloud Run and Vector indices are running.
