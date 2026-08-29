"""Small display-formatting helpers for Streamlit pages."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation


def format_money(value: object, *, currency: str | None = "VND") -> str:
    """Format money for Vietnamese business tables."""

    if value is None:
        return ""
    try:
        amount = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError):
        return str(value)

    suffix = " ₫" if (currency or "VND").upper() == "VND" else f" {currency}"
    if amount == amount.to_integral_value():
        formatted = f"{amount:,.0f}"
    else:
        formatted = f"{amount:,.2f}".rstrip("0").rstrip(".")
    return formatted.replace(",", ".") + suffix


def format_number(value: object) -> str:
    """Format plain counts or non-currency numeric values with Vietnamese grouping."""

    if value is None:
        return ""
    try:
        number = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError):
        return str(value)
    if number == number.to_integral_value():
        return f"{number:,.0f}".replace(",", ".")
    return f"{number:,.2f}".rstrip("0").rstrip(".").replace(",", ".")
