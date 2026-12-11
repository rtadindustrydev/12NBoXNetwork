from __future__ import annotations

import math
from typing import Any


def validate_schema_definition(schema: dict[str, Any]) -> None:
    if not isinstance(schema, dict):
        raise ValueError("JSON schema must be an object")
    supported = {
        "type", "required", "additionalProperties", "properties", "items",
        "const", "enum", "minLength", "maxLength", "minItems", "maxItems",
        "minimum", "maximum",
    }
    unsupported = set(schema) - supported
    if unsupported:
        raise ValueError(f"unsupported schema keywords: {sorted(unsupported)}")
    if schema.get("type") not in {
        None, "object", "array", "string", "number", "integer", "boolean", "null"
    }:
        raise ValueError(f"unsupported schema type: {schema.get('type')}")
    if "enum" in schema and not isinstance(schema["enum"], list):
        raise ValueError("schema enum must be a list")
    if "additionalProperties" in schema and not (
        isinstance(schema["additionalProperties"], bool)
        or isinstance(schema["additionalProperties"], dict)
    ):
        raise ValueError("additionalProperties must be a boolean or schema")
    for key in ("minLength", "maxLength", "minItems", "maxItems"):
        if key in schema and (
            isinstance(schema[key], bool)
            or not isinstance(schema[key], int)
            or schema[key] < 0
        ):
            raise ValueError(f"schema {key} must be a non-negative integer")
    for key in ("minimum", "maximum"):
        if key in schema and (
            isinstance(schema[key], bool)
            or not isinstance(schema[key], (int, float))
            or not math.isfinite(schema[key])
        ):
            raise ValueError(f"schema {key} must be a finite number")
    for minimum, maximum in (("minLength", "maxLength"), ("minItems", "maxItems")):
        if minimum in schema and maximum in schema and schema[minimum] > schema[maximum]:
            raise ValueError(f"schema {minimum} exceeds {maximum}")
    if "minimum" in schema and "maximum" in schema and schema["minimum"] > schema["maximum"]:
        raise ValueError("schema minimum exceeds maximum")
    if "required" in schema and (
        not isinstance(schema["required"], list)
        or any(not isinstance(key, str) for key in schema["required"])
    ):
        raise ValueError("schema required must be a list of strings")
    if "properties" in schema:
        if not isinstance(schema["properties"], dict) or any(
            not isinstance(key, str) for key in schema["properties"]
        ):
            raise ValueError("schema properties must be an object")
        for child in schema["properties"].values():
            validate_schema_definition(child)
    if isinstance(schema.get("additionalProperties"), dict):
        validate_schema_definition(schema["additionalProperties"])
    if "items" in schema:
        validate_schema_definition(schema["items"])


def validate_schema(instance: Any, schema: dict[str, Any], *, path: str = "$") -> None:
    validate_schema_definition(schema)
    expected = schema.get("type")
    if expected is not None:
        matches = {
            "object": lambda value: isinstance(value, dict),
            "array": lambda value: isinstance(value, list),
            "string": lambda value: isinstance(value, str),
            "number": lambda value: isinstance(value, (int, float)) and not isinstance(value, bool),
            "integer": lambda value: isinstance(value, int) and not isinstance(value, bool),
            "boolean": lambda value: isinstance(value, bool),
            "null": lambda value: value is None,
        }
        if expected not in matches:
            raise ValueError(f"unsupported schema type: {expected}")
        if not matches[expected](instance):
            raise ValueError(f"{path} must be of type {expected}")
    if "const" in schema and instance != schema["const"]:
        raise ValueError(f"{path} does not match const")
    if "enum" in schema and instance not in schema["enum"]:
        raise ValueError(f"{path} is not an allowed enum value")
    if isinstance(instance, dict):
        properties = schema.get("properties", {})
        required = schema.get("required", [])
        if not isinstance(properties, dict) or not isinstance(required, list):
            raise ValueError(f"invalid object schema at {path}")
        missing = set(required) - instance.keys()
        if missing:
            raise ValueError(f"{path} is missing required fields: {sorted(missing)}")
        for key, value in instance.items():
            if key in properties:
                validate_schema(value, properties[key], path=f"{path}.{key}")
            elif schema.get("additionalProperties", True) is False:
                raise ValueError(f"{path}.{key} is not allowed")
            elif isinstance(schema.get("additionalProperties"), dict):
                validate_schema(value, schema["additionalProperties"], path=f"{path}.{key}")
    if isinstance(instance, list):
        if len(instance) < schema.get("minItems", 0):
            raise ValueError(f"{path} has too few items")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            raise ValueError(f"{path} has too many items")
        if "items" in schema:
            for index, item in enumerate(instance):
                validate_schema(item, schema["items"], path=f"{path}[{index}]")
    if isinstance(instance, str):
        if len(instance) < schema.get("minLength", 0):
            raise ValueError(f"{path} is too short")
        if "maxLength" in schema and len(instance) > schema["maxLength"]:
            raise ValueError(f"{path} is too long")
    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if not math.isfinite(instance):
            raise ValueError(f"{path} must be finite")
        if "minimum" in schema and instance < schema["minimum"]:
            raise ValueError(f"{path} is below minimum")
        if "maximum" in schema and instance > schema["maximum"]:
            raise ValueError(f"{path} is above maximum")
