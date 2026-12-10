"""New process per request so a stalled upstream can be cancelled on both platforms."""

import json
import sys

import akshare as ak


def main() -> int:
    request = json.load(sys.stdin)
    try:
        data = getattr(ak, request["function"])(**request["arguments"])
        result = {
            "version": ak.__version__,
            "rows": json.loads(
                data.to_json(
                    orient="records",
                    force_ascii=False,
                    date_format="iso",
                    double_precision=15,
                )
            ),
        }
    except Exception as exc:
        result = {"error": f"{type(exc).__name__}: {str(exc)[:240]}"}
    with open(request["output"], "w", encoding="utf-8") as output:
        json.dump(result, output, ensure_ascii=False, allow_nan=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
