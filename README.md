# GLEIF Owner Search

This project reads company names from a text file or CSV, finds the best matching GLEIF LEI for each company, discovers ownership relationships, and writes JSON rooted at the ultimate owner when available.

## Features

- Exact legal-name search first, fuzzy fallback only when exact search returns no results.
- CSV input with optional `jurisdiction` and `country` columns for match disambiguation.
- GLEIF Level 1 LEI record lookup.
- Direct parent and ultimate parent lookup, with reporting-exception capture.
- Descendant discovery using the GLEIF `ownedBy` filter.
- Traversal caps for depth, children per node, and total nodes.
- Aggregated JSON output for batch processing.

## Input format

Provide one company name per line:

```text
Apple Inc.
Citibank, N.A.
HSBC Holdings plc
```

Or a CSV with disambiguation fields:

```csv
company_name,jurisdiction,country
Apple Inc.,US-CA,US
HSBC Holdings plc,GB,GB
```

## Run

```bash
cd /Users/vcosn/Dev/gleif-owner-search
python3 -m gleif_owner_search.cli sample_data/companies.txt output.json
```

Or install it locally first:

```bash
cd /Users/vcosn/Dev/gleif-owner-search
python3 -m pip install -e .
gleif-owner-search sample_data/companies.txt output.json
```

Example CSV run with traversal limits:

```bash
cd /Users/vcosn/Dev/gleif-owner-search
python3 -m gleif_owner_search.cli sample_data/companies.csv output.json --input-format csv --max-depth 2 --max-children-per-node 25
```

## Output shape

The generated JSON contains:

- `input_company_name`: original search string
- `match`: chosen LEI, search strategy, and candidate metadata
- `match.applied_filters`: jurisdiction and country filters used during disambiguation
- `matched_entity`: the matched LEI record summary
- `parent_chain`: direct and ultimate parent summaries where available
- `reporting_exceptions`: any direct-parent or ultimate-parent reporting exceptions
- `ultimate_owner_tree`: tree rooted at the ultimate parent, or the matched entity if no ultimate parent is published
- `ultimate_owner_tree.traversal_cutoff_reason`: indicates whether traversal was capped by `max_depth`, `max_children_per_node`, `max_nodes`, or a cycle

## Notes

- GLEIF API rate limiting is documented at 60 requests per minute per user.
- Ownership data may be absent for some legal entities. In those cases the output keeps reporting exceptions instead of silently dropping the missing relationship.
