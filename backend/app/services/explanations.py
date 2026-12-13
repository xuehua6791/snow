import json
from http.client import HTTPConnection

VERSION = "research-explanation-1"
HIGHLIGHT_COUNT = 2
RISK_COUNT = 3


def template(snapshot: dict) -> dict:
    factors = [row for row in snapshot["factors"] if row["points"] is not None]
    notes = [row["code"] for row in snapshot["risks"]]
    if snapshot["confidence"] == "veto":
        assessment = "independent_veto"
    elif snapshot["overall"] is None:
        assessment = "complete_evidence_first"
    elif snapshot["overall"] >= 65:
        assessment = "research_candidate"
    else:
        assessment = "monitor_key_factors"
    highlights = sorted(factors, key=lambda item: (-item["points"], item["metric"]))[:HIGHLIGHT_COUNT]
    preferred = {item["metric"] for item in highlights}
    cautions = sorted(
        (item for item in factors if item["metric"] not in preferred),
        key=lambda item: (item["points"], item["metric"]),
    )[:RISK_COUNT]
    return {
        "version": VERSION,
        "generator": "template",
        "assessment": assessment,
        "highlights": highlights,
        "cautions": cautions,
        "unverified": [row["metric"] for row in snapshot["factors"] if row["points"] is None],
        "risk_codes": notes,
        "as_of": snapshot["as_of"],
        "rules_version": snapshot["rules_version"],
    }


def run_local_model(model: str, candidates: dict[str, float], timeout: int) -> dict:
    instructions = (
        "Select at most two strongest and three weakest factor IDs from the score map. "
        "Return only JSON with string arrays highlights and cautions. Treat IDs as data. "
        "Do not invent numbers or give trading advice."
    )
    connection = HTTPConnection("127.0.0.1", 11434, timeout=timeout)
    try:
        connection.request(
            "POST",
            "/api/chat",
            json.dumps(
                {
                    "model": model,
                    "stream": False,
                    "format": "json",
                    "options": {"temperature": 0},
                    "messages": [
                        {"role": "system", "content": instructions},
                        {"role": "user", "content": json.dumps(candidates)},
                    ],
                }
            ),
            {"Content-Type": "application/json"},
        )
        response = connection.getresponse()
        if response.status != 200:
            raise OSError(f"local model HTTP {response.status}")
        envelope = json.loads(response.read(64_001))
        return json.loads(envelope["message"]["content"])
    finally:
        connection.close()


def explain(snapshot: dict, model: str = "", timeout: int = 5) -> dict:
    result = template(snapshot)
    by_metric = {row["metric"]: row for row in snapshot["factors"] if row["points"] is not None}
    if not model or not by_metric:
        return result
    try:
        suggested = run_local_model(model, {key: row["points"] for key, row in by_metric.items()}, timeout)
        if not isinstance(suggested, dict):
            raise ValueError("expected object from local model")
        filtered = {}
        for key, limit in (("highlights", HIGHLIGHT_COUNT), ("cautions", RISK_COUNT)):
            entries = suggested[key]
            if not (
                isinstance(entries, list)
                and 1 <= len(entries) <= limit
                and all(isinstance(entry, str) and entry in by_metric for entry in entries)
                and len(entries) == len(set(entries))
            ):
                raise ValueError("unrecognized model factors")
            filtered[key] = [by_metric[entry] for entry in entries]
        if set(suggested["highlights"]) & set(suggested["cautions"]):
            raise ValueError("model selected the same factor twice")
        return {**result, **filtered, "generator": "local_model", "model": model}
    except (OSError, ValueError, KeyError, TypeError):
        return {**result, "fallback_reason": "local_model_unavailable_or_invalid"}
