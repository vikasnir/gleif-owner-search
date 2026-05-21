from __future__ import annotations

import argparse
import csv
import json
import ssl
from datetime import datetime, timezone
from pathlib import Path

from gleif_owner_search.client import GLEIFClient
from gleif_owner_search.matching import resolve_company_name
from gleif_owner_search.ownership import build_company_ownership_result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Resolve company names to GLEIF LEIs and export ownership trees.",
    )
    parser.add_argument("input_file", type=Path, help="Text file containing one company name per line.")
    parser.add_argument("output_file", type=Path, help="JSON file to write aggregated output.")
    parser.add_argument(
        "--input-format",
        choices=["auto", "text", "csv"],
        default="auto",
        help="Input format. Auto treats .csv files as CSV and everything else as plain text.",
    )
    parser.add_argument(
        "--name-column",
        default="company_name",
        help="CSV column for the company name. Fallbacks include name and legal_name.",
    )
    parser.add_argument(
        "--jurisdiction-column",
        default="jurisdiction",
        help="CSV column containing jurisdiction to help disambiguate matches.",
    )
    parser.add_argument(
        "--country-column",
        default="country",
        help="CSV column containing legal-address country to help disambiguate matches.",
    )
    parser.add_argument(
        "--id-column",
        default="id",
        help="CSV column for the local identifier to pass through to output.",
    )
    parser.add_argument("--timeout", type=float, default=20.0, help="HTTP timeout in seconds.")
    parser.add_argument("--page-size", type=int, default=10, help="Search page size for exact legal-name lookup.")
    parser.add_argument("--max-depth", type=int, help="Maximum descendant depth to traverse from the ownership root.")
    parser.add_argument(
        "--max-children-per-node",
        type=int,
        help="Maximum number of direct subsidiaries to expand for any single entity.",
    )
    parser.add_argument("--max-nodes", type=int, help="Maximum total ownership nodes to include in a tree.")
    parser.add_argument("--ca-file", type=Path, help="Path to a CA bundle file for HTTPS verification.")
    parser.add_argument(
        "--insecure",
        action="store_true",
        help="Disable HTTPS certificate verification for environments with intercepting proxies.",
    )
    parser.add_argument(
        "--include-unmatched",
        action="store_true",
        help="Keep unmatched companies in the output instead of skipping them.",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    ssl_context = _build_ssl_context(args.ca_file, args.insecure)
    client = GLEIFClient(timeout=args.timeout, ssl_context=ssl_context)
    input_rows = _read_input_rows(
        args.input_file,
        input_format=args.input_format,
        name_column=args.name_column,
        jurisdiction_column=args.jurisdiction_column,
        country_column=args.country_column,
        id_column=args.id_column,
    )

    companies: list[dict] = []
    for row in input_rows:
        company_name = row["company_name"]
        match = resolve_company_name(
            client,
            company_name,
            page_size=args.page_size,
            jurisdiction=row.get("jurisdiction"),
            country=row.get("country"),
        )
        if not match.matched and not args.include_unmatched:
            continue
        result = build_company_ownership_result(
            client,
            company_name,
            match,
            max_depth=args.max_depth,
            max_children_per_node=args.max_children_per_node,
            max_nodes=args.max_nodes,
            local_id=row.get("local_id"),
            extra_fields=row.get("extra_fields") or {},
        )
        companies.append(result.to_dict())

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "company_count": len(companies),
        "companies": companies,
    }
    args.output_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return 0


def _read_input_rows(
    path: Path,
    input_format: str,
    name_column: str,
    jurisdiction_column: str,
    country_column: str,
    id_column: str = "id",
) -> list[dict]:
    resolved_format = _resolve_input_format(path, input_format)
    if resolved_format == "csv":
        return _read_csv_rows(path, name_column, jurisdiction_column, country_column, id_column)
    return _read_text_rows(path)


def _resolve_input_format(path: Path, input_format: str) -> str:
    if input_format != "auto":
        return input_format
    return "csv" if path.suffix.casefold() == ".csv" else "text"


def _read_text_rows(path: Path) -> list[dict]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [
        {"company_name": line.strip(), "jurisdiction": None, "country": None, "local_id": None, "extra_fields": {}}
        for line in lines
        if line.strip()
    ]


def _read_csv_rows(
    path: Path,
    name_column: str,
    jurisdiction_column: str,
    country_column: str,
    id_column: str = "id",
) -> list[dict]:
    _known_columns = {name_column, "name", "legal_name", jurisdiction_column, country_column, id_column}
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows: list[dict] = []
        for raw_row in reader:
            company_name = _read_first_present_value(raw_row, [name_column, "name", "legal_name"])
            if not company_name:
                continue
            extra_fields = {
                k: _empty_to_none(v)
                for k, v in raw_row.items()
                if k not in _known_columns
            }
            rows.append(
                {
                    "company_name": company_name,
                    "jurisdiction": _empty_to_none(raw_row.get(jurisdiction_column)),
                    "country": _empty_to_none(raw_row.get(country_column)),
                    "local_id": _empty_to_none(raw_row.get(id_column)),
                    "extra_fields": extra_fields,
                }
            )
        return rows


def _read_first_present_value(row: dict[str, str | None], keys: list[str]) -> str | None:
    for key in keys:
        value = _empty_to_none(row.get(key))
        if value:
            return value
    return None


def _empty_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _build_ssl_context(ca_file: Path | None, insecure: bool) -> ssl.SSLContext:
    if insecure:
        return ssl._create_unverified_context()
    if ca_file:
        return ssl.create_default_context(cafile=str(ca_file))
    return ssl.create_default_context()


if __name__ == "__main__":
    raise SystemExit(main())
