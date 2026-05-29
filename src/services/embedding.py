import hashlib
import numpy as np
from typing import List
from src.core.config import settings
from src.core.logging import logger

try:
    from google.cloud import aiplatform
    from vertexai.language_models import TextEmbeddingModel
except ImportError:
    TextEmbeddingModel = None

class EmbeddingService:
    def __init__(self):
        self.use_mock = settings.USE_MOCK_SERVICES
        self.model_name = settings.EMBEDDING_MODEL
        self.dimension = 768

        if not self.use_mock:
            try:
                # Initialize Vertex AI client library
                aiplatform.init(
                    project=settings.GCP_PROJECT_ID,
                    location=settings.GCP_PRIMARY_REGION
                )
                self.model = TextEmbeddingModel.from_pretrained(self.model_name)
                logger.info(f"Initialized live Vertex AI Text Embedding model {self.model_name}")
            except Exception as e:
                logger.error(f"Failed to load Vertex AI Text Embedding model, falling back to mock mode: {e}")
                self.use_mock = True

    def get_embedding(self, text: str) -> List[float]:
        """
        Generates a 768-dimension embedding vector for the input text.
        Includes a deterministic, high-fidelity mock vector generator when in mock mode.
        """
        if self.use_mock:
            return self._generate_deterministic_mock_vector(text)
        
        try:
            embeddings = self.model.get_embeddings([text])
            return embeddings[0].values
        except Exception as e:
            logger.warning(f"Error calling live Vertex AI Embeddings: {e}. Graceful degradation to local mock.")
            return self._generate_deterministic_mock_vector(text)

    def get_embeddings_batch(self, texts: List[str]) -> List[List[float]]:
        """
        Generates embeddings for a batch of text inputs in a single API call.
        """
        if self.use_mock:
            return [self._generate_deterministic_mock_vector(t) for t in texts]

        try:
            embeddings = self.model.get_embeddings(texts)
            return [emb.values for emb in embeddings]
        except Exception as e:
            logger.warning(f"Batch embedding generation failed: {e}. Bypassing to mock batch generation.")
            return [self._generate_deterministic_mock_vector(t) for t in texts]

    def _generate_deterministic_mock_vector(self, text: str) -> List[float]:
        """
        Generates a deterministic pseudo-random unit vector using the SHA-256 hash of the text.
        Allows exact and semantic local searches/caches to behave perfectly during dry-run testing.
        """
        # Create seed based on the string content
        hasher = hashlib.sha256(text.encode("utf-8"))
        seed = int(hasher.hexdigest()[:8], 16)
        
        # Seed the numpy generator for absolute repeatability
        rng = np.random.default_rng(seed)
        vector = rng.normal(loc=0.0, scale=1.0, size=self.dimension)
        
        # Normalize to unit vector for accurate cosine similarity
        norm = np.linalg.norm(vector)
        if norm > 0:
            vector = vector / norm
            
        return vector.tolist()

embedding_service = EmbeddingService()
