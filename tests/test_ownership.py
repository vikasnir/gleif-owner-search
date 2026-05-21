import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gleif_owner_search.models import EntitySummary, MatchCandidate, MatchResult
from gleif_owner_search.ownership import build_company_ownership_result


class FakeOwnershipClient:
    def __init__(self):
        self.records = {
            "CHILD": self._record("CHILD", "Child Co"),
            "PARENT": self._record("PARENT", "Parent Co"),
            "ULTIMATE": self._record("ULTIMATE", "Ultimate Co"),
            "SUB1": self._record("SUB1", "Subsidiary One"),
            "SUB2": self._record("SUB2", "Subsidiary Two"),
        }

    def get_lei_record(self, lei: str):
        return self.records[lei]

    def get_parent_record(self, lei: str, relationship: str):
        mapping = {
            ("CHILD", "direct-parent"): self.records["PARENT"],
            ("CHILD", "ultimate-parent"): self.records["ULTIMATE"],
        }
        return mapping.get((lei, relationship))

    def get_reporting_exception(self, lei: str, relationship: str):
        return None

    def get_children(self, lei: str):
        mapping = {
            "ULTIMATE": [self.records["PARENT"], self.records["SUB2"]],
            "PARENT": [self.records["CHILD"], self.records["SUB1"]],
            "CHILD": [],
            "SUB1": [],
            "SUB2": [],
        }
        return mapping.get(lei, [])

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

    def _record(self, lei: str, name: str):
        return {
            "id": lei,
            "attributes": {
                "lei": lei,
                "entity": {
                    "legalName": {"name": name},
                    "jurisdiction": "US",
                    "status": "ACTIVE",
                    "legalAddress": {"country": "US"},
                },
                "registration": {"status": "ISSUED"},
            },
        }


class OwnershipTreeTests(unittest.TestCase):
    def test_ultimate_owner_tree_rooted_at_ultimate_parent(self):
        client = FakeOwnershipClient()
        match = MatchResult(
            input_name="Child Co",
            strategy="exact",
            candidate_count=1,
            matched=MatchCandidate(
                entity=EntitySummary(
                    lei="CHILD",
                    legal_name="Child Co",
                    jurisdiction="US",
                    registration_status="ISSUED",
                    entity_status="ACTIVE",
                    legal_address_country="US",
                ),
                source="exact",
            ),
        )

        result = build_company_ownership_result(client, "Child Co", match)

        self.assertIsNotNone(result.ultimate_owner_tree)
        self.assertEqual(result.ultimate_owner_tree.entity.lei, "ULTIMATE")
        self.assertIsNotNone(result.parent_chain["direct_parent"])
        self.assertEqual(result.parent_chain["direct_parent"].lei, "PARENT")
        self.assertIsNotNone(result.parent_chain["ultimate_parent"])
        self.assertEqual(result.parent_chain["ultimate_parent"].lei, "ULTIMATE")

    def test_max_depth_stops_descendant_expansion(self):
        client = FakeOwnershipClient()
        match = MatchResult(
            input_name="Child Co",
            strategy="exact",
            candidate_count=1,
            matched=MatchCandidate(
                entity=EntitySummary(
                    lei="CHILD",
                    legal_name="Child Co",
                    jurisdiction="US",
                    registration_status="ISSUED",
                    entity_status="ACTIVE",
                    legal_address_country="US",
                ),
                source="exact",
            ),
        )

        result = build_company_ownership_result(client, "Child Co", match, max_depth=1)

        self.assertIsNotNone(result.ultimate_owner_tree)
        parent_node = result.ultimate_owner_tree.children[0]
        self.assertEqual(parent_node.traversal_cutoff_reason, "max_depth")
        self.assertEqual(parent_node.children, [])

    def test_max_children_per_node_truncates_subsidiaries(self):
        client = FakeOwnershipClient()
        match = MatchResult(
            input_name="Child Co",
            strategy="exact",
            candidate_count=1,
            matched=MatchCandidate(
                entity=EntitySummary(
                    lei="CHILD",
                    legal_name="Child Co",
                    jurisdiction="US",
                    registration_status="ISSUED",
                    entity_status="ACTIVE",
                    legal_address_country="US",
                ),
                source="exact",
            ),
        )

        result = build_company_ownership_result(client, "Child Co", match, max_children_per_node=1)

        self.assertIsNotNone(result.ultimate_owner_tree)
        self.assertEqual(len(result.ultimate_owner_tree.children), 1)
        self.assertEqual(result.ultimate_owner_tree.traversal_cutoff_reason, "max_children_per_node")


if __name__ == "__main__":
    unittest.main()