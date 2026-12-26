"""Turn one UDP packet into a reading. Edit this file for other formats."""

from __future__ import annotations

import json
from typing import NamedTuple


class Reading(NamedTuple):
    """One packet from a sensor."""

    sensor_id: str
    temperature: float
    humidity: float


def _first(data: dict, *names: str):
    for name in names:
        if data.get(name) is not None:
            return data[name]
    raise ValueError(f"missing {names[0]}")


def parse_packet(data: bytes) -> Reading:
    """Accept {"id":"abc","temp":21.5,"humidity":48} or abc,21.5,48.

    Raises ValueError if the packet is not usable.
    """
    text = data.decode("utf-8").replace("\0", "").strip()
    if text.startswith("{"):
        obj = json.loads(text)
        raw_id = _first(obj, "id", "sensor_id", "uid")
        temp = _first(obj, "temp", "temperature", "t")
        hum = _first(obj, "humidity", "hum", "h")
    else:
        parts = text.replace(";", ",").split(",")
        if len(parts) != 3:
            raise ValueError("expected id,temp,humidity")
        raw_id, temp, hum = parts

    sensor_id = str(raw_id).strip()
    if not 0 < len(sensor_id) <= 64:
        raise ValueError("bad id")
    try:
        temp, hum = float(temp), float(hum)
    except TypeError as err:
        raise ValueError("temperature or humidity is not a number") from err
    if not (-60 <= temp <= 125 and 0 <= hum <= 100):
        raise ValueError("value out of range")
    return Reading(sensor_id, temp, hum)
