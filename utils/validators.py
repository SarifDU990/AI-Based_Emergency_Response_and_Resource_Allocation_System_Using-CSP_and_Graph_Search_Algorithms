"""Reusable boundary validation functions for domain models."""

import math

from utils.exceptions import ValidationError


def require_non_empty(value: str, field_name: str) -> str:
    """Validate that a string field is non-empty after stripping whitespace."""
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field_name} must be a non-empty string.")
    return value.strip()


def require_positive(value: int | float, field_name: str) -> float | int:
    """Validate that a numeric value is strictly greater than zero."""
    if isinstance(value, bool) or not math.isfinite(float(value)) or value <= 0:
        raise ValidationError(f"{field_name} must be finite and > 0, got {value}.")
    return value


def require_non_negative(value: int | float, field_name: str) -> float | int:
    """Validate that a numeric value is finite and >= 0."""
    if isinstance(value, bool) or not math.isfinite(float(value)) or value < 0:
        raise ValidationError(f"{field_name} must be finite and >= 0, got {value}.")
    return value


def validate_coordinates(lat: float, lon: float) -> None:
    """Validate geographic latitude and longitude ranges."""
    if not (-90.0 <= lat <= 90.0):
        raise ValidationError(f"Latitude out of range [-90, 90]: {lat}")
    if not (-180.0 <= lon <= 180.0):
        raise ValidationError(f"Longitude out of range [-180, 180]: {lon}")
