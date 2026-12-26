"""Turn one UDP packet into a reading. Edit this file for other formats."""

from __future__ import annotations

import json
import math
import re
from typing import NamedTuple

TEMPERATURE = "temperature"
HUMIDITY = "humidity"
HEAT_INDEX = "heat_index"
GAS = "gas"

# JSON names for each value
JSON_NAMES = {
    TEMPERATURE: ("temp", "temperature", "t"),
    HUMIDITY: ("humidity", "hum", "h"),
    HEAT_INDEX: ("heat_index", "hindex"),
    GAS: ("gas", "gas_ppm"),
}

# Prefixes of single-value packets, such as TempSchlaf:21.50
PREFIXES = {
    "Temp": TEMPERATURE,
    "Humi": HUMIDITY,
    "HIndex": HEAT_INDEX,
    "Gas": GAS,
}
SINGLE_VALUE = re.compile(rf"({'|'.join(PREFIXES)})([^:]+):([^:]+)")

LIMITS = {TEMPERATURE: (-60, 125), HUMIDITY: (0, 100), GAS: (0, 1_000_000)}


class Reading(NamedTuple):
    """The values in one packet from a sensor."""

    sensor_id: str
    values: dict[str, float]


def parse_packet(data: bytes) -> Reading:
    """Accept any of these, and raise ValueError for anything else.

    TempSchlaf:21.50 (also Humi..., HIndex... and Gas...)
    {"id":"abc","temp":21.5,"humidity":48}
    abc,21.5,48
    """
    text = data.decode("utf-8").replace("\0", "").strip()
    if text.startswith("{"):
        obj = json.loads(text)
        raw_id = next(
            (obj[k] for k in ("id", "sensor_id", "uid") if obj.get(k) is not None), ""
        )
        raw = {
            key: next(obj[n] for n in names if obj.get(n) is not None)
            for key, names in JSON_NAMES.items()
            if any(obj.get(n) is not None for n in names)
        }
    elif match := SINGLE_VALUE.fullmatch(text):
        prefix, raw_id, value = match.groups()
        raw = {PREFIXES[prefix]: value}
    else:
        parts = text.replace(";", ",").split(",")
        if len(parts) != 3:
            raise ValueError("unknown packet format")
        raw_id = parts[0]
        raw = {TEMPERATURE: parts[1], HUMIDITY: parts[2]}

    sensor_id = str(raw_id).strip()
    if not 0 < len(sensor_id) <= 64:
        raise ValueError("missing or too long id")
    if not raw:
        raise ValueError("no values")
    return Reading(sensor_id, {key: _number(key, val) for key, val in raw.items()})


def _number(key: str, raw: object) -> float:
    try:
        value = float(raw)
    except TypeError as err:
        raise ValueError(f"{key} is not a number") from err
    low, high = LIMITS.get(key, (-math.inf, math.inf))
    if not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"{key} out of range")
    return value
