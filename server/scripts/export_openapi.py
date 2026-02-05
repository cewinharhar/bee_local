#!/usr/bin/env python3
"""
Export OpenAPI schema from the Bee Service.

Usage:
    python scripts/export_openapi.py
    python scripts/export_openapi.py --output clients/openapi.json
"""

import argparse
import json
from pathlib import Path


def export_schema(output_path: Path):
    """Export OpenAPI schema to JSON file."""
    from app.main import app

    schema = app.openapi()

    # Add server URLs for different environments
    schema["servers"] = [
        {"url": "http://localhost:8000", "description": "Local development"},
        {"url": "http://localhost:8001", "description": "Alternative port"},
        {"url": "http://{host}:{port}", "description": "Custom host",
         "variables": {
             "host": {"default": "192.168.1.100"},
             "port": {"default": "8000"}
         }},
    ]

    # Write schema
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(schema, f, indent=2)

    print(f"OpenAPI schema exported to: {output_path}")
    print(f"Endpoints: {len(schema['paths'])}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Export OpenAPI schema")
    parser.add_argument(
        "--output", "-o",
        type=Path,
        default=Path("clients/openapi.json"),
        help="Output path for schema JSON"
    )
    args = parser.parse_args()

    export_schema(args.output)
