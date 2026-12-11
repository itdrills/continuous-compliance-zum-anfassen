#!/bin/bash
# Kettenprüfer der Revision: prüft eine Abschrift des Tresors Blatt für Blatt –
# Seitennummer, Siegel, Fingerabdrücke der Dateien, Übertrag, Lesezeichen.
# Liest nur, ändert nichts. Exit 0 = ohne Befund, 1 = Befund, 2 = Aufruf falsch.
# Aufruf: pruefen.sh <Ordner mit der Abschrift> <Siegelmuster des Sammlers>
set -u

if [ "$#" -ne 2 ]; then
  echo "Aufruf: pruefen.sh <abschrift> <siegelmuster>"
  exit 2
fi
MUSTER=$(realpath "$2") || exit 2
cd "$1" || exit 2
ARBEIT=$(mktemp -d)
BEFUNDE=0
befund() {
  echo "  BEFUND: $*"
  BEFUNDE=$((BEFUNDE + 1))
}

# 1. Alle Journalblätter, sortiert nach ihrer Seitennummer
for J in */journal.json; do
  [ -e "$J" ] || continue
  printf '%s\t%s\n' "$(jq -r '.nummer' "$J")" "${J%/journal.json}"
done | sort -n > "$ARBEIT/blaetter.tsv"

# 2. Blatt für Blatt
ERWARTET=1
ANZAHL=0
VORHER_SHA=""
VORHER_GANG=""
ERSTER_GANG=""
while IFS=$'\t' read -r NUMMER GANG; do
  J="$GANG/journal.json"
  echo "Blatt $NUMMER  $GANG  $(jq '.dateien | length' "$J") Dateien"
  [ -n "$ERSTER_GANG" ] || ERSTER_GANG=$GANG
  [ "$NUMMER" = "$ERWARTET" ] || befund "Blatt in $GANG trägt Nummer $NUMMER, erwartet war $ERWARTET"
  [ "$(jq -r '.gang' "$J")" = "$GANG" ] || befund "Blatt $NUMMER liegt im falschen Ordner ($GANG)"
  # Das Siegel: stammt das Blatt unverändert vom Sammler?
  cosign verify-blob --key "$MUSTER" --bundle "$J.sigstore.json" --insecure-ignore-tlog=true "$J" \
    > "$ARBEIT/siegel.txt" 2>&1 || befund "Blatt $NUMMER ($GANG): Siegel ungültig oder fehlt"
  # Der Übertrag: verweist das Blatt auf das vorige Blatt, wie es heute im Tresor liegt?
  if [ "$NUMMER" = 1 ]; then
    [ "$(jq -c '.vorgaenger' "$J")" = null ] || befund "Blatt 1 hat einen Vorgänger"
  elif [ "$(jq -r '.vorgaenger.sha256' "$J")" != "$VORHER_SHA" ] \
    || [ "$(jq -r '.vorgaenger.gang' "$J")" != "$VORHER_GANG" ]; then
    befund "Blatt $NUMMER ($GANG): Übertrag passt nicht zum vorigen Blatt (${VORHER_GANG:-keines})"
  fi
  # Die Belege: hat jede Datei noch den Fingerabdruck, der auf dem Blatt steht?
  jq -r '.dateien[] | "\(.sha256)  \(.datei)"' "$J" > "$ARBEIT/soll.txt"
  if ! (cd "$GANG" && sha256sum --check --quiet "$ARBEIT/soll.txt") > "$ARBEIT/ist.txt" 2>&1; then
    befund "Blatt $NUMMER ($GANG): Dateien weichen ab"
    sed 's/^/        /' "$ARBEIT/ist.txt"
  fi
  # Und umgekehrt: liegt im Gang eine Datei, die nicht auf dem Blatt steht?
  jq -r '.dateien[].datei' "$J" | sort > "$ARBEIT/gelistet.txt"
  ls -A "$GANG" | grep -v -x -e journal.json -e journal.json.sigstore.json | sort > "$ARBEIT/vorhanden.txt"
  for FREMD in $(comm -13 "$ARBEIT/gelistet.txt" "$ARBEIT/vorhanden.txt"); do
    befund "Blatt $NUMMER ($GANG): Datei $FREMD steht nicht auf dem Blatt"
  done
  ANZAHL=$((ANZAHL + 1))
  VORHER_SHA=$(sha256sum "$J" | cut -d ' ' -f 1)
  VORHER_GANG=$GANG
  ERWARTET=$((NUMMER + 1))
done < "$ARBEIT/blaetter.tsv"
LETZTES=$((ERWARTET - 1))

# 3. Gänge ohne Blatt: vor dem ersten Blatt = vor der Kette, danach = Befund
VOR_DER_KETTE=0
for ORDNER in 20*Z/; do
  [ -e "$ORDNER" ] || continue
  GANG=${ORDNER%/}
  [ -e "$GANG/journal.json" ] && continue
  if [ -z "$ERSTER_GANG" ] || [[ "$GANG" < "$ERSTER_GANG" ]]; then
    VOR_DER_KETTE=$((VOR_DER_KETTE + 1))
  else
    befund "Gang $GANG hat kein Journalblatt"
  fi
done

# 4. Das Lesezeichen: zeigt es auf das letzte Blatt?
if [ ! -e kette/kopf.json ]; then
  befund "Kein Lesezeichen (kette/kopf.json)"
elif [ "$(jq -r '.nummer' kette/kopf.json)" != "$LETZTES" ] \
  || [ "$(jq -r '.sha256' kette/kopf.json)" != "$VORHER_SHA" ]; then
  befund "Lesezeichen zeigt auf Blatt $(jq -r '.nummer' kette/kopf.json) ($(jq -r '.gang' kette/kopf.json)), letztes Blatt ist $LETZTES"
fi

echo "Blätter: $ANZAHL, letzte Nummer: $LETZTES, Gänge vor der Kette: $VOR_DER_KETTE, Befunde: $BEFUNDE"
rm -r "$ARBEIT"
[ "$BEFUNDE" -eq 0 ]
