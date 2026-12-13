import re

from app.core.normalize import security_id

CODE = re.compile(
    r"(?<![A-Z0-9])(?:SH|SZ|BJ)?[.:-]?[0-9]{6}(?:[.:-](?:SH|SZ|BJ))?(?![A-Z0-9])",
    flags=re.IGNORECASE | re.ASCII,
)
URL = re.compile(r"\b(?:https?|ths)://\S+", flags=re.IGNORECASE)


def parse_import(content: str) -> dict:
    unsupported_links = len(URL.findall(content))
    symbols = []
    invalid = []
    duplicates = 0
    known = set()
    for match in CODE.finditer(URL.sub(" ", content)):
        raw = match.group().strip(":-.")
        try:
            identity = security_id(raw)
        except ValueError:
            if raw not in invalid:
                invalid.append(raw)
            continue
        if identity in known:
            duplicates += 1
            continue
        known.add(identity)
        symbols.append(identity)
    return {
        "symbols": symbols,
        "invalid": invalid,
        "duplicates": duplicates,
        "unsupported_links": unsupported_links,
        "limit": 500,
    }
