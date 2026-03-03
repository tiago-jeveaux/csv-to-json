# csv-to-json

A simple Python CLI tool to convert CSV files into structured JSON.

## Features

- Automatic type inference (integers, floats, booleans, null for empty)
- Handles quoted fields with commas
- UTF-8 support
- Output to file or stdout
- Configurable indentation
- No external dependencies — uses only Python standard library

## Usage

```bash
python3 csv_to_json.py <input.csv> [options]
```

### Options

| Flag | Description |
|------|-------------|
| `-o`, `--output` | Output file path (default: `<input>.json`) |
| `--indent N` | JSON indentation level (default: 2) |
| `--no-infer` | Keep all values as strings |
| `--stdout` | Print to stdout instead of writing a file |

### Examples

```bash
# Basic conversion (creates data.json)
python3 csv_to_json.py data.csv

# Custom output path
python3 csv_to_json.py data.csv -o output.json

# Print to terminal
python3 csv_to_json.py data.csv --stdout

# Keep all values as strings
python3 csv_to_json.py data.csv --no-infer
```

## Sample

Given `sample.csv`:

```csv
name,age,city,active
Alice,30,New York,true
Bob,25,Los Angeles,false
```

Output:

```json
[
  {
    "name": "Alice",
    "age": 30,
    "city": "New York",
    "active": true
  },
  {
    "name": "Bob",
    "age": 25,
    "city": "Los Angeles",
    "active": false
  }
]
```
