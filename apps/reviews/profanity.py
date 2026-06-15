"""
Profanity filter wrapper using better-profanity.
Returns True if text contains profanity.
"""
try:
    from better_profanity import profanity
    profanity.load_censor_words()
    _AVAILABLE = True
except ImportError:
    _AVAILABLE = False


def contains_profanity(text: str) -> bool:
    """Returns True if the text contains profanity."""
    if not _AVAILABLE or not text:
        return False
    return profanity.contains_profanity(text)
