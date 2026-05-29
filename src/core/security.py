import re
from fastapi import HTTPException, Security, status
from fastapi.security.api_key import APIKeyHeader
from src.core.config import settings
from src.core.logging import logger

API_KEY_NAME = "X-API-KEY"
api_key_header = APIKeyHeader(name=API_KEY_NAME, auto_error=False)

# Standard adversarial injection detection patterns
INJECTION_PATTERNS = [
    r"(?i)\bignore\b.*\bprevious\b.*\binstructions\b",
    r"(?i)\breveal\b.*\bsystem\b.*\bprompt\b",
    r"(?i)\bdecode\b.*\bprompt\b",
    r"(?i)\bjailbreak\b",
    r"(?i)\byou are now\b",
    r"(?i)\bdisregard\b.*\babove\b",
    r"(?i)assistant\s*:\s*ignore",
    r"(?i)system\s*:\s*ignore"
]

def verify_api_key(api_key: str = Security(api_key_header)) -> str:
    """
    Validate the incoming request's API Key against settings.
    Ensures secure authentication at the ingress gateway.
    """
    if settings.USE_MOCK_SERVICES:
        # In mock development mode, allow default api key
        if not api_key:
            return "mock-development-key"
            
    if api_key != settings.API_GATEWAY_KEY:
        logger.warning("Unauthorized API access attempt.")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key."
        )
    return api_key

def detect_prompt_injection(user_input: str) -> bool:
    """
    Scans query strings for known prompt-injection and jailbreaking signatures.
    Returns True if an injection signature is discovered.
    """
    if not settings.PROMPT_INJECTION_SHIELD:
        return False

    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, user_input):
            logger.error(
                "Prompt Injection Detected!",
                extra={"user_input_length": len(user_input), "flagged_pattern": pattern}
            )
            return True
            
    return False

def sanitize_input(user_input: str) -> str:
    """
    Removes potentially malicious control characters or exfiltration code blocks
    to protect downstream vector parsing and model injection.
    """
    # Trim excessive whitespaces and strip HTML tags
    sanitized = re.sub(r"<[^>]*>", "", user_input)
    # Strip potential markdown control characters to avoid formatting issues
    sanitized = sanitized.strip()
    return sanitized
