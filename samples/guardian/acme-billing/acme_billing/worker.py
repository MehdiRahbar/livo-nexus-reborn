"""Synthetic invoicing worker (demo only)."""
from .settings import CURRENCY


def total(lines):
    return sum(int(x["amount_cents"]) for x in lines), CURRENCY
