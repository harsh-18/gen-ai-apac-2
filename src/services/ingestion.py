import re
from typing import List, Dict, Any
from src.core.config import settings
from src.core.logging import logger

class IngestionService:
    def chunk_document(self, text: str, document_name: str) -> List[Dict[str, Any]]:
        """
        Processes a raw document string, parses it into logical paragraphs,
        and aggregates them into semantic overlapping chunks with complete metadata tags.
        """
        logger.info(f"Chunking document: {document_name}, text size: {len(text)} chars")
        
        # Strip consecutive whitespaces and clean layout lines
        cleaned_text = re.sub(r"\n{3,}", "\n\n", text).strip()
        
        # Split on paragraph boundaries to preserve context structure
        paragraphs = cleaned_text.split("\n\n")
        
        chunks = []
        current_chunk = []
        current_length = 0
        page_number = 1  # Track approximate page numbers (e.g., 2000 chars per page)

        for paragraph in paragraphs:
            para_len = len(paragraph)
            if not paragraph.strip():
                continue
                
            # If paragraph is unusually large, split it by sentences
            if para_len > settings.CHUNK_SIZE:
                sub_sentences = re.split(r"(?<=[.!?])\s+", paragraph)
                for sentence in sub_sentences:
                    if current_length + len(sentence) > settings.CHUNK_SIZE and current_chunk:
                        chunk_text = " ".join(current_chunk)
                        chunks.append({
                            "content": chunk_text,
                            "metadata": {
                                "source": document_name,
                                "page": page_number,
                                "char_count": len(chunk_text)
                            }
                        })
                        # Apply overlap by keeping tail elements
                        overlap_target = []
                        overlap_len = 0
                        for prev_item in reversed(current_chunk):
                            if overlap_len + len(prev_item) < settings.CHUNK_OVERLAP:
                                overlap_target.insert(0, prev_item)
                                overlap_len += len(prev_item)
                            else:
                                break
                        current_chunk = overlap_target
                        current_length = overlap_len
                        
                    current_chunk.append(sentence)
                    current_length += len(sentence)
            else:
                if current_length + para_len > settings.CHUNK_SIZE and current_chunk:
                    chunk_text = "\n\n".join(current_chunk)
                    chunks.append({
                        "content": chunk_text,
                        "metadata": {
                            "source": document_name,
                            "page": page_number,
                            "char_count": len(chunk_text)
                        }
                    })
                    
                    # Update approximate page count
                    page_number = int(sum(len(c) for c in chunks) / 2000) + 1
                    
                    # Carry forward overlapping paragraphs
                    overlap_target = []
                    overlap_len = 0
                    for prev_item in reversed(current_chunk):
                        if overlap_len + len(prev_item) < settings.CHUNK_OVERLAP:
                            overlap_target.insert(0, prev_item)
                            overlap_len += len(prev_item)
                        else:
                            break
                    current_chunk = overlap_target
                    current_length = overlap_len
                    
                current_chunk.append(paragraph)
                current_length += para_len

        # Append last remaining chunk
        if current_chunk:
            chunk_text = "\n\n".join(current_chunk)
            chunks.append({
                "content": chunk_text,
                "metadata": {
                    "source": document_name,
                    "page": page_number,
                    "char_count": len(chunk_text)
                }
            })

        logger.info(f"Generated {len(chunks)} semantic chunks for {document_name}")
        return chunks

ingestion_service = IngestionService()
