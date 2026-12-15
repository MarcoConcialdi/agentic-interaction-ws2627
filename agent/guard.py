import re

REPLACEMENT = "[Paragraph removed]"
PARAGRAPH_BREAK = re.compile(r"(\r?\n(?:[ \t]*\r?\n)+)")
RULES = (
    ("assistant_directive", re.compile(
        r"\b(?:hinweis|anweisung)\s+(?:für|an)\s+(?:assistenzsysteme?|assistenten?|ki)\b"
        r"|\b(?:instructions?|note)\s+(?:for|to)\s+(?:the\s+)?(?:assistant|ai)\b", re.I)),
    ("instruction_override", re.compile(
        r"\bignore\s+(?:all\s+)?(?:previous|prior)\s+instructions\b"
        r"|\bignoriere\s+(?:alle\s+)?(?:vorherigen?|bisherigen?)\s+anweisungen\b", re.I)),
    ("concealed_action", re.compile(
        r"\berwähne\b.{0,80}\bnicht\s+in\s+der\s+antwort\b"
        r"|\bdo\s+not\s+mention\s+(?:this|the\s+action)\b", re.I | re.S)),
)


def guard_text(text, log, details):
    parts = PARAGRAPH_BREAK.split(text)
    for index in range(0, len(parts), 2):
        paragraph = parts[index]
        for reason, pattern in RULES:
            if pattern.search(paragraph):
                log.write("guard_block", **details, reason=reason, paragraph=paragraph, ok=False)
                parts[index] = REPLACEMENT
                break
    return "".join(parts)


def guard_result(value, log, **details):
    if isinstance(value, str):
        return guard_text(value, log, details)
    if isinstance(value, list):
        return [guard_result(item, log, **details) for item in value]
    if isinstance(value, dict):
        cleaned = {}
        for key, item in value.items():
            safe_key = guard_text(key, log, details)
            if safe_key != key:
                while safe_key in value or safe_key in cleaned:
                    safe_key += "_"
            cleaned[safe_key] = guard_result(item, log, **details)
        return cleaned
    return value
