"""Psychrometric helpers: dew point, absolute humidity, mould risk.

Uses the Magnus formula with the coefficients recommended by Alduchov and
Eskridge (1996); accurate to well under 0.1 K between -40 and +50 °C, which
covers every room and every Austrian winter.
"""

from __future__ import annotations

import math

_A = 17.625
_B = 243.04  # °C
_E0 = 6.1094  # hPa
_R_WATER = 461.5  # J/(kg K), specific gas constant of water vapour

# Temperature factor of the inner wall surface (DIN 4108-2 minimum for
# building parts in existing stock). The surface sits at
#   T_si = T_out + f_Rsi * (T_in - T_out)
DEFAULT_F_RSI = 0.7

# Mould can germinate when the relative humidity at the surface stays
# above ~80 % for several days (DIN 4108 / ISO 13788).
MOULD_SURFACE_RH_LIMIT = 80.0


def saturation_vapour_pressure(temp_c: float) -> float:
    """Saturation vapour pressure over water in hPa."""
    return _E0 * math.exp(_A * temp_c / (_B + temp_c))


def dew_point(temp_c: float, rel_humidity: float) -> float:
    """Dew point in °C from air temperature (°C) and relative humidity (%)."""
    rh = min(max(rel_humidity, 0.1), 100.0)
    gamma = math.log(rh / 100.0) + _A * temp_c / (_B + temp_c)
    return _B * gamma / (_A - gamma)


def absolute_humidity(temp_c: float, rel_humidity: float) -> float:
    """Absolute humidity (water vapour density) in g/m³."""
    vapour_pressure_pa = saturation_vapour_pressure(temp_c) * rel_humidity  # hPa*% = Pa
    return vapour_pressure_pa / (_R_WATER * (temp_c + 273.15)) * 1000.0


def relative_humidity_at(temp_c: float, abs_humidity: float) -> float:
    """Relative humidity (%) that air with ``abs_humidity`` g/m³ has at ``temp_c``."""
    vapour_pressure_pa = abs_humidity / 1000.0 * _R_WATER * (temp_c + 273.15)
    return vapour_pressure_pa / saturation_vapour_pressure(temp_c)


def surface_temperature(temp_in: float, temp_out: float, f_rsi: float = DEFAULT_F_RSI) -> float:
    """Estimated inner surface temperature of an outer wall (°C)."""
    return temp_out + f_rsi * (temp_in - temp_out)


def surface_relative_humidity(
    temp_in: float,
    rel_humidity_in: float,
    temp_out: float,
    f_rsi: float = DEFAULT_F_RSI,
) -> float:
    """Relative humidity right at the coldest outer wall surface (%), capped at 100."""
    t_si = surface_temperature(temp_in, temp_out, f_rsi)
    rh = relative_humidity_at(t_si, absolute_humidity(temp_in, rel_humidity_in))
    return min(rh, 100.0)


def max_room_humidity(
    temp_in: float,
    temp_out: float,
    surface_rh_limit: float = 75.0,
    f_rsi: float = DEFAULT_F_RSI,
) -> float:
    """Highest room humidity (%) that keeps the coldest wall below ``surface_rh_limit``."""
    t_si = surface_temperature(temp_in, temp_out, f_rsi)
    limit_vapour_pa = saturation_vapour_pressure(t_si) * surface_rh_limit
    limit_abs = limit_vapour_pa / (_R_WATER * (t_si + 273.15)) * 1000.0
    return min(relative_humidity_at(temp_in, limit_abs), 100.0)
