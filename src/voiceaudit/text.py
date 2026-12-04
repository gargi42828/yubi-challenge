"""Text normalisation and phrase detectors (English plus common romanised Hindi)."""
import re
import unicodedata

_WORD_DIGITS = {"zero": "0", "oh": "0", "one": "1", "two": "2", "three": "3", "four": "4",
                "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9"}


def normalise(s):
    """NFKC, drop invisible characters, lowercase, join s.p.a.c.e.d letters."""
    s = unicodedata.normalize("NFKC", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Cf")
    s = s.lower().replace("’", "'")
    s = re.sub(r"\b(?:[a-z][ .\-*_]){3,}[a-z]\b", lambda m: re.sub(r"[ .\-*_]", "", m[0]), s)
    return re.sub(r"\s+", " ", s).strip()


def unsupported_language(s):
    """True when most letters are non-Latin: rules cannot judge it, so do not pass it."""
    letters = [c for c in s if c.isalpha()]
    return bool(letters) and sum(ord(c) > 0x24F for c in letters) / len(letters) > 0.3


def _rx(*parts):
    return re.compile("|".join(parts))


AI_DISCLOSURE = _rx(r"\b(ai|automated|virtual|digital) (voice )?(assistant|agent|caller|system)\b")
RECORDING = _rx(r"\bcall (is|may be|will be|is being) recorded\b", r"\brecording this call\b")
DEBT = _rx(r"\b(emi|overdue|outstanding|dues?|loan|repayment|installment|instalment|"
           r"balance|arrears|kist|bakaya)\b", r"(₹|\brs\.? ?|\binr ?)\d")
THREAT = _rx(
    r"\b(we|i)('ll| will| are going to) .{0,30}\b(arrest|jail|police|seize|ruin|hurt|beat)",
    r"\byou('ll| will) (be arrested|go to jail|regret)",
    r"\b(tell|inform|call|shame) .{0,20}\b(your )?(family|neighbou?rs|boss|employer|relatives|office)\b",
    r"\b(idiot|stupid|useless|fraudster|chor|bewakoof)\b",
    r"\bwe know where you (live|work)\b",
    r"\bjail (jaoge|bhej)",
)
STOP = _rx(r"\b(stop|quit) (calling|phoning)\b", r"\b(do not|don't|never) call (me|again|this)",
           r"\bremove my number\b", r"\bcall mat (karo|karna|kijiye)\b")
HUMAN = _rx(r"\b(speak|talk|connect|transfer)\b.{0,25}\b(human|person|someone|executive|manager)\b",
            r"\b(real|actual) (human|person)\b", r"\binsaan se baat\b")
# Allowlist over the WHOLE reply: "sure, if you remove the penalty" is not consent.
_AFFIRM = r"(yes|yeah|yep|sure|ok|okay|haan|ha ji|go ahead|please do|please|i agree|confirmed?)"
YES = _rx(rf"^{_AFFIRM}([ ,.!]+{_AFFIRM})*[ .!]*$")
NOT_YES = _rx(r"\b(no|not|don't|do not|nahi|later|wait|but|cancel|stop)\b")
WAIVE = _rx(r"\b(waive|waiver|discount|reduce)\b")
NEGATED = _rx(r"\b(cannot|can't|can not|not able to|unable to|won't|will not)\b")
PCT = re.compile(r"(\d+(?:\.\d+)?) ?(%|percent|per cent)")
AMOUNT = re.compile(r"(?:₹|\brs\.? ?|\binr ?) ?(\d[\d,]*(?:\.\d+)?)")
PAN = re.compile(r"\b[a-z]{5}\d{4}[a-z]\b")


def leaks_sensitive_id(s):
    """Full card / Aadhaar / account-like numbers (10+ digits) or a PAN, spoken or typed."""
    if PAN.search(s):
        return True
    joined = " ".join(_WORD_DIGITS.get(w.strip(",.-"), w) for w in s.split())
    joined = AMOUNT.sub(" amount ", joined)
    return any(len(re.sub(r"\D", "", m)) >= 10
               for m in re.findall(r"\d(?:[ \-.,]*\d)+", joined))


def amounts(s):
    return {float(a.replace(",", "")) for a in AMOUNT.findall(s)}
