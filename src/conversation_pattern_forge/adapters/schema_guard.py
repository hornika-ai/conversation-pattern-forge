"""Offline structural guards for project-owned JSON Schemas.

The validator implements the JSON Schema keywords used by this repository. It
is deliberately dependency-free and is not advertised as a general-purpose
JSON Schema implementation.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

REQUIRED_METADATA_FIELDS = frozenset({"pack_schema", "pack_id", "conversation_count", "message_count"})


def missing_metadata_fields(metadata: dict[str, object]) -> set[str]:
    return REQUIRED_METADATA_FIELDS.difference(metadata)


class ProjectSchemaValidationError(ValueError):
    """Raised when a representative object violates a project-owned schema."""


TYPE_CHECKS = {
    "object": lambda value: isinstance(value, dict),
    "array": lambda value: isinstance(value, list),
    "string": lambda value: isinstance(value, str),
    "integer": lambda value: isinstance(value, int) and not isinstance(value, bool),
    "number": lambda value: isinstance(value, (int, float)) and not isinstance(value, bool),
    "boolean": lambda value: isinstance(value, bool),
    "null": lambda value: value is None,
}


def _matches(value: Any, schema: dict[str, Any]) -> bool:
    try:
        validate_project_schema(value, schema)
    except ProjectSchemaValidationError:
        return False
    return True


def validate_project_schema(value: Any, schema: dict[str, Any], path: str = "$") -> None:
    """Validate the schema subset exercised by every contract in ``schemas/``."""
    declared_type = schema.get("type")
    if declared_type is not None:
        choices = [declared_type] if isinstance(declared_type, str) else declared_type
        if not any(TYPE_CHECKS[choice](value) for choice in choices):
            raise ProjectSchemaValidationError(f"{path}: expected type {choices}")
    if "const" in schema and value != schema["const"]:
        raise ProjectSchemaValidationError(f"{path}: value does not match const")
    if "enum" in schema and value not in schema["enum"]:
        raise ProjectSchemaValidationError(f"{path}: value is not in enum")
    if "not" in schema and _matches(value, schema["not"]):
        raise ProjectSchemaValidationError(f"{path}: forbidden by not")
    for subschema in schema.get("allOf", []):
        validate_project_schema(value, subschema, path)
    if "if" in schema and _matches(value, schema["if"]):
        validate_project_schema(value, schema.get("then", {}), path)

    if isinstance(value, dict):
        missing = set(schema.get("required", [])) - set(value)
        if missing:
            raise ProjectSchemaValidationError(f"{path}: missing required keys {sorted(missing)}")
        properties = schema.get("properties", {})
        for key, item in value.items():
            if key in properties:
                validate_project_schema(item, properties[key], f"{path}.{key}")
            elif schema.get("additionalProperties") is False:
                raise ProjectSchemaValidationError(f"{path}: unexpected key {key}")
            elif isinstance(schema.get("additionalProperties"), dict):
                validate_project_schema(item, schema["additionalProperties"], f"{path}.{key}")
        if len(value) < schema.get("minProperties", 0):
            raise ProjectSchemaValidationError(f"{path}: too few properties")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            raise ProjectSchemaValidationError(f"{path}: too few items")
        if schema.get("uniqueItems") and len({repr(item) for item in value}) != len(value):
            raise ProjectSchemaValidationError(f"{path}: duplicate array items")
        if "items" in schema:
            for position, item in enumerate(value):
                validate_project_schema(item, schema["items"], f"{path}[{position}]")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            raise ProjectSchemaValidationError(f"{path}: string is too short")
        if "pattern" in schema and re.search(schema["pattern"], value) is None:
            raise ProjectSchemaValidationError(f"{path}: string does not match pattern")
        if schema.get("format") == "date-time":
            try:
                datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError as error:
                raise ProjectSchemaValidationError(f"{path}: invalid date-time") from error
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if value < schema.get("minimum", value):
            raise ProjectSchemaValidationError(f"{path}: value is below minimum")
