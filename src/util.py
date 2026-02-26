from datetime import datetime, timezone
from difflib import SequenceMatcher
import uuid6
import re


# The Sacred Lexicon: Names forbidden to mortals
RESTRICTED_COSMIC_NAMES = {
    "zenith", 
    "admin", 
    "apeiron", 
    "moderator", 
    "moderador", 
    "system", 
    "suporte",
    "support"
}


def generate_cosmic_id() -> str:
    """
    Forges a universally unique identifier (UUID v7).
    The first 48 bits represent the Unix timestamp in milliseconds.
    The remaining 74 bits are cryptographically strong randomness.
    
    Returns:
        str: A time-ordered UUID string (e.g., '018e65c9-3a5c-7b44-8c20-3e28f3209867')
    """
    return str(uuid6.uuid7())


def seconds_until(target: datetime) -> int:
    if target.tzinfo is None:
        target = target.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    diff = (target - now).total_seconds()
    return int(diff) if diff > 0 else 0


def is_impostor_name(username: str) -> bool:
    """
    Detects if a user is trying to impersonate a celestial entity.
    Returns True if the name is forbidden, False if it is safe.
    """
    # 1. Lowercase and remove all non-alphanumeric characters (including spaces, _, -)
    clean_name = re.sub(r'[^a-z0-9]', '', username.lower())
    
    # 2. Translate 'Leetspeak' (Hacker slang) back to standard characters
    leetspeak_map = {
        '0': 'o',
        '1': 'i',
        '3': 'e',
        '4': 'a',
        '5': 's',
        '7': 't',
        '8': 'b',
        '@': 'a',
        '!': 'i'
    }
    
    translated_name = "".join(leetspeak_map.get(char, char) for char in clean_name)
    
    # 3. Direct Substring Check
    # Catches things like "thezenith", "realadmin", "zenithoficial"
    for restricted in RESTRICTED_COSMIC_NAMES:
        if restricted in translated_name:
            return True
            
    # 4. Fuzzy Matching (Similarity Check)
    # Catches typos and slight variations like "zennith", "zenitth", "zenite"
    for restricted in RESTRICTED_COSMIC_NAMES:
        similarity = SequenceMatcher(None, translated_name, restricted).ratio()            
        if similarity > 0.75:
            return True
            
    return False