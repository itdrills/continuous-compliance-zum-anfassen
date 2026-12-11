#!/usr/bin/env python3
"""Beschreibt die Ergebnisse eines Sammelgangs als OSCAL Assessment Results.

Aufruf: nachweise_nach_oscal.py <gang-ordner> <assessment-results.json>
Nur Gänge mit Journalblatt; jede Datei muss den Fingerabdruck haben, der auf dem Blatt steht – sonst Exit 1.
"""
import hashlib
import json
import pathlib
import sys
import uuid

from trestle.oscal import OSCAL_VERSION
from trestle.oscal.assessment_results import AssessmentResults, ImportAp, Result
from trestle.oscal.common import (BackMatter, ControlSelections, Finding, FindingTarget, Hash, Metadata,
                                  ObjectiveStatus, Observation, Property, RelatedObservation, RelevantEvidence,
                                  Resource, ReviewedControls, Rlink, SelectControlById)

NS = "http://werk1:3000/kurs/pruefhandbuch"
ARCHIV = "http://werk1:9000/nachweise"
# der OSCAL-Katalog der Ausgabe, nach der der Bote geprüft hat
KATALOG = "http://werk1:3000/kurs/pruefhandbuch/raw/tag/{ausgabe}/oscal/catalogs/kontrollkatalog/catalog.json"
# Befund im Nachweis -> (state, reason) in OSCAL
BEFUND = {"erfuellt": ("satisfied", "pass"), "nicht_erfuellt": ("not-satisfied", "fail"),
          "nicht_pruefbar": ("not-satisfied", "other")}


def kennung(*teile):
    """Feste UUID aus einem Namen (UUID v5): gleicher Name, gleiche UUID."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "/".join([NS, *teile])))


def merkmal(name, wert):
    """Ein eigenes Merkmal (prop) im Namensraum des Prüfhandbuchs."""
    return Property(name=name, value=str(wert), ns=NS)


def zeit(text):
    """2026-12-10T12:17:05Z -> 2026-12-10T12:17:05+00:00"""
    return text.replace("Z", "+00:00")


def main():
    if len(sys.argv) != 3:
        print("Aufruf: nachweise_nach_oscal.py <gang-ordner> <assessment-results.json>", file=sys.stderr)
        return 2
    ordner = pathlib.Path(sys.argv[1])
    blatt_datei = ordner / "journal.json"
    if not blatt_datei.exists():
        print(f"{ordner}: kein Journalblatt – Gang ist nicht verkettet, kein Bericht", file=sys.stderr)
        return 1
    blatt = json.loads(blatt_datei.read_text(encoding="utf-8"))
    gang = blatt["gang"]
    soll = {d["datei"]: d["sha256"] for d in blatt["dateien"]}

    anlagen = {}  # Dateiname -> Anlage (back-matter resource) mit Adresse und Fingerabdruck

    def anlage(datei, titel):
        ist = hashlib.sha256((ordner / datei).read_bytes()).hexdigest()
        if soll.get(datei) != ist:
            raise ValueError(f"{datei}: Fingerabdruck {ist[:12]}… steht nicht auf Blatt {blatt['nummer']}")
        if datei not in anlagen:
            anlagen[datei] = Resource(
                uuid=kennung("ergebnis", gang, "anlage", datei), title=titel,
                rlinks=[Rlink(href=f"{ARCHIV}/{gang}/{datei}", hashes=[Hash(algorithm="SHA-256", value=ist)])])
        return f"#{anlagen[datei].uuid}"

    beobachtungen, befunde = [], {}
    try:
        for datei in sorted(ordner.glob("K-*.json")):
            n = json.loads(datei.read_text(encoding="utf-8"))
            k_id, quelle, status = n["kontrolle"], n["quelle"], n["ergebnis"]["status"]
            beobachtung = Observation(
                uuid=kennung("ergebnis", gang, datei.name),
                title=f"{k_id} {quelle}",
                description=f"{k_id}, Quelle {quelle}: {status}",
                props=[merkmal("kontrolle", k_id), merkmal("quelle", quelle), merkmal("befund", status)],
                methods=["TEST"],
                collected=zeit(n["zeitpunkt"]),
                relevant_evidence=[
                    RelevantEvidence(href=anlage(datei.name, f"Nachweis {datei.name}"), description="Nachweis"),
                    RelevantEvidence(href=anlage(n["rohbeleg"]["datei"], f"Rohbeleg {n['rohbeleg']['datei']}"),
                                     description="Rohbeleg"),
                ],
            )
            beobachtungen.append(beobachtung)
            befunde.setdefault(k_id, []).append((status, beobachtung.uuid))
    except ValueError as fehler:
        print(f"{ordner}: {fehler}", file=sys.stderr)
        return 1

    feststellungen = []
    for k_id, liste in sorted(befunde.items()):
        stati = {status for status, _ in liste}
        if stati == {"erfuellt"}:
            gesamt = "erfuellt"
        elif "nicht_erfuellt" in stati:
            gesamt = "nicht_erfuellt"
        else:
            gesamt = "nicht_pruefbar"
        state, reason = BEFUND[gesamt]
        feststellungen.append(Finding(
            uuid=kennung("ergebnis", gang, "befund", k_id),
            title=f"{k_id}: {gesamt}",
            description=f"{k_id}: {len(liste)} Nachweis(e), Befund {gesamt}",
            target=FindingTarget(type="statement-id", target_id=f"{k_id}_smt",
                                 status=ObjectiveStatus(state=state, reason=reason)),
            related_observations=[RelatedObservation(observation_uuid=u) for _, u in liste],
        ))

    ergebnis = AssessmentResults(
        uuid=kennung("ergebnis", gang),
        metadata=Metadata(
            title=f"Prüfergebnisse Sammelgang {gang}",
            last_modified=zeit(blatt["zeitpunkt"]),
            version=gang,
            oscal_version=OSCAL_VERSION,
            props=[merkmal("blatt", blatt["nummer"]), merkmal("pruefhandbuch", blatt["pruefhandbuch"]),
                   merkmal("erhoben-von", blatt["erhoben_von"])],
        ),
        import_ap=ImportAp(href=KATALOG.format(ausgabe=blatt["pruefhandbuch"]),
                           remarks="Kein Prüfplan (assessment-plan): Verweis auf den geprüften Katalog."),
        results=[Result(
            uuid=kennung("ergebnis", gang, "gang"),
            title=f"Sammelgang {gang}, Journalblatt {blatt['nummer']}",
            description="Ergebnisse der Prüfbefehle, PolicyReports und Pipeline-Läufe dieses Gangs",
            start=min(b.collected for b in beobachtungen),
            end=zeit(blatt["zeitpunkt"]),
            reviewed_controls=ReviewedControls(control_selections=[ControlSelections(
                include_controls=[SelectControlById(control_id=k) for k in sorted(befunde)])]),
            observations=beobachtungen,
            findings=feststellungen,
        )],
        back_matter=BackMatter(resources=[anlage_ for _, anlage_ in sorted(anlagen.items())]),
    )
    ergebnis.oscal_write(pathlib.Path(sys.argv[2]))
    erfuellt = sum(1 for f in feststellungen if f.target.status.state.value == "satisfied")
    print(f"Gang {gang} (Blatt {blatt['nummer']}): {len(beobachtungen)} Beobachtungen, "
          f"{erfuellt} von {len(feststellungen)} Kontrollen erfüllt -> {sys.argv[2]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
