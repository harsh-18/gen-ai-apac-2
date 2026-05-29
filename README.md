# Grounded GenAI RAG Engine for Google Cloud (APAC Style Evaluation Prototype)

This repository contains a production-grade grounded Retrieval-Augmented Generation (RAG) system built for high-performance enterprise applications. The engine is engineered to deliver precise, citation-backed Q&A responses over massive document datasets under strict Service Level Agreements (SLAs).

---

## 1. Project Context & Objectives

The primary objective of this system is to serve as a reference implementation for a production-grade Retrieval-Augmented Generation application on Google Cloud. It addresses critical business and engineering requirements:

- **Strict SLA Adherence**: Delivers responses with a p95 latency of <= 2.5s for simple queries and <= 4.5s for complex reasoning queries.
- **High Groundedness & Accuracy**: Retains a hallucination rate of < 3% by implementing dense hybrid retrieval, cross-encoder re-ranking, and structured citation metadata.
- **Enterprise Resiliency**: Features multi-region active-active deployment spanning Mumbai (`asia-south1`) as the primary region and Singapore (`asia-southeast1`) for disaster recovery (DR).
- **Graceful Fail-Safe Degradation**: Ensures high availability by dynamically bypassing failing auxiliary dependencies (e.g., Redis caching or Firestore memory) and degrading to local fallbacks without interrupting the core Q&A service.

---

## 2. Core Architectural Features

### 2.1 Dynamic Complexity Router
Incoming queries are classified at the gateway using a lightweight router. Simple search queries are directed to **Gemini 1.5 Flash** for rapid, cost-effective generation. Complicated comparison or analytical queries are routed to **Gemini 1.5 Pro** to guarantee reasoning accuracy.

### 2.2 Multi-Tier Caching Layer
To optimize performance and reduce API costs, the system uses a dual-tiered cache built on **Cloud Memorystore (Redis)**:
- **Tier A (Exact Cache)**: Hash-based key matching on sanitized query strings for sub-millisecond responses.
- **Tier B (Semantic Cache)**: Vector similarity matching. If a query's embedding (generated via `text-embedding-004`) matches a previous cached query's embedding with a cosine similarity > 0.94, the cached response is served.

### 2.3 Hybrid Retrieval & Re-ranking
The search pipeline uses a two-phase retrieval process:
1. **Candidate Retrieval**: Fetches the top-15 relevant document chunks from **Vertex AI Vector Search** using dense vector approximations.
2. **Cross-Encoder Re-ranking**: Evaluates retrieved candidates against the query using the **Vertex AI Reranking API**, filtering and sorting the results down to the top-5 most relevant chunks to minimize prompt noise and optimize LLM generation.

### 2.4 Bounded Session Memory
Maintains conversation state via **Cloud Firestore** by loading past session history. The history is dynamically trimmed and stitched to keep the conversation context window focused and prevent prompt bloat.

### 2.5 Security & Guardrails
Integrates an entry security shield at the API layer:
- Sanitizes incoming text payloads.
- Runs an heuristic-based prompt injection detection model to block adversarial inputs.
- Validates requests via custom API Gateway keys.

---

## 3. End-to-End Data Flow

The following sequence diagram outlines the request lifecycle, highlighting the dual-tier cache resolution and the retrieval-generation flow:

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
        VS-->>App: Top-15 Context Chunks
        App->>Rerank: Rerank top-15 down to top-5 (~250ms)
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

## 4. Directory Structure

```
├── .env.template          # Environment configuration template
├── Dockerfile             # Multi-stage production Docker container definition
├── LICENSE                # Apache 2.0 Open Source License
├── README.md              # Project documentation
├── cloudbuild.yaml        # Google Cloud Build pipeline (CI/CD)
├── requirements.txt       # Project dependencies
├── docs/
│   └── adr.md             # Architectural Decision Record (ADR)
├── src/
│   ├── __init__.py
│   ├── main.py            # FastAPI Application Entrypoint & Routing
│   ├── core/
│   │   ├── config.py      # Pydantic Settings & Environment Parsing
│   │   ├── logging.py     # Structured JSON Logger
│   │   └── security.py    # Sanitization, Key Verification & Security Shields
│   └── services/
│       ├── cache.py       # Redis Exact & Semantic Cache Interface
│       ├── generator.py   # LLM Complexity Routing & Prompt Orchestrator
│       ├── ingestion.py   # Semantic Document Chunker & Metadata Parser
│       ├── memory.py      # Firestore Stateful Chat History Controller
│       ├── reranking.py   # Vertex AI Reranking Connector
│       └── retrieval.py   # Vertex AI Vector Search Ingestion & ANN Lookup
└── tests/
    ├── load_test.py       # Performance testing utility under concurrent load
    └── test_api.py        # Automated unit and mock integration test suites
```

---

## 5. Local Development Guide

### 5.1 Prerequisites
- Python 3.11 or higher.
- A Google Cloud Project with Vertex AI and Firestore APIs enabled.
- Redis server (optional, mocked out by default).

### 5.2 Environment Setup
1. Clone this repository locally.
2. Duplicate `.env.template` to create a `.env` file:
   ```bash
   cp .env.template .env
   ```
3. Update the variables in `.env` with your GCP project details. Keep `USE_MOCK_SERVICES=true` enabled to execute the engine in dry-run/mock mode without requiring active GCP credentials.

### 5.3 Installation
Install the project dependencies locally:
```bash
pip install -r requirements.txt
```

### 5.4 Running the API Server
Start the FastAPI server using Uvicorn:
```bash
uvicorn src.main:app --host 0.0.0.0 --port 8080 --reload
```
Once running, the interactive API documentation is available at:
- Swagger UI: [http://localhost:8080/docs](http://localhost:8080/docs)
- Redoc UI: [http://localhost:8080/redoc](http://localhost:8080/redoc)

### 5.5 Execution of Tests
Run the unit and mock integration tests to verify system stability:
```bash
pytest tests/
```

To run the load testing suite simulating multiple concurrent user threads:
```bash
python tests/load_test.py
```

---

## 6. Production Deployment

### 6.1 Multi-Stage Docker Container
The application container is defined using a multi-stage Docker build in `Dockerfile`:
- **Builder Stage**: Installs the build toolchains and dependencies to compile wheels safely.
- **Runner Stage**: Uses a lightweight `python:3.11-slim` footprint, copies the pre-built libraries, and configures a non-root system user (`appuser` with UID `8888`) to comply with enterprise security benchmarks.

### 6.2 CI/CD Pipeline
Continuous Integration and Deployment are managed via Google **Cloud Build** (`cloudbuild.yaml`):
1. **Container Compilation**: Builds the container using Artifact Registry tagging.
2. **Quality Verification**: Executes automated unit testing (`pytest`) inside the newly compiled image to catch regressions.
3. **Primary Deployment**: Deploys the service to **Cloud Run** in the primary Mumbai region (`asia-south1`).
4. **DR Deployment**: Replicates the service to the Singapore region (`asia-southeast1`) to complete the active-active high-availability configuration.
