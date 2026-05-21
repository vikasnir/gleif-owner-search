import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gleif_owner_search.cli import _read_input_rows


class CliInputTests(unittest.TestCase):
    def test_csv_reader_handles_quoted_company_names_with_commas(self):
        csv_content = "company_name,jurisdiction,country\n\"Citibank, N.A.\",US-NY,US\n"

        with tempfile.TemporaryDirectory() as temp_dir:
            csv_path = Path(temp_dir) / "companies.csv"
            csv_path.write_text(csv_content, encoding="utf-8")

            rows = _read_input_rows(
                csv_path,
                input_format="csv",
                name_column="company_name",
                jurisdiction_column="jurisdiction",
                country_column="country",
            )

        self.assertEqual(
            rows,
            [
                {
                    "company_name": "Citibank, N.A.",
                    "jurisdiction": "US-NY",
                    "country": "US",
                    "local_id": None,
                    "extra_fields": {},
                }
            ],
        )

    def test_csv_reader_captures_local_id_and_extra_fields(self):
        csv_content = "id,company_name,jurisdiction,country,industry,notes\nCOMP-001,Apple Inc.,US-CA,US,Technology,Public company\n"

        with tempfile.TemporaryDirectory() as temp_dir:
            csv_path = Path(temp_dir) / "companies.csv"
            csv_path.write_text(csv_content, encoding="utf-8")

            rows = _read_input_rows(
                csv_path,
                input_format="csv",
                name_column="company_name",
                jurisdiction_column="jurisdiction",
                country_column="country",
            )

        self.assertEqual(
            rows,
            [
                {
                    "company_name": "Apple Inc.",
                    "jurisdiction": "US-CA",
                    "country": "US",
                    "local_id": "COMP-001",
                    "extra_fields": {"industry": "Technology", "notes": "Public company"},
                }
            ],
        )


if __name__ == "__main__":
    unittest.main()