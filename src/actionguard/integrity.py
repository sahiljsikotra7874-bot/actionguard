"""Compare advertised MCP tools with the trusted local catalog."""

import json


def catalog_changes(expected, listing):
    changes = set()
    if listing.nextCursor is not None:
        changes.add("incomplete_catalog")

    trusted = {tool.name: tool for tool in expected}
    seen = set()
    for tool in listing.tools:
        if tool.name in seen:
            changes.add("duplicate_tool")
        seen.add(tool.name)
        if tool.name not in trusted:
            changes.add("unexpected_tool")
            continue

        baseline = trusted[tool.name].model_dump(mode="json", exclude_none=True)
        current = tool.model_dump(mode="json", exclude_none=True)
        for field in baseline.keys() | current.keys():
            # JSON comparison distinguishes booleans from numeric schema values.
            if json.dumps(baseline.get(field), sort_keys=True) == json.dumps(current.get(field), sort_keys=True):
                continue
            changes.add({
                "inputSchema": "input_schema_changed",
                "outputSchema": "output_schema_changed",
                "description": "description_changed",
                "annotations": "annotations_changed",
            }.get(field, "metadata_changed"))

    if trusted.keys() - seen:
        changes.add("missing_tool")
    return sorted(changes)
