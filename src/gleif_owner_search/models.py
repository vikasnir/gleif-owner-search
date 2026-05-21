from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class EntitySummary:
    lei: str
    legal_name: str
    jurisdiction: str | None
    registration_status: str | None
    entity_status: str | None
    legal_address_country: str | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class MatchCandidate:
    entity: EntitySummary
    source: str
    score: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "entity": self.entity.to_dict(),
            "source": self.source,
            "score": self.score,
        }


@dataclass(slots=True)
class MatchResult:
    input_name: str
    strategy: str
    candidate_count: int
    matched: MatchCandidate | None
    applied_filters: dict[str, str | None] = field(default_factory=dict)
    candidates: list[MatchCandidate] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "input_name": self.input_name,
            "strategy": self.strategy,
            "candidate_count": self.candidate_count,
            "matched": self.matched.to_dict() if self.matched else None,
            "applied_filters": self.applied_filters,
            "candidates": [candidate.to_dict() for candidate in self.candidates],
        }


@dataclass(slots=True)
class ReportingException:
    relationship: str
    data: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "relationship": self.relationship,
            "data": self.data,
        }


@dataclass(slots=True)
class OwnershipNode:
    entity: EntitySummary
    relationship_to_parent: str | None
    children: list["OwnershipNode"] = field(default_factory=list)
    traversal_cutoff_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "entity": self.entity.to_dict(),
            "relationship_to_parent": self.relationship_to_parent,
            "children": [child.to_dict() for child in self.children],
            "traversal_cutoff_reason": self.traversal_cutoff_reason,
        }


@dataclass(slots=True)
class CompanyOwnershipResult:
    input_company_name: str
    match: MatchResult
    matched_entity: EntitySummary | None
    parent_chain: dict[str, EntitySummary | None]
    reporting_exceptions: dict[str, ReportingException | None]
    ultimate_owner_tree: OwnershipNode | None
    local_id: str | None = None
    extra_fields: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "local_id": self.local_id,
            "input_company_name": self.input_company_name,
            "extra_fields": self.extra_fields,
            "match": self.match.to_dict(),
            "matched_entity": self.matched_entity.to_dict() if self.matched_entity else None,
            "parent_chain": {
                key: value.to_dict() if value else None
                for key, value in self.parent_chain.items()
            },
            "reporting_exceptions": {
                key: value.to_dict() if value else None
                for key, value in self.reporting_exceptions.items()
            },
            "ultimate_owner_tree": self.ultimate_owner_tree.to_dict() if self.ultimate_owner_tree else None,
        }
