#!/usr/bin/env python3
"""Schreibt den Prüfbericht zu einem Prüfprotokoll: Risiken, Ausnahmen, Urteil, Lesefassung.

Aufruf: bericht.py <pruefprotokoll.json> <kettenpruefung.txt> <zielordner>
Ohne Kettenprüfung ohne Befund, die mindestens bis zum Blatt des Protokolls reicht, gibt es keinen Bericht (Exit 1).
Katalog und Ausnahmebuch kommen aus der Ausgabe, nach der der Bote geprüft hat.
"""
import hashlib
import pathlib
import re
import sys
import urllib.error
import urllib.request
import uuid

import yaml
from trestle.oscal.assessment_results import AssessmentResults
from trestle.oscal.common import AssociatedRisk, MitigatingFactor, Property, RelatedObservation, Risk

NS = "http://werk1:3000/kurs/pruefhandbuch"
AUSGABE = NS + "/raw/tag/{ausgabe}/{datei}"
KETTE = re.compile(r"^Blätter: (\d+), letzte Nummer: (\d+), Gänge vor der Kette: (\d+), Befunde: (\d+)$")
BEFUND = {"pass": "erfüllt", "fail": "nicht erfüllt", "other": "nicht prüfbar"}
URTEILE = {
    "ohne Einschränkung": "Alle Kontrollen erfüllt.",
    "mit genehmigten Abweichungen": "Jede nicht erfüllte Kontrolle hat eine gültige, genehmigte Ausnahme.",
    "eingeschränkt": "Mindestens eine Kontrolle ist nicht erfüllt oder nicht prüfbar, ohne gültige Ausnahme.",
}


def kennung(*teile):
    """Feste UUID aus einem Namen (UUID v5): gleicher Name, gleiche UUID."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "/".join([NS, *teile])))


def merkmal(name, wert):
    return Property(name=name, value=str(wert), ns=NS)


def aus_der_ausgabe(ausgabe, datei):
    """Datei aus dem Git-Tag der Ausgabe; None, wenn es sie dort nicht gibt (404)."""
    try:
        with urllib.request.urlopen(AUSGABE.format(ausgabe=ausgabe, datei=datei), timeout=10) as antwort:
            return yaml.safe_load(antwort.read())
    except urllib.error.HTTPError as fehler:
        if fehler.code == 404:
            return None
        raise


def main():
    if len(sys.argv) != 4:
        print("Aufruf: bericht.py <pruefprotokoll.json> <kettenpruefung.txt> <zielordner>", file=sys.stderr)
        return 2
    protokoll_datei, kette_datei, ziel = map(pathlib.Path, sys.argv[1:])
    ar = AssessmentResults.oscal_read(protokoll_datei)
    merkmale = {p.name: p.value for p in ar.metadata.props}
    blatt, ausgabe, gang = int(merkmale["blatt"]), merkmale["pruefhandbuch"], ar.metadata.version
    ergebnis = ar.results[0]
    stichtag = ergebnis.end

    # 1. Kein Bericht ohne lückenlose Kette bis zu diesem Blatt
    zeilen = kette_datei.read_text(encoding="utf-8").strip().splitlines()
    treffer = KETTE.match(zeilen[-1]) if zeilen else None
    if not treffer:
        print(f"{kette_datei}: keine Zusammenfassung des Kettenprüfers – kein Bericht", file=sys.stderr)
        return 1
    blaetter, letzte, vorher, befunde = map(int, treffer.groups())
    if befunde != 0 or letzte < blatt:
        print(f"Kette: {befunde} Befund(e), geprüft bis Blatt {letzte}, Protokoll zu Blatt {blatt} – kein Bericht",
              file=sys.stderr)
        return 1

    # 2. Katalog und Ausnahmebuch der geprüften Ausgabe
    katalog = aus_der_ausgabe(ausgabe, "katalog.yaml")
    titel = {k["id"]: k["titel"] for k in katalog["kontrollen"]}
    register = (aus_der_ausgabe(ausgabe, "ausnahmen.yaml") or {}).get("ausnahmen", [])
    k15 = [b.uuid for b in ergebnis.observations if any(p.name == "kontrolle" and p.value == "K-15" for p in b.props)]

    # 3. Je nicht erfüllter Kontrolle ein Risiko: genehmigte Abweichung oder offen
    risiken, zeilen_bericht, ohne_ausnahme = [], [], 0
    for f in ergebnis.findings:
        k_id = f.target.target_id.removesuffix("_smt")
        befund = BEFUND[f.target.status.reason]
        if f.target.status.state.value == "satisfied":
            zeilen_bericht.append(f"| {k_id} | {titel.get(k_id, '?')} | {befund} | – | – |")
            continue
        gueltig = [a for a in register if a["kontrolle"] == k_id and a["status"] == "offen"
                   and a["genehmigt_am"] <= stichtag.strftime("%Y-%m-%dT%H:%M:%SZ") < a["gilt_bis"]]
        if gueltig:
            a = gueltig[0]
            risiko = Risk(
                uuid=kennung("bericht", gang, "risiko", k_id), title=f"{k_id}: {befund}, Ausnahme {a['id']}",
                description=a["begruendung"], statement=f"{k_id} ist {befund}; genehmigte Abweichung {a['id']}.",
                status=(status := "deviation-approved"), deadline=a["gilt_bis"].replace("Z", "+00:00"),
                props=[merkmal("ausnahme", a["id"]), merkmal("beantragt-von", a["beantragt_von"]),
                       merkmal("genehmigt-von", a["genehmigt_von"]), merkmal("genehmigt-am", a["genehmigt_am"])],
                mitigating_factors=[MitigatingFactor(uuid=kennung("bericht", gang, "ausgleich", k_id),
                                                     description=a["ausgleich"])],
                related_observations=[RelatedObservation(observation_uuid=u) for u in k15])
            spalte = f"{a['id']} bis {a['gilt_bis']} ({a['genehmigt_von']})"
        else:
            ohne_ausnahme += 1
            risiko = Risk(
                uuid=kennung("bericht", gang, "risiko", k_id), title=f"{k_id}: {befund}, keine Ausnahme",
                description="Keine gültige Ausnahme im Ausnahmebuch der geprüften Ausgabe.",
                statement=f"{k_id} ist {befund}.", status=(status := "open"))
            spalte = "keine"
        risiken.append(risiko)
        f.related_risks = [AssociatedRisk(risk_uuid=risiko.uuid)]
        zeilen_bericht.append(f"| {k_id} | {titel.get(k_id, '?')} | **{befund}** | {spalte} | {status} |")

    if not risiken:
        urteil = "ohne Einschränkung"
    elif ohne_ausnahme == 0:
        urteil = "mit genehmigten Abweichungen"
    else:
        urteil = "eingeschränkt"
    kette_text = f"ohne Befund, {blaetter} Blätter lückenlos bis Blatt {letzte}, {vorher} Gänge vor der Kette"

    # 4. Prüfbericht (OSCAL) und Lesefassung (Markdown) schreiben
    ar.uuid = kennung("bericht", gang)
    ar.metadata.title = f"Prüfbericht Kontobuch, Stichtag {gang}"
    ar.metadata.props += [merkmal("urteil", urteil), merkmal("kette", kette_text)]
    ergebnis.risks = risiken or None
    ziel.mkdir(parents=True, exist_ok=True)
    ar.oscal_write(ziel / "pruefbericht.json")
    fingerabdruck = hashlib.sha256((ziel / "pruefbericht.json").read_bytes()).hexdigest()

    erfuellt = sum(1 for f in ergebnis.findings if f.target.status.state.value == "satisfied")
    text = [
        f"# Prüfbericht Kontobuch – Stichtag {gang}", "",
        "| Angabe | Wert |", "|---|---|",
        f"| Stichtag | {stichtag.isoformat()} (Sammelgang {gang}) |",
        f"| Journalblatt | {blatt} |",
        f"| Prüfhandbuch | {ausgabe} |",
        f"| Kette | {kette_text} |",
        f"| Ergebnis | {erfuellt} von {len(ergebnis.findings)} Kontrollen erfüllt |",
        f"| Urteil | **{urteil}** |",
        f"| Prüfprotokoll | pruefbericht.json, SHA-256 {fingerabdruck} |", "",
        "## Ergebnis je Kontrolle", "",
        "| Kontrolle | Titel | Befund | Ausnahme | Risiko |", "|---|---|---|---|---|",
        *zeilen_bericht, "",
        "## Regeln für das Urteil", "",
        *[f"- **{name}**: {regel}" for name, regel in URTEILE.items()], "",
        "Ohne Kettenprüfung ohne Befund wird kein Bericht geschrieben.", "",
    ]
    (ziel / "pruefbericht.md").write_text("\n".join(text), encoding="utf-8")
    print(f"Bericht Blatt {blatt} ({gang}): {erfuellt} von {len(ergebnis.findings)} erfüllt, "
          f"{len(risiken)} Risiken, Urteil: {urteil} -> {ziel}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
