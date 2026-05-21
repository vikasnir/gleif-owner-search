import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gleif_owner_search.matching import resolve_company_name
from gleif_owner_search.models import EntitySummary


class FakeClient:
    def __init__(self, exact_records=None, fuzzy_records=None):
        self._exact_records = exact_records or []
        self._fuzzy_records = fuzzy_records or []

    def search_exact_legal_name(self, company_name: str, page_size: int = 10):
        return self._exact_records

    def search_fuzzy_legal_name(self, company_name: str):
        return self._fuzzy_records

    def summarize_entity(self, record):
        attributes = record["attributes"]
        entity = attributes["entity"]
        registration = attributes["registration"]
        return EntitySummary(
            lei=attributes["lei"],
            legal_name=entity["legalName"]["name"],
            jurisdiction=entity.get("jurisdiction"),
            registration_status=registration.get("status"),
            entity_status=entity.get("status"),
            legal_address_country=entity.get("legalAddress", {}).get("country"),
        )


def _record(lei: str, name: str, entity_status: str = "ACTIVE", registration_status: str = "ISSUED"):
    return {
        "id": lei,
        "attributes": {
            "lei": lei,
            "entity": {
                "legalName": {"name": name},
                "jurisdiction": "US",
                "status": entity_status,
                "legalAddress": {"country": "US"},
            },
            "registration": {"status": registration_status},
        },
    }


class ResolveCompanyNameTests(unittest.TestCase):
    def test_exact_match_wins_when_available(self):
        client = FakeClient(
            exact_records=[
                _record("A", "Apple Incorporated"),
                _record("B", "Apple Inc."),
            ]
        )

        result = resolve_company_name(client, "Apple Inc.")

        self.assertEqual(result.strategy, "exact")
        self.assertIsNotNone(result.matched)
        self.assertEqual(result.matched.entity.lei, "B")

    def test_fuzzy_used_only_when_exact_is_empty(self):
        client = FakeClient(
            exact_records=[],
            fuzzy_records=[_record("C", "Citibank N A")],
        )

        result = resolve_company_name(client, "Citibank, N.A.")

        self.assertEqual(result.strategy, "fuzzy")
        self.assertIsNotNone(result.matched)
        self.assertEqual(result.matched.entity.lei, "C")

    def test_unmatched_when_no_candidates_exist(self):
        client = FakeClient()

        result = resolve_company_name(client, "No Such Company")

        self.assertEqual(result.strategy, "unmatched")
        self.assertIsNone(result.matched)

    def test_jurisdiction_filter_prefers_matching_candidate(self):
        client = FakeClient(
            exact_records=[
                _record("A", "Apple Inc."),
                _record("B", "Apple Inc."),
            ]
        )
        client._exact_records[0]["attributes"]["entity"]["jurisdiction"] = "US-DE"
        client._exact_records[1]["attributes"]["entity"]["jurisdiction"] = "US-CA"

        result = resolve_company_name(client, "Apple Inc.", jurisdiction="US-CA")

        self.assertIsNotNone(result.matched)
        self.assertEqual(result.matched.entity.lei, "B")
        self.assertEqual(result.applied_filters["jurisdiction"], "US-CA")

    def test_country_filter_falls_back_to_all_candidates_when_none_match(self):
        client = FakeClient(
            exact_records=[
                _record("A", "Apple Inc."),
                _record("B", "Apple Inc."),
            ]
        )

        result = resolve_company_name(client, "Apple Inc.", country="GB")

        self.assertIsNotNone(result.matched)
        self.assertEqual(result.candidate_count, 2)


if __name__ == "__main__":
    unittest.main()
