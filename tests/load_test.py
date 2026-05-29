import asyncio
import time
import numpy as np
import httpx
from typing import List

# Server Details
BASE_URL = "http://localhost:8080"
CHAT_URL = f"{BASE_URL}/chat"
HEADERS = {
    "X-API-KEY": "apac-eval-secure-key-123",
    "Content-Type": "application/json"
}

# Test Configuration
CONCURRENCY_LEVELS = [10, 30, 50]  # Concurrent user waves
REQUESTS_PER_USER = 2

async def send_single_query(client: httpx.AsyncClient, query_idx: int) -> float:
    """Sends a single chat request and returns the round-trip latency in seconds."""
    payload = {
        "query": f"What was the performance and cost metrics for evaluation query index {query_idx}?",
        "session_id": f"load-test-session-{query_idx % 5}",
        "bypass_cache": False
    }
    
    start_time = time.time()
    try:
        response = await client.post(
            CHAT_URL, 
            json=payload, 
            headers=HEADERS,
            timeout=30.0
        )
        latency = time.time() - start_time
        if response.status_code == 200:
            return latency
        else:
            print(f"Request failed with status code: {response.status_code}")
            return -1.0
    except Exception as e:
        print(f"Network error during load test query: {e}")
        return -1.0

async def run_load_wave(concurrency: int) -> List[float]:
    """Spawns a wave of concurrent HTTP requests and gathers execution latencies."""
    print(f"\n--- Spawning Concurrent Wave of {concurrency} users ---")
    
    async with httpx.AsyncClient() as client:
        tasks = []
        for i in range(concurrency * REQUESTS_PER_USER):
            tasks.append(send_single_query(client, i))
            
        latencies = await asyncio.gather(*tasks)
        return [l for l in latencies if l > 0]

def analyze_and_report(latencies: List[float], concurrency: int):
    """Calculates and reports percentile distribution of latencies (p50/p95/p99)."""
    if not latencies:
        print("Error: No successful transactions recorded in this wave.")
        return
        
    latencies_ms = np.array(latencies) * 1000.0
    p50 = np.percentile(latencies_ms, 50)
    p95 = np.percentile(latencies_ms, 95)
    p99 = np.percentile(latencies_ms, 99)
    success_rate = (len(latencies) / (concurrency * REQUESTS_PER_USER)) * 100
    
    print("-" * 50)
    print(f"  PERFORMANCE ANALYSIS - Wave: {concurrency} Users")
    print("-" * 50)
    print(f"  Total Requests Submitted : {concurrency * REQUESTS_PER_USER}")
    print(f"  Transaction Success Rate : {success_rate:.2f}%")
    print(f"  p50 Latency              : {p50:.2f} ms")
    print(f"  p95 Latency (SLO Target) : {p95:.2f} ms")
    print(f"  p99 Latency              : {p99:.2f} ms")
    print("-" * 50)

async def main():
    print("="*60)
    print("          CONCURRENT LOAD PROFILE REPORT          ")
    print("="*60)
    
    # Ingest document first to ensure the retrieval cache/vectors have elements
    async with httpx.AsyncClient() as client:
        try:
            ingest_payload = {
                "text": "Antigravity AI is a leading provider of high-throughput vector systems. Price is $0.001.",
                "document_name": "performance_doc.txt"
            }
            await client.post(f"{BASE_URL}/ingest", json=ingest_payload, headers=HEADERS)
            print("Successfully pre-seeded documents for load test indexing.")
        except Exception as e:
            print(f"Pre-seeding failed: {e}. Running load tests directly.")

    for wave in CONCURRENCY_LEVELS:
        latencies = await run_load_wave(wave)
        analyze_and_report(latencies, wave)
        # Bounded sleep between waves to allow server connection cooling
        await asyncio.sleep(2)
        
    print("\nLoad testing completed.")

if __name__ == "__main__":
    asyncio.run(main())
