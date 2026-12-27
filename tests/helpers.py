"""Beispieldaten und ein RKI-Ersatz für die Tests mit Home Assistant."""
import copy

VALUES = {
    "ort": {"corona": (13.59, 24, 17.55, 31), "grippe": (6.23, 11, 3.0, 5),
                  "norovirus": (2.26, 4, 0.57, 1), "rsv": (0, 0, 0, 0)},
    "deutschland": {"corona": (14.13, 11810, 11.27, 9416), "grippe": (15.12, 12640, 9.7, 8109),
                    "norovirus": (2.88, 2409, 2.97, 2481), "rsv": (0.56, 471, 0.36, 302)},
}
FIELDS = ("inzidenz", "fallzahl", "inzidenz_vorwoche", "fallzahl_vorwoche")


def example(week=(2026, 51), ort="03403", **changes):
    """Stand einer Woche; Änderungen als ort_krankheit=inzidenz."""
    values = copy.deepcopy(VALUES)
    data = {"ort": ort, "week": list(week), "values": {
        region: {disease: dict(zip(FIELDS, cell)) for disease, cell in diseases.items()}
        for region, diseases in values.items()}}
    for key, value in changes.items():
        region, disease = key.split("_")
        data["values"][region][disease]["inzidenz"] = value
    return data


def example_wastewater(end="2026-12-16", site="Oldenburg", **changes):
    """Abwasserstand; Änderungen als region_krankheit=Viruslast in Tausend."""
    loads = {
        "ort": {"corona": (383.7, 239.5), "grippe": (13.4, 26.4), "rsv": (7.4, 6.6)},
        "deutschland": {"corona": (229.8, 150.3), "grippe": (20.3, 13.5), "rsv": (5.1, 4.1)},
    }
    values = {region: {disease: {"viruslast": now, "viruslast_vorwoche": before, "unter_grenze": False, "bis": end}
                       for disease, (now, before) in cells.items()} for region, cells in loads.items()}
    for key, value in changes.items():
        region, disease = key.split("_")
        values[region][disease]["viruslast"] = value
    return {"standort": site, "standorte": ["Kiel", "Oldenburg"], "values": values}
