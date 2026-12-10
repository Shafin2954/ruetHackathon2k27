"""Include-current wording, shared by the fallback parser and the compile guard so the two layers can never disagree.

Six keywords count the current event (RL §2 "inc"); the desk says so with "counting this payment", "this one included",
"as well as this one", ... and says the opposite with "not counting this one", "without this payment", "except this one".
"""
import re

# "this one", "this payment", "the current transfer", ...
EVT = (r"(?:this|the current) (?:one|transfer|payment|event|card payment|bill payment|(?:mfs )?cash-?out|login|log-?in|"
       r"purchase|withdrawal)")

INC_RE = re.compile(
    r"\b(?:count(?:ing|ed|s)?|includ(?:ing|ed|es|e)?|together with|as well as|plus|along with) (?:this|the current)\b"
    r"|\b" + EVT + r"(?: is| also)? (?:included|counted|counts|counting|too|as well|also counts|counting too|counted too|"
    r"included too|as well)\b"
    r"|\balso counts\b")

NEG_RE = re.compile(
    r"\b(?:not|without|never)\s+(?:\w+\s+)?(?:count\w*|includ\w*)|n't (?:count|includ)\w*|\bexclud\w*|\bexcept\b"
    r"|\b(?:other than|apart from|leaving out|leaving aside|but not|without|minus) (?:this|the current)\b")

# a whole phrase, for the parser to glue it into its clause (its commas and a leading "and" are not connectors)
PHRASE_RE = re.compile(
    r",?\s*\b(?:and |with )?("
    r"(?:(?:not|without|never) )?(?:including|counting|also counting|together with|as well as|plus|along with) " + EVT +
    r"|(?:excluding|leaving out|leaving aside|apart from|other than|but not|without|except(?: for)?|minus) " + EVT +
    r"|" + EVT + r"(?: is| also)? (?:included|counted|counts|counting|too|as well|also counts|counting too|counted too|"
    r"included too|not counted|not included|excluded)"
    r")\b,?")


def said(text):
    """True if the text says the current event counts, False if it says it does not, None if it says nothing."""
    neg = [m.span() for m in NEG_RE.finditer(text)]
    inc = [m for m in INC_RE.finditer(text) if not any(a <= m.start() < b + 2 for a, b in neg)]
    if neg and not inc:
        return False
    if inc and not neg:
        return True
    return None
