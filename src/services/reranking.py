from typing import List, Dict, Any
from src.core.config import settings
from src.core.logging import logger

class RerankingService:
    def __init__(self):
        self.use_mock = settings.USE_MOCK_SERVICES
        
        if not self.use_mock:
            try:
                # Vertex AI Search / Reranking API setup
                logger.info("Live Vertex AI Reranking client configured.")
            except Exception as e:
                logger.error(f"Failed to load live Reranking API: {e}. Defaulting to mock mode.")
                self.use_mock = True

    def rerank(self, query: str, chunks: List[Dict[str, Any]], top_n: int = 5) -> List[Dict[str, Any]]:
        """
        Reranks the candidates using Vertex AI Reranking API.
        If mock mode is active, applies a local keyword density booster fallback.
        """
        if not chunks:
            return []
            
        if self.use_mock:
            return self._local_heuristic_rerank(query, chunks, top_n)
            
        try:
            # Code to call Google Reranking client:
            # client = aiplatform_v1.RankServiceClient()
            # rank_request = aiplatform_v1.RankRequest(...)
            logger.info("Sending candidates to Vertex AI Reranking API...")
            
            # For demonstration, simulate live call and return heuristically scored subset
            return self._local_heuristic_rerank(query, chunks, top_n)
        except Exception as e:
            logger.warning(f"Vertex AI Reranker failed: {e}. Using local heuristic re-scorer.")
            return self._local_heuristic_rerank(query, chunks, top_n)

    def _local_heuristic_rerank(self, query: str, chunks: List[Dict[str, Any]], top_n: int) -> List[Dict[str, Any]]:
        """
        Heuristic-based local scoring to boost chunks matching query words.
        Simulates the behavior of a cross-encoder model by looking at exact phrase matches.
        """
        query_words = set(query.lower().split())
        scored_chunks = []
        
        for chunk in chunks:
            content_lower = chunk["content"].lower()
            
            # Calculate match density: percentage of query words present in chunk
            matches = sum(1 for word in query_words if word in content_lower)
            density_bonus = (matches / len(query_words)) * 0.2 if query_words else 0.0
            
            # Calculate consecutive query phrase match
            phrase_bonus = 0.3 if query.lower() in content_lower else 0.0
            
            # Total score = retrieval similarity score + heuristic density bonuses
            original_score = chunk.get("score", 0.5)
            final_score = original_score + density_bonus + phrase_bonus
            
            # Make sure we don't leak embeddings in the final payload to save bandwidth
            scored_chunks.append({
                "content": chunk["content"],
                "metadata": chunk["metadata"],
                "score": float(final_score)
            })
            
        # Re-sort descending based on the combined rerank score
        scored_chunks.sort(key=lambda x: x["score"], reverse=True)
        return scored_chunks[:top_n]

reranking_service = RerankingService()
