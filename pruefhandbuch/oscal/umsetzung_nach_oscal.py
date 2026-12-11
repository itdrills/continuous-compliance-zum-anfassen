#!/usr/bin/env python3
"""Beschreibt, welche Regeln des Prüfhandbuchs welche Kontrolle umsetzen (OSCAL Component Definition).

Aufruf: umsetzung_nach_oscal.py <pruefhandbuch-ordner> <component-definition.json>
Jede Regel muss ihre Kontrolle nennen, und die Kontrolle muss im Katalog stehen – sonst Exit 1.
Gleiche Eingabe ergibt Byte für Byte dieselbe Ausgabe: keine Uhrzeit, keine Zufalls-UUIDs.
"""
import pathlib
import sys
import uuid

import yaml
from trestle.oscal import OSCAL_VERSION
from trestle.oscal.common import Metadata, Property
from trestle.oscal.component import (ComponentDefinition, ControlImplementation, DefinedComponent,
                                     ImplementedRequirement)

NS = "http://werk1:3000/kurs/pruefhandbuch"
# der Katalog, relativ zu component-definitions/<name>/component-definition.json
KATALOG = "../../catalogs/kontrollkatalog/catalog.json"


def kennung(*teile):
    """Feste UUID aus einem Namen (UUID v5): gleicher Name, gleiche UUID."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "/".join([NS, *teile])))


def merkmal(name, wert):
    """Ein eigenes Merkmal (prop) im Namensraum des Prüfhandbuchs."""
    return Property(name=name, value=str(wert), ns=NS)


def rego_regeln(ordner):
    """Je Rego-Regel: (Kontrolle, Regel, Datei, Beschreibung) aus dem METADATA-Kommentar."""
    regeln = []
    for datei in sorted(ordner.glob("regeln/*.rego")):
        if datei.name.endswith("_test.rego"):
            continue
        kommentar = []
        for zeile in datei.read_text(encoding="utf-8").splitlines():
            if zeile.startswith("package "):
                break
            if zeile.startswith("# ") and zeile != "# METADATA":
                kommentar.append(zeile[2:])
        meta = yaml.safe_load("\n".join(kommentar)) or {}
        kontrolle = (meta.get("custom") or {}).get("kontrolle")
        beschreibung = meta.get("description", datei.stem)
        regeln.append((kontrolle, datei.stem, str(datei.relative_to(ordner)), beschreibung))
    return regeln


def kyverno_richtlinien(ordner):
    """Je Kyverno-Richtlinie: (Kontrolle, Name, Datei, Beschreibung) aus Label und Annotation."""
    regeln = []
    for datei in sorted(ordner.glob("kyverno/*.yaml")):
        richtlinie = yaml.safe_load(datei.read_text(encoding="utf-8"))
        meta = richtlinie["metadata"]
        kontrolle = (meta.get("labels") or {}).get("pruefhandbuch/kontrolle")
        titel = (meta.get("annotations") or {}).get("pruefhandbuch/titel", meta["name"])
        wirkung = ", ".join(richtlinie["spec"].get("validationActions", []))
        beschreibung = f"{titel} (Wirkung: {wirkung})"
        regeln.append((kontrolle, meta["name"], str(datei.relative_to(ordner)), beschreibung))
    return regeln


def baustein(version, name, titel, beschreibung, regeln):
    """Ein Baustein (component) mit je einer Umsetzung (implemented-requirement) pro Regel."""
    umsetzungen = [
        ImplementedRequirement(
            uuid=kennung("umsetzung", version, name, regel),
            control_id=kontrolle,
            description=text,
            props=[merkmal("regel", regel), merkmal("datei", datei)],
        )
        for kontrolle, regel, datei, text in regeln
    ]
    return DefinedComponent(
        uuid=kennung("baustein", version, name),
        type="validation",
        title=titel,
        description=beschreibung,
        control_implementations=[
            ControlImplementation(
                uuid=kennung("umsetzung", version, name),
                source=KATALOG,
                description=f"Kontrollen des Prüfhandbuchs, umgesetzt durch {titel}",
                implemented_requirements=umsetzungen,
            )
        ],
    )


def main():
    if len(sys.argv) != 3:
        print("Aufruf: umsetzung_nach_oscal.py <pruefhandbuch> <component-definition.json>", file=sys.stderr)
        return 2
    ordner = pathlib.Path(sys.argv[1])
    quelle = yaml.safe_load((ordner / "katalog.yaml").read_text(encoding="utf-8"))
    kopf = quelle["katalog"]
    version = kopf["version"]
    bekannt = {k["id"] for k in quelle["kontrollen"]}
    rego = rego_regeln(ordner)
    kyverno = kyverno_richtlinien(ordner)
    fehler = 0
    for kontrolle, regel, datei, _ in rego + kyverno:
        if kontrolle not in bekannt:
            print(f"{datei}: Regel {regel} nennt keine Kontrolle aus dem Katalog: {kontrolle}", file=sys.stderr)
            fehler += 1
    if fehler:
        return 1
    bausteine = [
        baustein(version, "rego", "Rego-Regeln (conftest)",
                 "Die Pipeline des Kontobuchs prüft damit die Helm-Ausgabe vor dem Ausliefern.", rego),
        baustein(version, "kyverno", "Kyverno-Richtlinien",
                 "Kyverno prüft damit im Cluster jeden neuen Pod und berichtet über laufende.", kyverno),
    ]
    umsetzung = ComponentDefinition(
        uuid=kennung("umsetzung", version),
        metadata=Metadata(
            title=f"Umsetzung der Kontrollen: {kopf['name']}",
            last_modified=f"{kopf['stand']}T00:00:00+00:00",
            version=version,
            oscal_version=OSCAL_VERSION,
            props=[merkmal("herausgeber", kopf["herausgeber"])],
        ),
        components=bausteine,
    )
    umsetzung.oscal_write(pathlib.Path(sys.argv[2]))
    anzahl = sum(len(b.control_implementations[0].implemented_requirements) for b in bausteine)
    print(f"{len(bausteine)} Bausteine, {anzahl} Umsetzungen, Version {version} -> {sys.argv[2]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
