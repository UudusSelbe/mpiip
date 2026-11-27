"""Name normalisation and Mongolian Cyrillic <-> Latin transliteration used for entity resolution and search."""
import re
import unicodedata

# MNS 5217:2012 style transliteration (simplified, deterministic)
CYR2LAT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "ye", "ё": "yo", "ж": "j", "з": "z", "и": "i",
    "й": "i", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "ө": "u", "п": "p", "р": "r", "с": "s",
    "т": "t", "у": "u", "ү": "u", "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "",
    "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}

LEGAL_FORMS = [
    "хязгаарлагдмал хариуцлагатай компани", "хувьцаат компани", "төрийн өмчит үйлдвэрийн газар",
    "орон нутгийн өмчит үйлдвэрийн газар", "ххк", "хк", "төүг", "онөүг", "төхк", "тббх", "тбб", "нүтбб", "гүтбб",
    "ххн", "хоршоо", "llc", "ltd", "co", "inc", "jsc", "group", "групп",
]
_LF = re.compile(r"(?<![\w])(" + "|".join(re.escape(x) for x in sorted(LEGAL_FORMS, key=len, reverse=True)) + r")(?![\w])")


def translit(s: str) -> str:
    if not s:
        return ""
    return "".join(CYR2LAT.get(ch, ch) for ch in s.lower())


def norm_name(s) -> str:
    """Lower-case, strip quotes / punctuation / legal-form tokens, collapse spaces. Latin output so that
    Cyrillic and Latin spellings of the same name compare equal."""
    if not isinstance(s, str):
        return ""
    s = unicodedata.normalize("NFKC", s).lower()
    s = re.sub(r"[\"'«»“”„`´]", " ", s)
    s = _LF.sub(" ", s)
    s = re.sub(r"[^\w\s]", " ", s)
    s = translit(s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def norm_address(s) -> str:
    if not isinstance(s, str):
        return ""
    s = unicodedata.normalize("NFKC", s).lower()
    s = re.sub(r"[^\w\s,]", " ", s)
    parts = [p.strip() for p in s.split(",")]
    parts = [p for p in parts if p and p not in {"0", "00", "01", "1", "-"}]
    return ", ".join(re.sub(r"\s+", " ", p) for p in parts)


def address_is_specific(norm: str) -> bool:
    """An address only counts as evidence when it goes below bag/khoroo level (building, door, apartment)."""
    if not norm:
        return False
    parts = norm.split(", ")
    if len(parts) < 4:
        return False
    tail = " ".join(parts[3:])
    return bool(re.search(r"\d", tail)) or "тоот" in tail or "байр" in tail


def trigram_sim(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    ga = {a[i:i + 3] for i in range(max(1, len(a) - 2))}
    gb = {b[i:i + 3] for i in range(max(1, len(b) - 2))}
    return len(ga & gb) / len(ga | gb)
