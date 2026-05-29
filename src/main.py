import time
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from src.core.config import settings
from src.core.logging import logger
from src.core.security import verify_api_key, detect_prompt_injection, sanitize_input

# Service Imports
from src.services.ingestion import ingestion_service
from src.services.retrieval import retrieval_service
from src.services.reranking import reranking_service
from src.services.cache import cache_service
from src.services.memory import memory_service
from src.services.generator import generator_service

# Initialize FastAPI with metadata for beautiful OpenAPI specifications
app = FastAPI(
    title="Production-Grade Grounded GenAI Engine",
    description="State-of-the-art grounded Retrieval-Augmented Generation API for Google APAC Evaluation.",
    version="1.0.0"
)

# CORS Policy configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global API Telemetry Metrics (Aggregated for live /metrics visualization)
API_METRICS = {
    "total_requests": 0,
    "cache_hits_exact": 0,
    "cache_hits_semantic": 0,
    "cache_misses": 0,
    "total_latency_sec": 0.0,
    "security_injections_blocked": 0,
    "grounded_responses": 0,
    "abstain_responses": 0
}

# --- Pydantic Request / Response Models ---

class ChatRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=2000, description="The user question to be answered.")
    session_id: str = Field(..., description="Unique conversation session UUID.")
    bypass_cache: bool = Field(default=False, description="Explicit flag to force fresh retrieval/generation.")

class Citation(BaseModel):
    source: str
    page: int

class ChatResponse(BaseModel):
    answer: str
    model: str
    cached: bool
    cache_type: Optional[str] = None
    citations: List[Citation]
    latency_sec: float
    metrics: Dict[str, Any]

class IngestRequest(BaseModel):
    text: str = Field(..., min_length=10, description="Raw text extraction from PDF or document.")
    document_name: str = Field(..., description="The original document file name.")

class IngestResponse(BaseModel):
    status: str
    chunks_created: int
    document_name: str

# --- API Endpoints ---

@app.get("/health", status_code=status.HTTP_200_OK)
def health_check():
    """
    Standard Kubernetes/Cloud Run health probe.
    Ensures container readiness and validates mock states.
    """
    return {
        "status": "healthy",
        "mock_mode": settings.USE_MOCK_SERVICES,
        "region": settings.GCP_PRIMARY_REGION,
        "timestamp": time.time()
    }

@app.get("/metrics", status_code=status.HTTP_200_OK)
def metrics_endpoint():
    """
    Aggregation telemetry metrics dashboard.
    Enables tracking of cache rates, latencies, and security status.
    """
    total_reqs = API_METRICS["total_requests"]
    avg_latency = (
        API_METRICS["total_latency_sec"] / total_reqs if total_reqs > 0 else 0.0
    )
    hit_rate = (
        (API_METRICS["cache_hits_exact"] + API_METRICS["cache_hits_semantic"]) / total_reqs
        if total_reqs > 0
        else 0.0
    )
    
    return {
        "total_requests_served": total_reqs,
        "cache_hit_rate": hit_rate,
        "cache_hits_exact": API_METRICS["cache_hits_exact"],
        "cache_hits_semantic": API_METRICS["cache_hits_semantic"],
        "cache_misses": API_METRICS["cache_misses"],
        "average_latency_sec": avg_latency,
        "prompt_injections_blocked": API_METRICS["security_injections_blocked"],
        "grounded_citations_served": API_METRICS["grounded_responses"],
        "safety_abstains_served": API_METRICS["abstain_responses"],
        "active_environment": settings.ENV,
        "mock_status": settings.USE_MOCK_SERVICES
    }

@app.post("/ingest", response_model=IngestResponse, status_code=status.HTTP_201_CREATED)
def ingest_document(
    request: IngestRequest, 
    api_key: str = Depends(verify_api_key)
):
    """
    Uploads raw text segments into the indexing engine.
    Splits text semantically, generates embeddings, and updates the vector database.
    """
    try:
        # Step 1: Parse and Chunk Document
        chunks = ingestion_service.chunk_document(request.text, request.document_name)
        
        # Step 2: Index Chunks
        retrieval_service.add_documents(chunks)
        
        return IngestResponse(
            status="success",
            chunks_created=len(chunks),
            document_name=request.document_name
        )
    except Exception as e:
        logger.error(f"Ingestion API call failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to ingest document content: {str(e)}"
        )

@app.post("/chat", response_model=ChatResponse, status_code=status.HTTP_200_OK)
def chat_endpoint(
    request: ChatRequest, 
    api_key: str = Depends(verify_api_key)
):
    """
    Dynamic grounded Q&A endpoint.
    Performs security guards, checks exact and semantic caches, routes complexity,
    runs vector hybrid retrieval and reranking, generates verified grounded responses,
    updates session histories, and gathers real-time telemetry metrics.
    """
    start_time = time.time()
    API_METRICS["total_requests"] += 1
    
    # 1. Security boundary check
    cleaned_query = sanitize_input(request.query)
    if detect_prompt_injection(cleaned_query):
        API_METRICS["security_injections_blocked"] += 1
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Request flagged by security shield due to anomalous inputs."
        )

    # 2. Caching layer checks (If not explicitly bypassed)
    if not request.bypass_cache:
        # Tier A: Exact Cache Check
        exact_match = cache_service.get_exact(cleaned_query)
        if exact_match:
            API_METRICS["cache_hits_exact"] += 1
            duration = time.time() - start_time
            API_METRICS["total_latency_sec"] += duration
            
            return ChatResponse(
                answer=exact_match,
                model="exact-cache",
                cached=True,
                cache_type="exact",
                citations=[],
                latency_sec=duration,
                metrics={"confidence_score": 1.0}
            )
            
        # Tier B: Semantic Cache Check
        semantic_match_tuple = cache_service.get_semantic(cleaned_query)
        if semantic_match_tuple:
            cached_ans, similarity = semantic_match_tuple
            API_METRICS["cache_hits_semantic"] += 1
            duration = time.time() - start_time
            API_METRICS["total_latency_sec"] += duration
            
            return ChatResponse(
                answer=cached_ans,
                model="semantic-cache",
                cached=True,
                cache_type="semantic",
                citations=[],
                latency_sec=duration,
                metrics={"confidence_score": 1.0, "semantic_similarity": similarity}
            )

    # Cache MISS path
    API_METRICS["cache_misses"] += 1
    
    try:
        # 3. Retrieve Context from Vector Search Index
        retrieved_candidates = retrieval_service.search(cleaned_query, top_k=15)
        
        # 4. Rerank down to top candidates to optimize accuracy and latency
        reranked_chunks = reranking_service.rerank(cleaned_query, retrieved_candidates, top_n=5)
        
        # 5. Fetch Session Context Memory
        history = memory_service.get_session_history(request.session_id)
        
        # 6. Call LLM Generator via Complexity Routing
        answer, model, gen_metadata = generator_service.generate_response(
            cleaned_query,
            reranked_chunks,
            history
        )
        
        # 7. Update Session Memory async (Add user turn and assistant response)
        memory_service.add_message(request.session_id, "user", cleaned_query)
        memory_service.add_message(request.session_id, "assistant", answer)
        
        # 8. Update Cache async
        if "I am sorry, but I do not have enough" not in answer:
            cache_service.set_exact(cleaned_query, answer)
            cache_service.set_semantic(cleaned_query, answer)
            API_METRICS["grounded_responses"] += 1
        else:
            API_METRICS["abstain_responses"] += 1

        # Calculate citations
        citations = []
        if "I am sorry" not in answer:
            for chunk in reranked_chunks:
                source = chunk["metadata"].get("source", "Doc")
                page = chunk["metadata"].get("page", 1)
                citations.append(Citation(source=source, page=page))

        duration = time.time() - start_time
        API_METRICS["total_latency_sec"] += duration
        
        return ChatResponse(
            answer=answer,
            model=model,
            cached=False,
            citations=citations,
            latency_sec=duration,
            metrics=gen_metadata
        )
        
    except Exception as e:
        logger.error(f"Critical execution failure: {e}", exc_info=True)
        # Fail-Safe Degradation response: Return a graceful abstention instead of crashing
        duration = time.time() - start_time
        API_METRICS["total_latency_sec"] += duration
        API_METRICS["abstain_responses"] += 1
        
        return ChatResponse(
            answer="I am sorry, but the retrieval service encountered an operational delay. Please try again shortly.",
            model="system-degraded-fallback",
            cached=False,
            citations=[],
            latency_sec=duration,
            metrics={"confidence_score": 0.0, "error": str(e)}
        )
