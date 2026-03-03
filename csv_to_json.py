#!/usr/bin/env python3
"""Convert CSV files to structured JSON."""

import argparse
import csv
import json
import sys
from pathlib import Path


def infer_type(value):
    """Infer the Python type of a string value.

    Handles None (missing CSV fields) and list values (extra CSV fields)
    in addition to normal string values.
    """
    if value is None:
        return None
    if isinstance(value, list):
        return [infer_type(v) for v in value]
    if value == "":
        return None
    if value.lower() in ("true", "false"):
        return value.lower() == "true"
    try:
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        pass
    return value


def csv_to_json(input_path, output_path=None, indent=2, no_infer=False, delimiter=","):
    """Read a CSV file and convert it to JSON.

    Args:
        input_path: Path to the input CSV file.
        output_path: Path for the output JSON file. Defaults to input with .json extension.
        indent: JSON indentation level.
        no_infer: If True, keep all values as strings.
        delimiter: Column delimiter character (default: comma).
    """
    input_path = Path(input_path)
    if not input_path.exists():
        print(f"Error: file not found: {input_path}", file=sys.stderr)
        sys.exit(1)

    if output_path is None:
        output_path = input_path.with_suffix(".json")
    else:
        output_path = Path(output_path)

    with open(input_path, newline="", encoding="utf-8") as csvfile:
        reader = csv.DictReader(csvfile, delimiter=delimiter)
        rows = []
        for row in reader:
            # Skip blank rows (e.g. trailing newlines)
            if all(v == "" for v in row.values()):
                continue
            if no_infer:
                rows.append(dict(row))
            else:
                rows.append({k: infer_type(v) for k, v in row.items()})

    json_str = json.dumps(rows, indent=indent, ensure_ascii=False)

    if str(output_path) == "-":
        print(json_str)
    else:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(json_str + "\n")
        print(f"Converted {len(rows)} rows -> {output_path}")


def main():
    parser = argparse.ArgumentParser(description="Convert CSV files to structured JSON.")
    parser.add_argument("input", help="Path to the input CSV file")
    parser.add_argument("-o", "--output", help="Output JSON file path (default: <input>.json)")
    parser.add_argument("--indent", type=int, default=2, help="JSON indentation (default: 2)")
    parser.add_argument("--no-infer", action="store_true", help="Keep all values as strings")
    parser.add_argument("-d", "--delimiter", default=",", help="Column delimiter (default: comma)")
    parser.add_argument("--stdout", action="store_true", help="Print JSON to stdout instead of file")

    args = parser.parse_args()
    output = "-" if args.stdout else args.output
    csv_to_json(args.input, output, args.indent, args.no_infer, args.delimiter)


if __name__ == "__main__":
    main()
