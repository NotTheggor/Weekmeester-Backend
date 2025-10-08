import re

COMMON_CLEAN_TOKENS = [
    'gesneden', 'fijngehakt', 'in blokjes', 'in stukjes', 'geschild', 'geraspt', 'geroosterd',
    'gekookt', 'gebakken', 'vers', 'gesmolten', 'ontpit', 'zonder pit', 'zonder schil'
]


def canonicalize_ingredient(text: str) -> str:
    """Return a cleaned, canonical ingredient name for counting.

    Rules (heuristic):
    - lowercase, strip parenthesis
    - split on commas / dashes and take main part
    - drop leading quantities and measurement units
    - remove common cooking adjectives
    - trim and return
    """
    if not text:
        return ""
    s = text.lower()
    # remove parenthetical notes
    s = re.sub(r"\(.*?\)", "", s)
    # normalize dashes
    s = s.replace('–', '-').replace('—', '-')
    # take first part before comma, semicolon or dash
    s = re.split(r'[;,\-–]| - ', s)[0].strip()
    # remove fractions like 1/2, ranges like 200-250
    s = re.sub(r"\b\d+\s*/\s*\d+\b", "", s)
    s = re.sub(r"\b\d+[\-–]\d+\b", "", s)
    # remove leading numeric quantities and units
    s = re.sub(r"^\s*[0-9]+(\.[0-9]+)?\s*(g|gram|kg|ml|l|st|stuk|stuks|els|el|tl|theelepel|eetlepel|kopje|cup|gramm?)\b", "", s)
    s = re.sub(r"^\s*[0-9]+\s*%", "", s)
    # remove common tokens
    for tok in COMMON_CLEAN_TOKENS:
        s = s.replace(tok, "")
    # collapse whitespace
    s = re.sub(r"\s+", " ", s).strip()
    # remove leading articles
    s = re.sub(r"^(de|het|een)\s+", "", s)
    return s


def tokenize_text(s: str):
    if not s:
        return []
    s = s.lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return [t for t in s.split() if t]


def fuzzy_match(a: str, b: str, threshold: float = 0.75) -> bool:
    """Return True if strings a and b are fuzzy-similar. Uses simple token overlap and difflib fallback."""
    import difflib
    ta = set(tokenize_text(a))
    tb = set(tokenize_text(b))
    if not ta or not tb:
        return False
    # token overlap
    overlap = len(ta & tb) / max(len(ta), len(tb))
    if overlap >= threshold:
        return True
    # fallback to sequence matcher on full string
    ratio = difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio()
    return ratio >= threshold
