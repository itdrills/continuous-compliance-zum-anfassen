#!/usr/bin/env python3
"""Übersetzt den Kontrollkatalog (katalog.yaml) in einen OSCAL-Katalog (JSON).

Aufruf: katalog_nach_oscal.py <katalog.yaml> <catalog.json>
Gleiche Eingabe ergibt Byte für Byte dieselbe Ausgabe: keine Uhrzeit, keine Zufalls-UUIDs.
"""
import pathlib
import sys
import uuid

import yaml
from trestle.oscal import OSCAL_VERSION
from trestle.oscal.catalog import Catalog, Control
from trestle.oscal.common import Metadata, Part, Property

# Namensraum für alle eigenen Merkmale (props) des Prüfhandbuchs
NS = "http://werk1:3000/kurs/pruefhandbuch"


def kennung(*teile):
    """Feste UUID aus einem Namen (UUID v5): gleicher Name, gleiche UUID."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "/".join([NS, *teile])))


def merkmal(name, wert):
    """Ein eigenes Merkmal (prop) im Namensraum des Prüfhandbuchs."""
    return Property(name=name, value=str(wert), ns=NS)


def kontrolle(k):
    """Eine Kontrolle aus katalog.yaml als OSCAL-Control."""
    k_id = k["id"]
    pruefung = k["pruefung"]
    methode = [Property(name="method", value="TEST"), merkmal("erwartet", pruefung["erwartet"])]
    for code in pruefung.get("nicht_pruefbar", []):
        methode.append(merkmal("nicht-pruefbar", code))
    teile = [
        Part(id=f"{k_id}_smt", name="statement", prose=k["ziel"]),
        Part(id=f"{k_id}_gdn", name="guidance", prose=k["anforderung"]),
        Part(id=f"{k_id}_mth", name="assessment-method", props=methode, prose=pruefung["befehl"]),
    ]
    if k.get("hinweis"):
        teile.append(Part(id=f"{k_id}_hnw", name="hinweis", ns=NS, prose=k["hinweis"]))
    merkmale = [merkmal("eigentuemer", k["eigentuemer"])]
    for norm, fundstellen in k["normen"].items():
        for fundstelle in fundstellen:
            merkmale.append(merkmal(norm, fundstelle))
    return Control(id=k_id, title=k["titel"], props=merkmale, parts=teile)


def main():
    if len(sys.argv) != 3:
        print("Aufruf: katalog_nach_oscal.py <katalog.yaml> <catalog.json>", file=sys.stderr)
        return 2
    quelle = yaml.safe_load(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    kopf = quelle["katalog"]
    version = kopf["version"]
    metadaten = Metadata(
        title=kopf["name"],
        last_modified=f"{kopf['stand']}T00:00:00+00:00",
        version=version,
        oscal_version=OSCAL_VERSION,
        props=[merkmal("herausgeber", kopf["herausgeber"])]
        + [merkmal(kuerzel, titel) for kuerzel, titel in kopf["normen"].items()],
    )
    katalog = Catalog(
        uuid=kennung("katalog", version),
        metadata=metadaten,
        controls=[kontrolle(k) for k in quelle["kontrollen"]],
    )
    katalog.oscal_write(pathlib.Path(sys.argv[2]))
    print(f"{len(katalog.controls)} Kontrollen, Version {version}, OSCAL {OSCAL_VERSION} -> {sys.argv[2]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
