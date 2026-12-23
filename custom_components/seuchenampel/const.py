"""Feste Werte der Seuchenampel."""
from __future__ import annotations

from datetime import timedelta

DOMAIN = "seuchenampel"
UPDATE_INTERVAL = timedelta(hours=12)
EVENT_LEVEL_RAISED = "seuchenampel_farbe_gestiegen"

CONF_PLACE = "ort"
PLACE, GERMANY = "ort", "deutschland"
REGIONS = (PLACE, GERMANY)
DISEASES = {"corona": "Corona", "grippe": "Grippe", "norovirus": "Norovirus", "rsv": "RSV"}

# Gelb ab / Rot ab, gemeldete Fälle je 100.000 Einwohner und Woche
DEFAULT_THRESHOLDS: dict[str, tuple[float, float]] = {
    "corona": (5, 15),
    "grippe": (5, 15),
    "norovirus": (3, 6),
    "rsv": (1, 4),
}
