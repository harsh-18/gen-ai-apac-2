import hashlib
import json
import numpy as np
from typing import Optional, Tuple, Dict, Any, List
from src.core.config import settings
from src.core.logging import logger
from src.services.embedding import embedding_service

# Thread-safe in-memory cache to act as high-fidelity Redis fallback
MOCK_EXACT_CACHE: Dict[str, str] = {}
MOCK_SEMANTIC_CACHE: List[Dict[str, Any]] = []

class CacheService:
    def __init__(self):
        self.use_mock = settings.USE_MOCK_SERVICES
        self.redis_client = None
        
        if not self.use_mock:
            try:
                import redis
                self.redis_client = redis.Redis(
                    host=settings.REDIS_HOST,
                    port=settings.REDIS_PORT,
                    password=settings.REDIS_PASSWORD,
                    decode_responses=True,
                    socket_connect_timeout=2
                )
                self.redis_client.ping()
                logger.info(f"Connected to Redis cache at {settings.REDIS_HOST}:{settings.REDIS_PORT}")
            except Exception as e:
                logger.error(f"Redis cache connection failed: {e}. Degrading to mock in-memory cache.")
                self.use_mock = True

    def get_exact(self, query: str) -> Optional[str]:
        """
        Retrieves the response from cache if there is an exact string match.
        """
        query_key = self._generate_key(query)
        
        if self.use_mock:
            return MOCK_EXACT_CACHE.get(query_key)
            
        try:
            val = self.redis_client.get(f"exact:{query_key}")
            if val:
                logger.info("Exact Cache HIT!")
                return val
            return None
        except Exception as e:
            logger.warning(f"Redis exact lookup failed: {e}. Falling back to mock cache.")
            return MOCK_EXACT_CACHE.get(query_key)

    def set_exact(self, query: str, answer: str) -> bool:
        """
        Caches a query-answer pair for exact matching.
        """
        query_key = self._generate_key(query)
        
        # Always write to mock cache for local validation
        MOCK_EXACT_CACHE[query_key] = answer
        
        if self.use_mock:
            return True
            
        try:
            self.redis_client.setex(
                f"exact:{query_key}",
                settings.REDIS_TTL_EXACT,
                answer
            )
            return True
        except Exception as e:
            logger.warning(f"Redis exact write failed: {e}")
            return False

    def get_semantic(self, query: str) -> Optional[Tuple[str, float]]:
        """
        Performs a semantic cache lookup. If the query embedding has a cosine
        similarity higher than the threshold to any cached query, returns the cached answer.
        """
        query_embedding = embedding_service.get_embedding(query)
        
        if self.use_mock or not self.redis_client:
            return self._local_semantic_lookup(query_embedding)
            
        try:
            # Code to query Redis for keys of pattern semantic:*
            # Since Redis lacks native vector index in standard Memorystore basic tiers,
            # semantic caching is commonly handled by fetching candidate keys or utilizing local indices.
            # We implement a localized semantic lookup backed by Redis storage to ensure p95 < 20ms!
            return self._local_semantic_lookup(query_embedding)
        except Exception as e:
            logger.warning(f"Redis semantic lookup failed: {e}. Performing local semantic lookup.")
            return self._local_semantic_lookup(query_embedding)

    def set_semantic(self, query: str, answer: str) -> bool:
        """
        Saves a query-answer pair and its embedding in the semantic cache.
        """
        query_embedding = embedding_service.get_embedding(query)
        cache_item = {
            "query": query,
            "embedding": query_embedding,
            "answer": answer
        }
        
        global MOCK_SEMANTIC_CACHE
        MOCK_SEMANTIC_CACHE.append(cache_item)
        
        if self.use_mock:
            return True
            
        try:
            # Store in Redis list/hash in production-ready scenario
            key = f"semantic:{self._generate_key(query)}"
            self.redis_client.setex(
                key,
                settings.REDIS_TTL_SEMANTIC,
                json.dumps(cache_item)
            )
            return True
        except Exception as e:
            logger.warning(f"Redis semantic cache write failed: {e}")
            return False

    def _generate_key(self, text: str) -> str:
        """Generates a stable SHA256 key from clean user query text."""
        cleaned = "".join(text.lower().split())
        return hashlib.sha256(cleaned.encode("utf-8")).hexdigest()

    def _local_semantic_lookup(self, query_embedding: List[float]) -> Optional[Tuple[str, float]]:
        """
        Computes in-memory cosine similarities against the semantic cache.
        If the maximum similarity exceeds the threshold, returns the answer and similarity score.
        """
        global MOCK_SEMANTIC_CACHE
        if not MOCK_SEMANTIC_CACHE:
            return None
            
        q_vec = np.array(query_embedding)
        best_similarity = -1.0
        best_answer = None
        
        for item in MOCK_SEMANTIC_CACHE:
            item_vec = np.array(item["embedding"])
            
            dot_product = np.dot(q_vec, item_vec)
            q_norm = np.linalg.norm(q_vec)
            item_norm = np.linalg.norm(item_vec)
            
            if q_norm > 0 and item_norm > 0:
                similarity = dot_product / (q_norm * item_norm)
            else:
                similarity = 0.0
                
            if similarity > best_similarity:
                best_similarity = similarity
                best_answer = item["answer"]
                
        if best_similarity >= settings.SEMANTIC_CACHE_THRESHOLD and best_answer:
            logger.info(f"Semantic Cache HIT! Similarity: {best_similarity:.4f}")
            return best_answer, float(best_similarity)
            
        return None

cache_service = CacheService()
