from typing import List, Dict, Any
from src.core.config import settings
from src.core.logging import logger

# Global dictionary to act as Firestore session memory fallback during mock evaluation
MOCK_FIRESTORE_STORE: Dict[str, List[Dict[str, str]]] = {}

class MemoryService:
    def __init__(self):
        self.use_mock = settings.USE_MOCK_SERVICES
        self.collection_name = settings.FIRESTORE_COLLECTION_SESSION
        self.db = None
        
        if not self.use_mock:
            try:
                from google.cloud import firestore
                self.db = firestore.Client(
                    project=settings.GCP_PROJECT_ID
                )
                logger.info(f"Initialized Firestore Client targeting project {settings.GCP_PROJECT_ID}")
            except Exception as e:
                logger.error(f"Firestore Client failed: {e}. Defaulting to mock in-memory store.")
                self.use_mock = True

    def get_session_history(self, session_id: str) -> List[Dict[str, str]]:
        """
        Retrieves the conversation history for a given session ID.
        Ensures a maximum memory bounded depth of 10 conversation turns.
        """
        if self.use_mock or not self.db:
            return MOCK_FIRESTORE_STORE.get(session_id, [])
            
        try:
            doc_ref = self.db.collection(self.collection_name).document(session_id)
            doc = doc_ref.get()
            if doc.exists:
                history = doc.to_dict().get("history", [])
                logger.info(f"Firestore Memory HIT! Retrieved {len(history)} messages.")
                # Keep sliding window of last 10 messages (5 turns)
                return history[-10:]
            return []
        except Exception as e:
            logger.warning(f"Firestore session read failed: {e}. Falling back to local mock memory.")
            return MOCK_FIRESTORE_STORE.get(session_id, [])

    def add_message(self, session_id: str, role: str, content: str) -> bool:
        """
        Appends a message (role: 'user' or 'assistant') to the session's history.
        Caps historical size to prevent context bloat.
        """
        global MOCK_FIRESTORE_STORE
        if session_id not in MOCK_FIRESTORE_STORE:
            MOCK_FIRESTORE_STORE[session_id] = []
            
        MOCK_FIRESTORE_STORE[session_id].append({"role": role, "content": content})
        # Slide memory locally to 10 messages
        MOCK_FIRESTORE_STORE[session_id] = MOCK_FIRESTORE_STORE[session_id][-10:]
        
        if self.use_mock or not self.db:
            return True
            
        try:
            doc_ref = self.db.collection(self.collection_name).document(session_id)
            doc = doc_ref.get()
            
            history = []
            if doc.exists:
                history = doc.to_dict().get("history", [])
                
            history.append({"role": role, "content": content})
            # Bound sliding window limit to 10 entries (5 turns)
            bounded_history = history[-10:]
            
            doc_ref.set({
                "history": bounded_history,
                "updated_at": firestore.SERVER_TIMESTAMP
            }, merge=True)
            return True
        except Exception as e:
            logger.warning(f"Firestore session write failed: {e}")
            return False

    def clear_session(self, session_id: str) -> bool:
        """Clears all conversation records for the session ID."""
        global MOCK_FIRESTORE_STORE
        if session_id in MOCK_FIRESTORE_STORE:
            del MOCK_FIRESTORE_STORE[session_id]
            
        if self.use_mock or not self.db:
            return True
            
        try:
            self.db.collection(self.collection_name).document(session_id).delete()
            return True
        except Exception as e:
            logger.warning(f"Firestore session deletion failed: {e}")
            return False

memory_service = MemoryService()
