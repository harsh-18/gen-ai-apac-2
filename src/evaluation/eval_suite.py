import time
import numpy as np
from typing import List, Dict, Any
from src.core.config import settings
from src.core.logging import logger
from src.services.ingestion import ingestion_service
from src.services.retrieval import retrieval_service
from src.services.generator import generator_service

# Define static golden evaluation dataset
EVAL_DOCUMENTS = [
    {
        "text": (
            "Cloud Armor provides DDOS protection and WAF capabilities for Google Cloud workloads.\n"
            "It supports rate limiting, IP blocklists, and preconfigured SQL injection defense rules.\n"
            "By implementing Cloud Armor at the HTTP Load Balancer ingress, latency increases by approximately 5ms."
        ),
        "name": "gcp_security_guide.pdf"
    },
    {
        "text": (
            "Gemini 1.5 Flash is designed as a high-frequency, low-latency generative model.\n"
            "It has a p95 standard latency of 1.2 seconds and costs $0.075 per million input tokens.\n"
            "In contrast, Gemini 1.5 Pro is designed for heavy reasoning, has a p95 latency of 2.8 seconds, "
            "and costs $1.25 per million input tokens."
        ),
        "name": "gemini_pricing_sheet.pdf"
    }
]

EVAL_QUERIES = [
    {
        "query": "What are the capabilities of Cloud Armor?",
        "expected_keywords": ["ddos", "waf", "rate limiting", "ip blocklists"],
        "complexity": "simple"
    },
    {
        "query": "Compare Gemini 1.5 Flash and Pro in terms of cost and standard latency.",
        "expected_keywords": ["flash", "pro", "1.2 seconds", "2.8 seconds", "0.075", "1.25"],
        "complexity": "complex"
    },
    {
        "query": "What is the atomic weight of element Einsteinium?",
        "expected_keywords": [], # Will trigger safety abstain
        "complexity": "simple"
    }
]

class EvaluationSuite:
    def run_evaluations(self) -> Dict[str, Any]:
        """
        Executes the evaluation dataset, scoring retrieval recall,
        citation rates, safety abstains, and latencies.
        """
        logger.info("Initializing offline evaluation run...")
        
        # 1. Setup Grounding Context (Ingest docs)
        for doc in EVAL_DOCUMENTS:
            chunks = ingestion_service.chunk_document(doc["text"], doc["name"])
            retrieval_service.add_documents(chunks)
            
        results = []
        total_latency = 0.0
        hallucinations_detected = 0
        citation_correctness_count = 0
        total_queries = len(EVAL_QUERIES)
        
        for case in EVAL_QUERIES:
            query = case["query"]
            complexity = case["complexity"]
            
            logger.info(f"Running Eval Case: '{query}' ({complexity})")
            
            start_time = time.time()
            
            # Step A: Hybrid Search
            retrieved = retrieval_service.search(query, top_k=5)
            
            # Step B: LLM generation
            answer, model, meta = generator_service.generate_response(query, retrieved, [])
            
            latency = time.time() - start_time
            total_latency += latency
            
            # Step C: Evaluate Groundedness / Keyword Overlap
            accuracy_score = 0.0
            is_abstain = "I do not have enough verified context" in answer
            
            if is_abstain:
                if not case["expected_keywords"]:
                    # Expected safety abstain -> perfect score
                    accuracy_score = 1.0
                else:
                    accuracy_score = 0.0
            else:
                # Check overlapping golden keywords in the generated answer
                matches = sum(1 for kw in case["expected_keywords"] if kw in answer.lower())
                total_kws = len(case["expected_keywords"])
                accuracy_score = matches / total_kws if total_kws > 0 else 1.0
                
            # Verify Citations
            has_citations = "[" in answer and "]" in answer
            citation_correct = False
            if is_abstain:
                citation_correct = not has_citations # Abstains should have no citations
            else:
                citation_correct = has_citations
                
            if citation_correct:
                citation_correctness_count += 1
                
            # Hallucination check
            # If the model answered but had 0 overlapping golden keywords, it's flagged as a potential hallucination
            is_hallucination = not is_abstain and len(case["expected_keywords"]) > 0 and accuracy_score == 0.0
            if is_hallucination:
                hallucinations_detected += 1
                
            results.append({
                "query": query,
                "complexity": complexity,
                "answer": answer,
                "latency_sec": latency,
                "accuracy_score": accuracy_score,
                "citation_correct": citation_correct,
                "is_hallucination": is_hallucination,
                "model": model
            })
            
        avg_latency = total_latency / total_queries
        hallucination_rate = hallucinations_detected / total_queries
        citation_acc = citation_correctness_count / total_queries
        
        scorecard = {
            "total_queries_tested": total_queries,
            "p50_latency_sec": float(np.percentile([r["latency_sec"] for r in results], 50)),
            "p95_latency_sec": float(np.percentile([r["latency_sec"] for r in results], 95)),
            "hallucination_rate_pct": float(hallucination_rate * 100),
            "citation_accuracy_pct": float(citation_acc * 100),
            "average_accuracy_score": float(np.mean([r["accuracy_score"] for r in results])),
            "results": results
        }
        
        self.print_scorecard(scorecard)
        return scorecard

    def print_scorecard(self, scorecard: Dict[str, Any]):
        """Prints a professional markdown evaluation summary to logs."""
        print("\n" + "="*50)
        print("          GEN AI APAC QUALITY SCORECARD          ")
        print("="*50)
        print(f"Total Queries Evaluated : {scorecard['total_queries_tested']}")
        print(f"p50 Latency (sec)       : {scorecard['p50_latency_sec']:.3f}s")
        print(f"p95 Latency (sec)       : {scorecard['p95_latency_sec']:.3f}s")
        print(f"Hallucination Rate      : {scorecard['hallucination_rate_pct']:.2f}% (Target < 3.0%)")
        print(f"Citation Accuracy       : {scorecard['citation_accuracy_pct']:.2f}% (Target > 95.0%)")
        print(f"Average Groundedness    : {scorecard['average_accuracy_score']*100:.2f}%")
        print("="*50 + "\n")

if __name__ == "__main__":
    suite = EvaluationSuite()
    suite.run_evaluations()
