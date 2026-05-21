from __future__ import annotations

import json
import ssl
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin
from urllib.request import Request, urlopen

from gleif_owner_search.models import EntitySummary, ReportingException


class GLEIFClient:
    def __init__(
        self,
        base_url: str = "https://api.gleif.org",
        timeout: float = 20.0,
        retries: int = 3,
        backoff_seconds: float = 1.0,
        ssl_context: ssl.SSLContext | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.retries = retries
        self.backoff_seconds = backoff_seconds
        self.ssl_context = ssl_context or ssl.create_default_context()

    def search_exact_legal_name(self, company_name: str, page_size: int = 10) -> list[dict[str, Any]]:
        return self._collect_paginated(
            "/api/v1/lei-records",
            {
                "filter[entity.legalName]": company_name,
                "page[size]": page_size,
                "page[number]": 1,
            },
            max_pages=2,
        )

    def search_fuzzy_legal_name(self, company_name: str, limit: int = 5) -> list[dict[str, Any]]:
        payload = self._get_json(
            "/api/v1/fuzzycompletions",
            {
                "field": "entity.legalName",
                "q": company_name,
            },
        )
        records: list[dict[str, Any]] = []
        for item in payload.get("data", [])[:limit]:
            related = item.get("relationships", {}).get("lei-records", {}).get("links", {}).get("related")
            if not related:
                related = item.get("links", {}).get("related")
            if not related:
                continue
            related_payload = self._get_json_from_url(related)
            if isinstance(related_payload.get("data"), list):
                records.extend(related_payload["data"])
            elif related_payload.get("data"):
                records.append(related_payload["data"])
        return records

    def get_lei_record(self, lei: str) -> dict[str, Any]:
        payload = self._get_json(f"/api/v1/lei-records/{lei}")
        return payload["data"]

    def get_children(self, lei: str, page_size: int = 100) -> list[dict[str, Any]]:
        return self._collect_paginated(
            "/api/v1/lei-records",
            {
                "filter[ownedBy]": lei,
                "page[size]": page_size,
                "page[number]": 1,
            },
            max_pages=20,
        )

    def get_parent_record(self, lei: str, relationship: str) -> dict[str, Any] | None:
        payload = self._get_optional_json(f"/api/v1/lei-records/{lei}/{relationship}")
        if not payload:
            return None
        data = payload.get("data")
        if isinstance(data, list):
            return data[0] if data else None
        return data

    def get_reporting_exception(self, lei: str, relationship: str) -> ReportingException | None:
        payload = self._get_optional_json(f"/api/v1/lei-records/{lei}/{relationship}-reporting-exception")
        if not payload or not payload.get("data"):
            return None
        data = payload["data"]
        if isinstance(data, list):
            data = data[0] if data else None
        if not data:
            return None
        return ReportingException(relationship=relationship, data=data)

    def summarize_entity(self, record: dict[str, Any]) -> EntitySummary:
        attributes = record.get("attributes", {})
        entity = attributes.get("entity", {})
        registration = attributes.get("registration", {})
        legal_name = entity.get("legalName", {}).get("name", record.get("id", ""))
        legal_address = entity.get("legalAddress", {})
        return EntitySummary(
            lei=attributes.get("lei", record.get("id", "")),
            legal_name=legal_name,
            jurisdiction=entity.get("jurisdiction"),
            registration_status=registration.get("status"),
            entity_status=entity.get("status"),
            legal_address_country=legal_address.get("country"),
        )

    def _collect_paginated(
        self,
        path: str,
        params: dict[str, Any],
        max_pages: int,
    ) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        next_path = path
        next_params = dict(params)
        pages_seen = 0
        while next_path and pages_seen < max_pages:
            payload = self._get_json(next_path, next_params)
            data = payload.get("data", [])
            if isinstance(data, list):
                items.extend(data)
            elif data:
                items.append(data)
            next_link = payload.get("links", {}).get("next")
            next_path = next_link
            next_params = None
            pages_seen += 1
        return items

    def _get_json(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        url = path if path.startswith("http") else urljoin(f"{self.base_url}/", path.lstrip("/"))
        if params:
            url = f"{url}?{urlencode(params, doseq=True)}"
        return self._request_json(url, allow_not_found=False)

    def _get_optional_json(self, path: str) -> dict[str, Any] | None:
        url = path if path.startswith("http") else urljoin(f"{self.base_url}/", path.lstrip("/"))
        return self._request_json(url, allow_not_found=True)

    def _get_json_from_url(self, url: str) -> dict[str, Any]:
        return self._request_json(url, allow_not_found=False)

    def _request_json(self, url: str, allow_not_found: bool) -> dict[str, Any] | None:
        headers = {
            "Accept": "application/vnd.api+json",
            "User-Agent": "gleif-owner-search/0.1.0",
        }
        for attempt in range(self.retries + 1):
            request = Request(url, headers=headers)
            try:
                with urlopen(request, timeout=self.timeout, context=self.ssl_context) as response:
                    return json.loads(response.read().decode("utf-8"))
            except HTTPError as exc:
                if exc.code == 404 and allow_not_found:
                    return None
                if exc.code == 429 and attempt < self.retries:
                    retry_after = exc.headers.get("Retry-After")
                    delay = float(retry_after) if retry_after else self.backoff_seconds * (attempt + 1)
                    time.sleep(delay)
                    continue
                if 500 <= exc.code < 600 and attempt < self.retries:
                    time.sleep(self.backoff_seconds * (attempt + 1))
                    continue
                raise
            except URLError:
                if attempt < self.retries:
                    time.sleep(self.backoff_seconds * (attempt + 1))
                    continue
                raise
        raise RuntimeError(f"Failed to fetch JSON from {url}")
