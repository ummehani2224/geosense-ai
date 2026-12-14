"""Official Indian National Air Quality Index (CPCB NAQI) calculator.

Implements official CPCB (2014) pollutant-specific breakpoint tables,
averaging periods, unit normalization, and mandatory data sufficiency rules:
- Overall Indian AQI requires at least 3 valid pollutants, of which at least
  one MUST be PM2.5 or PM10.
- Overall AQI is NEVER computed from NO2 alone.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# (category_name, min_aqi, max_aqi, health_impact_summary)
CPCB_AQI_CATEGORIES: list[tuple[str, int, int, str]] = [
    ("Good", 0, 50, "Minimal health impact expected under normal exposure."),
    ("Satisfactory", 51, 100, "Minor breathing discomfort possible for unusually sensitive people."),
    ("Moderate", 101, 200, "Breathing discomfort possible for people with lung/heart disease, children, and older adults."),
    ("Poor", 201, 300, "Breathing discomfort to most people on prolonged exposure; higher risk for sensitive groups."),
    ("Very Poor", 301, 400, "Respiratory illness risk on prolonged exposure; pronounced effect on people with lung and heart disease."),
    ("Severe", 401, 500, "Health impacts even on healthy people and serious health impacts on people with existing respiratory/cardiovascular disease."),
]

# Official CPCB NAQI Breakpoints: (C_lo, C_hi, I_lo, I_hi)
# Units: ug/m3 for PM2.5, PM10, NO2, SO2, O3, NH3, Pb; mg/m3 for CO
CPCB_BREAKPOINTS: dict[str, dict[str, Any]] = {
    "PM2.5": {
        "averaging_period": "24-hour",
        "unit": "ug/m3",
        "bands": [
            (0.0, 30.0, 0.0, 50.0),
            (30.0, 60.0, 51.0, 100.0),
            (60.0, 90.0, 101.0, 200.0),
            (90.0, 120.0, 201.0, 300.0),
            (120.0, 250.0, 301.0, 400.0),
            (250.0, 500.0, 401.0, 500.0),
        ],
    },
    "PM10": {
        "averaging_period": "24-hour",
        "unit": "ug/m3",
        "bands": [
            (0.0, 50.0, 0.0, 50.0),
            (50.0, 100.0, 51.0, 100.0),
            (100.0, 250.0, 101.0, 200.0),
            (250.0, 350.0, 201.0, 300.0),
            (350.0, 430.0, 301.0, 400.0),
            (430.0, 600.0, 401.0, 500.0),
        ],
    },
    "NO2": {
        "averaging_period": "24-hour",
        "unit": "ug/m3",
        "bands": [
            (0.0, 40.0, 0.0, 50.0),
            (40.0, 80.0, 51.0, 100.0),
            (80.0, 180.0, 101.0, 200.0),
            (180.0, 280.0, 201.0, 300.0),
            (280.0, 400.0, 301.0, 400.0),
            (400.0, 800.0, 401.0, 500.0),
        ],
    },
    "O3": {
        "averaging_period": "8-hour",
        "unit": "ug/m3",
        "bands": [
            (0.0, 50.0, 0.0, 50.0),
            (50.0, 100.0, 51.0, 100.0),
            (100.0, 168.0, 101.0, 200.0),
            (168.0, 208.0, 201.0, 300.0),
            (208.0, 748.0, 301.0, 400.0),
            (748.0, 1000.0, 401.0, 500.0),
        ],
    },
    "CO": {
        "averaging_period": "8-hour",
        "unit": "mg/m3",
        "bands": [
            (0.0, 1.0, 0.0, 50.0),
            (1.0, 2.0, 51.0, 100.0),
            (2.0, 10.0, 101.0, 200.0),
            (10.0, 17.0, 201.0, 300.0),
            (17.0, 34.0, 301.0, 400.0),
            (34.0, 50.0, 401.0, 500.0),
        ],
    },
    "SO2": {
        "averaging_period": "24-hour",
        "unit": "ug/m3",
        "bands": [
            (0.0, 40.0, 0.0, 50.0),
            (40.0, 80.0, 51.0, 100.0),
            (80.0, 380.0, 101.0, 200.0),
            (380.0, 800.0, 201.0, 300.0),
            (800.0, 1600.0, 301.0, 400.0),
            (1600.0, 2100.0, 401.0, 500.0),
        ],
    },
    "NH3": {
        "averaging_period": "24-hour",
        "unit": "ug/m3",
        "bands": [
            (0.0, 200.0, 0.0, 50.0),
            (200.0, 400.0, 51.0, 100.0),
            (400.0, 800.0, 101.0, 200.0),
            (800.0, 1200.0, 201.0, 300.0),
            (1200.0, 1800.0, 301.0, 400.0),
            (1800.0, 2400.0, 401.0, 500.0),
        ],
    },
    "PB": {
        "averaging_period": "24-hour",
        "unit": "ug/m3",
        "bands": [
            (0.0, 0.5, 0.0, 50.0),
            (0.5, 1.0, 51.0, 100.0),
            (1.0, 2.0, 101.0, 200.0),
            (2.0, 3.0, 201.0, 300.0),
            (3.0, 3.5, 301.0, 400.0),
            (3.5, 5.0, 401.0, 500.0),
        ],
    },
}

POLLUTANT_ALIASES = {
    "PM25": "PM2.5",
    "PM2_5": "PM2.5",
    "PM2.5": "PM2.5",
    "PM10": "PM10",
    "NO2": "NO2",
    "SO2": "SO2",
    "CO": "CO",
    "O3": "O3",
    "NH3": "NH3",
    "PB": "PB",
}


def canonical_pollutant(code: str) -> str:
    cleaned = code.strip().upper().replace("₂", "2").replace("₃", "3")
    return POLLUTANT_ALIASES.get(cleaned, cleaned)


def classify_aqi_category(aqi_value: float | None) -> tuple[str | None, str]:
    if aqi_value is None:
        return None, "Overall AQI unavailable due to insufficient pollutant coverage."
    val = max(0.0, float(aqi_value))
    for name, lo, hi, desc in CPCB_AQI_CATEGORIES:
        if lo <= val <= hi:
            return name, desc
    return "Severe", CPCB_AQI_CATEGORIES[-1][3]


def _normalize_for_cpcb(pollutant: str, concentration: float, unit: str | None) -> float:
    p = canonical_pollutant(pollutant)
    u = (unit or "ug/m3").strip().lower().replace("µ", "u").replace("μ", "u")
    val = float(concentration)
    if p == "CO":
        # CPCB CO breakpoints are in mg/m3; convert if provided in ug/m3
        if u in {"ug/m3", "ug/m^3", "ug m-3"}:
            return val / 1000.0
        return val
    # All other CPCB pollutants use ug/m3
    if u in {"mg/m3", "mg/m^3"}:
        return val * 1000.0
    if u == "ppb" and p == "NO2":
        return val * 1.88
    return val


def compute_pollutant_sub_index(
    pollutant: str,
    concentration: float,
    unit: str | None = None,
) -> dict[str, Any]:
    """Compute official CPCB sub-index for a single pollutant."""
    p = canonical_pollutant(pollutant)
    spec = CPCB_BREAKPOINTS.get(p)
    if spec is None:
        raise ValueError(f"Unsupported CPCB AQI pollutant '{pollutant}'.")

    c_norm = max(0.0, _normalize_for_cpcb(p, concentration, unit))
    bands = spec["bands"]
    sub_index = 500.0
    for c_lo, c_hi, i_lo, i_hi in bands:
        if c_norm <= c_hi:
            if c_hi == c_lo:
                sub_index = i_hi
            else:
                sub_index = ((i_hi - i_lo) / (c_hi - c_lo)) * (c_norm - c_lo) + i_lo
            break
    else:
        # Beyond top breakpoint, cap conservatively at 500 per official NAQI reporting range (0-500)
        sub_index = 500.0

    sub_index_rounded = round(float(max(0.0, min(500.0, sub_index))), 1)
    cat, impact = classify_aqi_category(sub_index_rounded)
    return {
        "pollutant": p,
        "concentration_normalized": round(c_norm, 3),
        "cpcb_unit": spec["unit"],
        "averaging_period": spec["averaging_period"],
        "sub_index": sub_index_rounded,
        "sub_index_category": cat,
        "health_impact": impact,
    }


@dataclass
class CPCB_AQIResult:
    aqi_available: bool
    overall_aqi: float | None
    category: str | None
    health_impact: str
    dominant_pollutant: str | None
    sub_indices: dict[str, dict[str, Any]]
    available_pollutants: list[str]
    insufficiency_reason: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "aqi_available": self.aqi_available,
            "overall_aqi": self.overall_aqi,
            "category": self.category,
            "health_impact": self.health_impact,
            "dominant_pollutant": self.dominant_pollutant,
            "sub_indices": self.sub_indices,
            "available_pollutants": self.available_pollutants,
            "insufficiency_reason": self.insufficiency_reason,
            "standard": "CPCB National Air Quality Index (NAQI, 2014)",
            "sufficiency_rule": "Minimum 3 valid pollutants required, including at least PM2.5 or PM10.",
        }


def calculate_indian_aqi(
    pollutant_concentrations: dict[str, float],
    units: dict[str, str] | None = None,
) -> CPCB_AQIResult:
    """Calculate official Indian AQI enforcing CPCB data sufficiency rules.

    Never computes overall AQI from NO2 alone or fewer than 3 pollutants.
    """
    units = units or {}
    sub_indices: dict[str, dict[str, Any]] = {}

    for raw_code, raw_val in pollutant_concentrations.items():
        if raw_val is None:
            continue
        code = canonical_pollutant(raw_code)
        if code not in CPCB_BREAKPOINTS:
            continue
        try:
            val = float(raw_val)
        except (TypeError, ValueError):
            continue
        if val < 0:
            continue
        sub_indices[code] = compute_pollutant_sub_index(code, val, units.get(raw_code) or units.get(code))

    available = sorted(sub_indices.keys())
    has_pm = ("PM2.5" in sub_indices) or ("PM10" in sub_indices)

    if len(sub_indices) < 3 or not has_pm:
        reasons: list[str] = []
        if len(sub_indices) < 3:
            reasons.append(
                f"only {len(sub_indices)} valid pollutant(s) available ({', '.join(available) or 'none'}); CPCB NAQI requires at least 3"
            )
        if not has_pm:
            reasons.append("neither PM2.5 nor PM10 is available (at least one particulate matter pollutant is mandatory)")
        reason_text = (
            "Overall Indian AQI cannot be computed under official CPCB NAQI rules because "
            + " and ".join(reasons)
            + ". Individual pollutant sub-indices and concentrations are shown instead."
        )
        return CPCB_AQIResult(
            aqi_available=False,
            overall_aqi=None,
            category=None,
            health_impact=reason_text,
            dominant_pollutant=None,
            sub_indices=sub_indices,
            available_pollutants=available,
            insufficiency_reason=reason_text,
        )

    dominant = max(sub_indices.keys(), key=lambda p: sub_indices[p]["sub_index"])
    overall = round(float(sub_indices[dominant]["sub_index"]), 1)
    cat, impact = classify_aqi_category(overall)
    return CPCB_AQIResult(
        aqi_available=True,
        overall_aqi=overall,
        category=cat,
        health_impact=impact,
        dominant_pollutant=dominant,
        sub_indices=sub_indices,
        available_pollutants=available,
        insufficiency_reason=None,
    )


def general_precaution_for_category(category: str | None, pollutant: str | None = None) -> str:
    """Brief non-medical informational guidance mapped to official CPCB AQI categories."""
    if not category:
        p = pollutant or "air pollution"
        return f"Overall AQI unavailable; monitor individual {p} concentration forecasts and local CPCB advisories."
    mapping = {
        "Good": "Air quality is generally favorable for routine outdoor activities.",
        "Satisfactory": "Acceptable air quality; unusually sensitive individuals may monitor symptoms during heavy outdoor exertion.",
        "Moderate": "Sensitive groups (children, older adults, individuals with respiratory/heart conditions) should consider moderating prolonged outdoor exertion.",
        "Poor": "Consider reducing prolonged or strenuous outdoor exertion, especially near heavy traffic; keep indoor air well-filtered.",
        "Very Poor": "Limit outdoor exercise and prolonged outdoor exposure; consider rescheduling vigorous outdoor activities indoors and using a well-fitting N95/FFP2 respirator outdoors.",
        "Severe": "Avoid outdoor physical exertion where possible; stay indoors with clean filtered air and consult urgent medical care if severe breathing difficulty or chest pain occurs.",
    }
    return mapping.get(category, mapping["Moderate"])
