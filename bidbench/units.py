"""Parses engineering values (480 V, 65 kA, 3000 A, NEMA 1, 60 Hz, UL 891...) so values from different documents can be compared."""
from __future__ import annotations

import re
from dataclasses import dataclass

# unit token -> (canonical unit, multiplier)
UNITS = {
    "v": ("V", 1), "volt": ("V", 1), "volts": ("V", 1), "kv": ("V", 1000),
    "a": ("A", 1), "amp": ("A", 1), "amps": ("A", 1), "ampere": ("A", 1), "amperes": ("A", 1),
    "ka": ("kA", 1), "kaic": ("kA", 1), "ka rms": ("kA", 1), "ka sym": ("kA", 1),
    "hz": ("Hz", 1), "kva": ("kVA", 1), "mva": ("kVA", 1000), "kw": ("kW", 1), "tons": ("ton", 1), "ton": ("ton", 1),
    "w": ("W", 1), "%": ("%", 1), "mm": ("mm", 1), "in": ("in", 1), "inches": ("in", 1), "db": ("dB", 1), "dba": ("dB", 1),
    "weeks": ("week", 1), "week": ("week", 1), "wks": ("week", 1), "days": ("day", 1), "day": ("day", 1), "hours": ("hour", 1), "hour": ("hour", 1), "hrs": ("hour", 1),
    "years": ("month", 12), "year": ("month", 12), "months": ("month", 1), "month": ("month", 1),
    "°c": ("C", 1), "°f": ("F", 1), "gpm": ("gpm", 1), "kw/ton": ("kW/ton", 1),
}

NUM = r"(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)"
QTY_RE = re.compile(
    r"(?<![A-Za-z]-)(?<![A-Za-z0-9.])" + NUM + r"\s*(kw/ton|ka rms|ka sym|kaic|ka|kva|mva|kv|kw|volts?|v|amperes?|amps?|a|hz|tons?|w|%|mm|inches|in|dba|db"
    r"|weeks?|wks|days?|hours?|hrs|years?|months?|°c|°f|gpm)(?![A-Za-z0-9])", re.I)
WYE_RE = re.compile(r"(\d{3})\s*Y\s*/\s*(\d{3})\s*V", re.I)


@dataclass
class Qty:
    value: float
    unit: str
    text: str


def parse_quantities(s: str) -> list[Qty]:
    s = WYE_RE.sub(lambda m: f"{m.group(1)} V {m.group(2)} V", s)   # 480Y/277 V -> 480 V and 277 V
    out = []
    for m in QTY_RE.finditer(s):
        num = float(m.group(1).replace(",", ""))
        unit, mult = UNITS[m.group(2).lower()]
        out.append(Qty(num * mult, unit, m.group(0)))
    return out


def first_qty(s: str, unit: str | None = None) -> Qty | None:
    for q in parse_quantities(s):
        if unit is None or q.unit == unit:
            return q
    return None


NEMA_RE = re.compile(r"\bNEMA\s*(?:type\s*)?(\d{1,2}[A-Z]?)\b", re.I)
STD_RE = re.compile(r"\b(UL\s?\d{2,4}[A-Z]?|ANSI\s?C?\d{2}(?:\.\d+)*|IEEE\s?C?\d{2,4}(?:\.\d+)*|NFPA\s?\d{2,3}"
                    r"|IEC\s?\d{4,5}(?:-\d+)*|AHRI\s?\d{3,4}|ASHRAE\s?\d{2,3}(?:\.\d+)?|NETA\s?ATS)\b", re.I)


def norm_std(s: str) -> str:
    return re.sub(r"\s+", "", s.upper())


def standards(s: str) -> set[str]:
    return {norm_std(m) for m in STD_RE.findall(s)}


def nema(s: str) -> str | None:
    m = NEMA_RE.search(s)
    return m.group(1).upper() if m else None


MONEY_RE = re.compile(r"(?:USD|US\$|\$|INR|Rs\.?|₹)\s?(\d{1,3}(?:,\d{3})+(?:\.\d{2})?|\d+(?:\.\d{2})?)")


def money(s: str) -> float | None:
    m = MONEY_RE.search(s)
    return float(m.group(1).replace(",", "")) if m else None
