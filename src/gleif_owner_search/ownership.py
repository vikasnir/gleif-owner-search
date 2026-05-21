from __future__ import annotations

from typing import Any

from gleif_owner_search.client import GLEIFClient
from gleif_owner_search.models import CompanyOwnershipResult, OwnershipNode


def build_company_ownership_result(
    client: GLEIFClient,
    input_company_name: str,
    match,
    max_depth: int | None = None,
    max_children_per_node: int | None = None,
    max_nodes: int | None = None,
    local_id: str | None = None,
    extra_fields: dict[str, Any] | None = None,
) -> CompanyOwnershipResult:
    if not match.matched:
        return CompanyOwnershipResult(
            input_company_name=input_company_name,
            match=match,
            matched_entity=None,
            parent_chain={"direct_parent": None, "ultimate_parent": None},
            reporting_exceptions={"direct_parent": None, "ultimate_parent": None},
            ultimate_owner_tree=None,
            local_id=local_id,
            extra_fields=extra_fields or {},
        )

    matched_record = client.get_lei_record(match.matched.entity.lei)
    matched_entity = client.summarize_entity(matched_record)

    direct_parent_record = client.get_parent_record(matched_entity.lei, "direct-parent")
    ultimate_parent_record = client.get_parent_record(matched_entity.lei, "ultimate-parent")
    direct_parent = client.summarize_entity(direct_parent_record) if direct_parent_record else None
    ultimate_parent = client.summarize_entity(ultimate_parent_record) if ultimate_parent_record else None

    direct_exception = client.get_reporting_exception(matched_entity.lei, "direct-parent")
    ultimate_exception = client.get_reporting_exception(matched_entity.lei, "ultimate-parent")

    root_lei = ultimate_parent.lei if ultimate_parent else matched_entity.lei
    traversal_state = {"node_count": 0, "max_nodes": max_nodes}
    tree = _build_tree(
        client,
        root_lei,
        relationship_to_parent=None,
        visited=set(),
        depth=0,
        max_depth=max_depth,
        max_children_per_node=max_children_per_node,
        traversal_state=traversal_state,
    )

    return CompanyOwnershipResult(
        input_company_name=input_company_name,
        match=match,
        matched_entity=matched_entity,
        parent_chain={
            "direct_parent": direct_parent,
            "ultimate_parent": ultimate_parent,
        },
        reporting_exceptions={
            "direct_parent": direct_exception,
            "ultimate_parent": ultimate_exception,
        },
        ultimate_owner_tree=tree,
        local_id=local_id,
        extra_fields=extra_fields or {},
    )


def _build_tree(
    client: GLEIFClient,
    lei: str,
    relationship_to_parent: str | None,
    visited: set[str],
    depth: int,
    max_depth: int | None,
    max_children_per_node: int | None,
    traversal_state: dict[str, int | None],
) -> OwnershipNode:
    traversal_state["node_count"] = int(traversal_state.get("node_count", 0)) + 1
    if lei in visited:
        cycle_record = client.get_lei_record(lei)
        return OwnershipNode(
            entity=client.summarize_entity(cycle_record),
            relationship_to_parent=relationship_to_parent,
            children=[],
            traversal_cutoff_reason="cycle_detected",
        )

    visited.add(lei)
    record = client.get_lei_record(lei)
    entity = client.summarize_entity(record)
    if max_depth is not None and depth >= max_depth:
        return OwnershipNode(
            entity=entity,
            relationship_to_parent=relationship_to_parent,
            children=[],
            traversal_cutoff_reason="max_depth",
        )

    children: list[OwnershipNode] = []
    cutoff_reason: str | None = None
    child_records = client.get_children(lei)
    if max_children_per_node is not None and len(child_records) > max_children_per_node:
        child_records = child_records[:max_children_per_node]
        cutoff_reason = "max_children_per_node"

    for child in child_records:
        if traversal_state.get("max_nodes") is not None and int(traversal_state["node_count"]) >= int(traversal_state["max_nodes"]):
            cutoff_reason = cutoff_reason or "max_nodes"
            break
        child_lei = child.get("attributes", {}).get("lei", child.get("id"))
        if not child_lei:
            continue
        children.append(
            _build_tree(
                client,
                child_lei,
                relationship_to_parent="owned_by_parent",
                visited=visited,
                depth=depth + 1,
                max_depth=max_depth,
                max_children_per_node=max_children_per_node,
                traversal_state=traversal_state,
            )
        )
    return OwnershipNode(
        entity=entity,
        relationship_to_parent=relationship_to_parent,
        children=children,
        traversal_cutoff_reason=cutoff_reason,
    )
