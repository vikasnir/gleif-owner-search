from __future__ import annotations

import re

from gleif_owner_search.client import GLEIFClient
from gleif_owner_search.models import MatchCandidate, MatchResult


def resolve_company_name(
    client: GLEIFClient,
    company_name: str,
    page_size: int = 10,
    jurisdiction: str | None = None,
    country: str | None = None,
) -> MatchResult:
    exact_records = client.search_exact_legal_name(company_name, page_size=page_size)
    exact_candidates = [
        MatchCandidate(entity=client.summarize_entity(record), source="exact")
        for record in exact_records
    ]
    filtered_exact_candidates = _apply_disambiguation_filters(exact_candidates, jurisdiction, country)
    matched_exact = _choose_best_candidate(company_name, filtered_exact_candidates, jurisdiction, country)
    if matched_exact:
        return MatchResult(
            input_name=company_name,
            strategy="exact",
            candidate_count=len(filtered_exact_candidates),
            matched=matched_exact,
            applied_filters={"jurisdiction": jurisdiction, "country": country},
            candidates=filtered_exact_candidates,
        )

    fuzzy_records = client.search_fuzzy_legal_name(company_name)
    fuzzy_candidates = [
        MatchCandidate(entity=client.summarize_entity(record), source="fuzzy")
        for record in fuzzy_records
    ]
    filtered_fuzzy_candidates = _apply_disambiguation_filters(fuzzy_candidates, jurisdiction, country)
    matched_fuzzy = _choose_best_candidate(company_name, filtered_fuzzy_candidates, jurisdiction, country)
    return MatchResult(
        input_name=company_name,
        strategy="fuzzy" if matched_fuzzy else "unmatched",
        candidate_count=len(filtered_fuzzy_candidates),
        matched=matched_fuzzy,
        applied_filters={"jurisdiction": jurisdiction, "country": country},
        candidates=filtered_fuzzy_candidates,
    )


def _choose_best_candidate(
    company_name: str,
    candidates: list[MatchCandidate],
    jurisdiction: str | None,
    country: str | None,
) -> MatchCandidate | None:
    if not candidates:
        return None

    target = _normalize_name(company_name)
    normalized_jurisdiction = jurisdiction.casefold() if jurisdiction else None
    normalized_country = country.casefold() if country else None

    def ranking(candidate: MatchCandidate) -> tuple[int, int, int, str]:
        name = _normalize_name(candidate.entity.legal_name)
        exact_match = 0 if name == target else 1
        filter_penalty = _filter_penalty(candidate, normalized_jurisdiction, normalized_country)
        active_entity = 0 if candidate.entity.entity_status == "ACTIVE" else 1
        issued_registration = 0 if candidate.entity.registration_status == "ISSUED" else 1
        return (
            exact_match,
            filter_penalty,
            active_entity,
            issued_registration,
            candidate.entity.legal_name.casefold(),
        )

    return sorted(candidates, key=ranking)[0]


def _apply_disambiguation_filters(
    candidates: list[MatchCandidate],
    jurisdiction: str | None,
    country: str | None,
) -> list[MatchCandidate]:
    if not candidates:
        return []
    normalized_jurisdiction = jurisdiction.casefold() if jurisdiction else None
    normalized_country = country.casefold() if country else None
    filtered = [
        candidate
        for candidate in candidates
        if _matches_filters(candidate, normalized_jurisdiction, normalized_country)
    ]
    return filtered or candidates


def _matches_filters(
    candidate: MatchCandidate,
    jurisdiction: str | None,
    country: str | None,
) -> bool:
    if jurisdiction and (candidate.entity.jurisdiction or "").casefold() != jurisdiction:
        return False
    if country and (candidate.entity.legal_address_country or "").casefold() != country:
        return False
    return True


def _filter_penalty(
    candidate: MatchCandidate,
    jurisdiction: str | None,
    country: str | None,
) -> int:
    penalty = 0
    if jurisdiction and (candidate.entity.jurisdiction or "").casefold() != jurisdiction:
        penalty += 1
    if country and (candidate.entity.legal_address_country or "").casefold() != country:
        penalty += 1
    return penalty


def _normalize_name(value: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", " ", value.casefold())
    return " ".join(normalized.split())
