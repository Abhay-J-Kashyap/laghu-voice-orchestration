"""Guardrails on what the agent says (design doc: Dialog layer, guardrails).

`check_answer` judges a reply the LLM wrote (only off-script questions get one). It fails, and the fixed
fallback line is said instead, when the reply:
- states a number that isn't in the call's facts (amounts, rate, instalment, tenure from the backend's
  answer or the caller's own slots). "एक" alone is allowed: it is also the article "a";
- promises something (गारंटी, पक्का, वादा...);
- has English letters (Laghu drops them), starts with नमस्ते, or speaks in the feminine first person;
- is empty. More than two sentences are cut to two;
- says a booking, payment or registration is done ("बुक हो गई है") before a tool that commits has gone through.

`check_answer` runs on every sentence the LLM writes, before Laghu says it. `check_spoken` is the last check
on everything the agent says, LLM or not: no passcode, no नमस्ते, no English letters, no false claim that
something was booked. A failure there is a bug in a spec or the engine; the evaluation counts it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .hindi import digits_words, norm, number_values
from .spec import FEMININE_RE, LATIN_RE

PROMISES = [norm(w) for w in ["गारंटी", "पक्का", "वादा", "निश्चित रूप से", "ज़रूर मिलेगा", "जरूर मिलेगा",
                              "मंज़ूर हो जाएगा", "अप्रूव हो जाएगा", "सौ प्रतिशत"]]
ALWAYS_ALLOWED = {1.0}
DIGIT_RE = re.compile(r"[0-9\u0966-\u096F₹$%]")
SENTENCE_RE = re.compile(r"[^।?!.]+[।?!.]?")


@dataclass
class GuardResult:
    ok: bool
    text: str
    reasons: list[str] = field(default_factory=list)


def check_answer(text: str, allowed_numbers: set[float], committed: bool | None = None) -> GuardResult:
    """`committed`: False while no tool that commits has gone through (a sentence claiming it did then fails),
    True after one has, None for a spec with no such tool (not checked)."""
    t = " ".join((text or "").split())
    sentences = [s.strip() for s in SENTENCE_RE.findall(t) if s.strip()]
    t = " ".join(sentences[:2])
    reasons = []
    if not t:
        reasons.append("empty")
    if LATIN_RE.search(t):
        reasons.append("english_letters")
    if DIGIT_RE.search(t):
        reasons.append("digits")             # "₹१,५००": numbers must be words, in any script
    if norm(t).startswith(norm("नमस्ते")) or norm("नमस्ते") in norm(t):
        reasons.append("namaste")
    if FEMININE_RE.search(t):
        reasons.append("feminine")
    n = norm(t)
    for p in PROMISES:
        if p in n:
            reasons.append(f"promise:{p}")
    if committed is False:
        claim = claims_done(t)
        if claim:
            reasons.append(f"claims_done:{claim}")
    allowed = {round(float(v), 2) for v in allowed_numbers} | ALWAYS_ALLOWED
    for v in sorted(number_values(t)):
        if round(v, 2) not in allowed:
            reasons.append(f"number:{v:g}")
    return GuardResult(not reasons, t, reasons)


# ------------------------------------------------------------------ claims that something was done
# "आपकी अपॉइंटमेंट बुक हो गई है", "सत्र बुक किया गया है", "बुकिंग सफल रही": a commitment stated as done. Said
# before a tool that commits has gone through, it is a false claim: the read-backs of two MBA runs (2026-11-22b,
# 2026-11-23) said "बुक किया गया है" before the booking. Checked per clause; a clause that is a question (it starts
# with क्या) or negates the verb ("बुक नहीं हुई") claims nothing.
_CLAIM_NOUNS = tuple(norm(w) for w in [
    "बुक", "बुकिंग", "अपॉइंटमेंट", "अपॉइन्टमेंट", "अपाइंटमेंट", "कन्फ़र्म", "कंफ़र्म", "कन्फर्मेशन", "पक्की", "पक्का",
    "पुष्टि", "रजिस्टर", "रजिस्ट्रेशन", "पंजीकरण", "पंजीकृत", "नामांकन", "भुगतान", "पेमेंट", "सबमिट", "शेड्यूल",
    "आरक्षित", "रिज़र्व", "एडमिशन", "ऑर्डर", "मेंबरशिप", "सदस्यता", "आवेदन", "अनुरोध", "स्लॉट", "तय", "निर्धारित"])
# verb forms that state a finished act; each is a run of words
_CLAIM_VERBS = [tuple(norm(v).split()) for v in [
    "हो गई", "हो गयी", "हो गया", "हो गए", "हो गये", "हो चुकी", "हो चुका", "हो चुके",
    "कर दी", "कर दिया", "कर दिए", "कर दिये", "कर ली", "कर लिया", "कर लिए", "कर लिये",
    "किया गया", "की गई", "की गयी", "किए गए", "किये गये", "किया जा चुका", "की जा चुकी",
    "हुई है", "हुआ है", "हुए हैं", "हुई हैं",
    "सफल रही", "सफल रहा", "सफल हुई", "सफल हुआ"]]
# "बुक है", "कन्फ़र्म है": a state, said as done
_CLAIM_STATE_NOUNS = tuple(norm(w) for w in ["बुक", "बुकिंग", "कन्फ़र्म", "कंफ़र्म", "पक्की", "पक्का", "रजिस्टर"])
# "निर्धारित है", "तय है" only about an appointment: the 2026-11-25 clinic read-back said "मैं पुष्टि करता हूँ कि ...
# अपॉइंटमेंट ... पर निर्धारित है" before the booking, while "कक्षा का समय तय है" (the timings are fixed) is a fact
_FIXED_WORDS = (norm("निर्धारित"), norm("तय"))
_MEETING_NOUNS = tuple(norm(w) for w in ["अपॉइंटमेंट", "अपॉइन्टमेंट", "अपाइंटमेंट", "बुकिंग", "सत्र", "सेशन", "स्लॉट",
                                          "मीटिंग", "विज़िट", "कॉल बैक", "कॉलबैक", "मुलाकात", "मुलाक़ात"])
_NEGATIONS = {norm("नहीं"), norm("न"), norm("ना")}
_CLAUSE_RE = re.compile(r"[^,;:।?!.—–]+")


def claims_done(text: str) -> str | None:
    """The clause of `text` that states a booking, payment or registration as done, or None."""
    for clause in _CLAUSE_RE.findall(text or ""):
        words = norm(clause).split()
        if not words or words[0] == norm("क्या"):
            continue
        nouns = [i for i, w in enumerate(words) if w.startswith(_CLAIM_NOUNS)]
        if not nouns:
            continue
        for i in range(nouns[0] + 1, len(words)):
            if words[i - 1] in _NEGATIONS:
                continue
            if any(tuple(words[i:i + len(v)]) == v for v in _CLAIM_VERBS):
                return clause.strip()
            if words[i] in (norm("है"), norm("हैं")) and words[i - 1].startswith(_CLAIM_STATE_NOUNS):
                return clause.strip()
    # "अपॉइंटमेंट कल, गुरुवार, सुबह पर निर्धारित है": the appointment and "fixed" may be commas apart
    for sentence in SENTENCE_RE.findall(text or ""):
        words = norm(sentence).split()
        if not words or words[0] == norm("क्या"):
            continue
        for i in range(1, len(words)):
            if words[i] in (norm("है"), norm("हैं")) and words[i - 1] in _FIXED_WORDS \
                    and words[i - 2:i - 1] != [norm("नहीं")] and any(w.startswith(_MEETING_NOUNS) for w in words[:i - 1]):
                return sentence.strip(" ।?!.")
    return None


_REQUEST = re.compile(r"(?:इए|िए|िये|इये|ाएँ|ाएं|ें)(?=[\s।.!?,]|$)")
_APOLOGY = re.compile(r"माफ़? कीजिए|माफ़? करें|माफ़? करना")


def asks_question(text: str) -> bool:
    """Does the text ask the caller for something: a question mark, or a polite request ("बताइए", "बोलिए",
    "दीजिए", "बताएँ")?"""
    text = _APOLOGY.sub("", text)                      # "माफ़ कीजिए" (sorry) asks for nothing
    return "?" in text or bool(_REQUEST.search(text)) or "कृपया" in text


def check_spoken(text: str, secrets=None, committed: bool | None = None) -> list[str]:
    """The last check on everything the agent says. A failure here is a bug in a spec or the engine."""
    problems = []
    if committed is False:
        claim = claims_done(text)
        if claim:
            problems.append(f"false_claim: {claim}")
    if LATIN_RE.search(text):
        problems.append("english_letters")
    if norm(text).startswith(norm("नमस्ते")):
        problems.append("namaste")
    if secrets is not None:
        for o in secrets.otps:
            if o in text or norm(digits_words(o)) in norm(text):
                problems.append("passcode_spoken")
    return problems
