"""File-based companion to the native context comparison panel."""
import argparse
import json
from pathlib import Path

_LIMIT = 16 * 1024 * 1024


def measure(path):
    with Path(path).open("rb") as stream:
        content = stream.read(_LIMIT + 1)
    if len(content) > _LIMIT:
        raise ValueError("Input exceeds 16 MiB")
    return {"bytes_utf8": len(content), "code_points": len(content.decode("utf-8"))}


def compare(before, after):
    return {"before": before, "after": after, "difference": before - after,
            "reduction_percent": round((before - after) * 100 / before, 2) if before else None}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Compare two local UTF-8 context files")
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--before-tokens", type=int)
    parser.add_argument("--after-tokens", type=int)
    args = parser.parse_args(argv)
    counts = args.before_tokens, args.after_tokens
    if counts != (None, None) and any(x is None or x < 0 or x > 10**12 for x in counts):
        parser.error("provide both measured token counts, from 0 to 10^12")
    try:
        before, after = measure(args.before), measure(args.after)
    except (OSError, UnicodeError, ValueError) as error:
        parser.exit(1, f"context: {error}\n")
    result = {kind: compare(before[kind], after[kind]) for kind in before}
    if counts != (None, None):
        result["provided_tokens"] = compare(*counts)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
