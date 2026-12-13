"""Air quality assessment.

Every pollutant maps to one of four levels; the room's level is the worst
one. Thresholds:

* CO₂ (ppm): 1000 = Pettenkofer limit, 1400 = upper bound of EN 16798
  category III, 2000 = "unacceptable" in the German UBA guideline.
* PM2.5 (µg/m³): WHO 2021 24-h guideline 15, interim targets 25 / 50.
* VOC: Dyson's index 0–10 (other sensors: configure thresholds later).
* Radon (Bq/m³): Austrian reference level 300 (Radonschutzverordnung);
  100 is the WHO recommendation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum


class AirQualityLevel(IntEnum):
    """Ordered so that ``max()`` gives the worst level."""

    GOOD = 0
    MODERATE = 1
    POOR = 2
    CRITICAL = 3

    @property
    def key(self) -> str:
        return self.name.lower()


@dataclass(slots=True, frozen=True)
class Thresholds:
    """Upper bounds of GOOD, MODERATE and POOR; above the last is CRITICAL."""

    good: float
    moderate: float
    poor: float

    def level(self, value: float) -> AirQualityLevel:
        if value <= self.good:
            return AirQualityLevel.GOOD
        if value <= self.moderate:
            return AirQualityLevel.MODERATE
        if value <= self.poor:
            return AirQualityLevel.POOR
        return AirQualityLevel.CRITICAL


CO2 = Thresholds(good=800, moderate=1000, poor=1400)
PM25 = Thresholds(good=15, moderate=25, poor=50)
VOC_DYSON_INDEX = Thresholds(good=3, moderate=6, poor=8)
RADON = Thresholds(good=100, moderate=200, poor=300)


@dataclass(slots=True)
class AirQualityResult:
    level: AirQualityLevel
    by_pollutant: dict[str, AirQualityLevel] = field(default_factory=dict)

    @property
    def worst_pollutants(self) -> list[str]:
        return [name for name, lvl in self.by_pollutant.items() if lvl == self.level]


def assess(
    co2: float | None = None,
    pm25: float | None = None,
    voc: float | None = None,
    radon: float | None = None,
) -> AirQualityResult | None:
    """Assess the room; None when no pollutant is measured."""
    levels: dict[str, AirQualityLevel] = {}
    if co2 is not None:
        levels["co2"] = CO2.level(co2)
    if pm25 is not None:
        levels["pm25"] = PM25.level(pm25)
    if voc is not None:
        levels["voc"] = VOC_DYSON_INDEX.level(voc)
    if radon is not None:
        levels["radon"] = RADON.level(radon)
    if not levels:
        return None
    return AirQualityResult(level=max(levels.values()), by_pollutant=levels)


# Pollutants that fresh air removes. PM2.5 is better handled by a purifier
# when the outside air is dusty, so it does not trigger a ventilation hint.
VENTILATION_POLLUTANTS = frozenset({"co2", "voc", "radon"})


def ventilation_recommended(
    result: AirQualityResult | None,
    *,
    window_open: bool,
    outdoor_pm25: float | None = None,
) -> bool:
    """True when opening a window would help and is not already happening."""
    if result is None or window_open:
        return False
    if outdoor_pm25 is not None and PM25.level(outdoor_pm25) >= AirQualityLevel.POOR:
        return False
    return any(
        result.by_pollutant.get(name, AirQualityLevel.GOOD) >= AirQualityLevel.POOR
        for name in VENTILATION_POLLUTANTS
    )
