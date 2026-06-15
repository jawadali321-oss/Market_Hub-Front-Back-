try:
    from better_profanity import profanity
    profanity.load_censor_words()
    USE_BETTER = True
except ImportError:
    USE_BETTER = False

BANNED = ['spam','scam','fraud','abuse','cheat','fake','hack','phish','extort']

def is_profane(text):
    if USE_BETTER and profanity.contains_profanity(text):
        return True
    t = text.lower()
    return any(w in t for w in BANNED)
