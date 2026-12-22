"""Calendar arithmetic for weekday references in English scheduling requests."""

import re
from datetime import datetime, timedelta

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
WEEKDAY_REFERENCE = re.compile(
    rf"\b({'|'.join(WEEKDAYS)})\s+(before|after)\s+"
    r"(today|\d{4}-\d{2}-\d{2}|\d{1,2}\s+[a-z]+\s+\d{4}|[a-z]+\s+\d{1,2},?\s+\d{4})\b",
    re.IGNORECASE,
)


def weekday_hints(task, today):
    """Supply only verified dates. Leave other expressions for the model to clarify."""
    hints = []
    for name, relation, raw in WEEKDAY_REFERENCE.findall(task):
        reference = today if raw.lower() == "today" else raw.replace(",", "")
        for fmt in ("%Y-%m-%d", "%d %b %Y", "%d %B %Y", "%b %d %Y", "%B %d %Y"):
            try:
                base = datetime.strptime(reference, fmt).date()
                break
            except ValueError:
                continue
        else:
            continue
        weekday = WEEKDAYS.index(name.title())
        direction = 1 if relation.lower() == "after" else -1
        # A strict before/after reference skips a matching day by a full week.
        distance = (direction * (weekday - base.weekday())) % 7 or 7
        try:
            target = base + timedelta(days=direction * distance)
        except OverflowError:
            continue
        hints.append(f"The {name.title()} {relation.lower()} {base} is {target}.")
    return " ".join(hints)
