"""Diagnose a scan worker from a local JSON event stream."""

import argparse
import json
from pathlib import Path

from watchdog import inspect


def main() -> None:
    """Read the event stream and emit a JSON status report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("events", type=Path, help="path to a JSON worker event stream")
    args = parser.parse_args()
    try:
        result = inspect(json.loads(args.events.read_text(encoding="utf-8")))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
