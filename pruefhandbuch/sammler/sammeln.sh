#!/bin/bash
# Sammler der Revision: erhebt Nachweise zu den Kontrollen des Prüfhandbuchs
# und legt sie im Belegarchiv ab. Läuft als CronJob im Namensraum revision.
# Jeder Gang endet mit einem gesiegelten Journalblatt, das auf das vorige verweist.
# Rote Kontrollen sind Ergebnisse, keine Fehler. Der Sammler endet nur dann
# mit einem Exit-Code ungleich 0, wenn das Sammeln selbst scheitert.
set -u

: "${PRUEFHANDBUCH:?fehlt}" "${FORGEJO:?fehlt}" "${ARCHIV:?fehlt}"
: "${ARCHIV_ZUGANG:?fehlt}" "${ARCHIV_GEHEIMNIS:?fehlt}"
: "${SIEGEL:?fehlt}" "${COSIGN_PASSWORD:?fehlt}" "${AUDIT:?fehlt}"

LAUF=$(date -u +%Y-%m-%dT%H%M%SZ)
VON="sammler@${HOSTNAME}"
ORDNER=$(mktemp -d)
cd "$ORDNER" || exit 2
echo "Sammelgang $LAUF nach Prüfhandbuch $PRUEFHANDBUCH"

# Eine Datei im Belegarchiv ablegen: ablegen <Datei> <Name im Archiv>
ablegen() {
  curl -sSf --aws-sigv4 "aws:amz:us-east-1:s3" --user "$ARCHIV_ZUGANG:$ARCHIV_GEHEIMNIS" \
    -T "$1" "$ARCHIV/$2"
}

# Ein Nachweis = Belegzettel (JSON) + Rohbeleg (Datei).
# Der Zettel trägt den SHA-256 des Rohbelegs.
# nachweis <Kontrolle> <Quelle> <Zeitpunkt> <Rohbeleg> <Prüfung als JSON> <Ergebnis als JSON>
nachweis() {
  local sha
  sha=$(sha256sum "$4" | cut -d ' ' -f 1)
  jq -n --arg kontrolle "$1" --arg quelle "$2" --arg zeitpunkt "$3" \
    --arg datei "$4" --arg sha "$sha" --arg von "$VON" --arg ausgabe "$PRUEFHANDBUCH" \
    --argjson pruefung "$5" --argjson ergebnis "$6" \
    '{format: "pruefhandbuch/nachweis/v2", kontrolle: $kontrolle, zeitpunkt: $zeitpunkt,
      quelle: $quelle, erhoben_von: $von, pruefhandbuch: $ausgabe,
      pruefung: $pruefung, ergebnis: $ergebnis,
      rohbeleg: {datei: $datei, sha256: $sha}}' > "$1.$2.json"
  echo "$1 $2 $(jq -r .status <<< "$6")"
}

# 0. Der Maßstab: der Katalog in der festen Ausgabe
curl -sf -o katalog.yaml "$FORGEJO/kurs/pruefhandbuch/raw/tag/$PRUEFHANDBUCH/katalog.yaml" \
  || { echo "Katalog $PRUEFHANDBUCH nicht lesbar"; exit 2; }

# Das Lesezeichen der Kette: Nummer und Fingerabdruck des letzten Journalblatts.
# 404 = noch kein Blatt, die Kette beginnt. Alles andere als 200 oder 404: abbrechen,
# bevor etwas abgelegt ist – sonst bliebe ein Gang ohne Blatt im Tresor.
KOPF=$HOME/kopf-vorher.json
KOPF_HTTP=$(curl -s -o "$KOPF" -w '%{http_code}' --aws-sigv4 "aws:amz:us-east-1:s3" \
  --user "$ARCHIV_ZUGANG:$ARCHIV_GEHEIMNIS" "$ARCHIV/kette/kopf.json")
case "$KOPF_HTTP" in
  200)
    NUMMER=$(jq -er '.nummer + 1' "$KOPF") || { echo "Kopf der Kette unbrauchbar"; exit 2; }
    VORGAENGER=$(jq -c '{nummer, gang, sha256}' "$KOPF")
    AUDIT_VON=$(jq -r '.audit_bis // ""' "$KOPF") ;;
  404)
    NUMMER=1
    VORGAENGER=null
    AUDIT_VON="" ;;
  *)
    echo "Kopf der Kette nicht lesbar (HTTP $KOPF_HTTP)"; exit 2 ;;
esac
echo "Journalblatt $NUMMER"

# Was läuft gerade? Image mit Digest (für K-11 bis K-13) und Commit der Auslieferung
IMAGE=$(kubectl get pods -l app=kontobuch -n kontobuch -o jsonpath='{.items[0].spec.containers[0].image}')
BUILD=$(kubectl get pods -l app=kontobuch -n kontobuch -o jsonpath='{.items[0].metadata.annotations.kontobuch/build}')
export IMAGE
echo "Image: ${IMAGE:-(kein Pod)}  Build: ${BUILD:-(unbekannt)}"

# 1. Quelle pruefbefehl: jeden Prüfbefehl des Katalogs selbst ausführen
yq -r '.kontrollen[] | [.id, .pruefung.befehl, .pruefung.erwartet,
       (.pruefung.nicht_pruefbar // [] | map(tostring) | join(" "))] | @tsv' katalog.yaml > kontrollen.tsv
while IFS=$'\t' read -r ID BEFEHL ERWARTET NICHT_PRUEFBAR; do
  ZEIT=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  timeout 300 bash -c "$BEFEHL" < /dev/null > "$ID.pruefbefehl.txt" 2>&1
  EXIT=$?
  if [ "$EXIT" -eq "$ERWARTET" ]; then
    STATUS=erfuellt
  elif [ "$EXIT" -ge 124 ] || [[ " $NICHT_PRUEFBAR " == *" $EXIT "* ]]; then
    STATUS=nicht_pruefbar
  else
    STATUS=nicht_erfuellt
  fi
  nachweis "$ID" pruefbefehl "$ZEIT" "$ID.pruefbefehl.txt" \
    "$(jq -n --arg b "$BEFEHL" --argjson e "$ERWARTET" '{befehl: $b, erwartet: $e}')" \
    "$(jq -n --argjson x "$EXIT" --arg s "$STATUS" '{exit_code: $x, status: $s}')"
done < kontrollen.tsv

# 2. Quelle policyreport: was die Hausrevision (Kyverno) über die laufenden Pods berichtet.
# Die Befundregel steht in befund.jq (pass, fail, error, skip – skip ist eine Abweichung).
ZEIT=$(date -u +%Y-%m-%dT%H:%M:%SZ)
kubectl get validatingpolicies -o json > richtlinien.json || { echo "Richtlinien nicht lesbar"; exit 2; }
kubectl get policyreports -n kontobuch -o json > policyreports.json || { echo "PolicyReports nicht lesbar"; exit 2; }
jq -r '.items[] | select(.metadata.labels["pruefhandbuch/kontrolle"])
       | [.metadata.labels["pruefhandbuch/kontrolle"], .metadata.name] | @tsv' richtlinien.json > richtlinien.tsv
while IFS=$'\t' read -r ID RICHTLINIE; do
  ERGEBNIS=$(jq --arg p "$RICHTLINIE" -f /usr/local/share/sammler/befund.jq policyreports.json) \
    || { echo "Befundregel nicht anwendbar"; exit 2; }
  nachweis "$ID" policyreport "$ZEIT" policyreports.json \
    "$(jq -n --arg r "$RICHTLINIE" '{richtlinie: $r, bereich: "Pods im Namensraum kontobuch"}')" \
    "$ERGEBNIS"
done < richtlinien.tsv

# 3. Quelle pipeline: der Lauf, aus dem die laufende Version stammt
ZEIT=$(date -u +%Y-%m-%dT%H:%M:%SZ)
if [ -n "$BUILD" ]; then
  curl -sf -o laeufe.json "$FORGEJO/api/v1/repos/kurs/kontobuch/actions/tasks?limit=50" \
    || { echo "Läufe nicht lesbar"; exit 2; }
  curl -sf -o ausliefern.yaml "$FORGEJO/kurs/kontobuch/raw/commit/$BUILD/.forgejo/workflows/ausliefern.yaml" \
    || { echo "Pipeline-Datei zu $BUILD nicht lesbar"; exit 2; }
  jq --arg sha "$BUILD" '[.workflow_runs[] | select(.head_sha == $sha)][0] // {}' laeufe.json > lauf.json
  AUFGABE=$(jq -r '.id // empty' lauf.json)
  if [ -n "$AUFGABE" ]; then
    curl -sf -o "pipeline-$AUFGABE.log" "$FORGEJO/api/v1/repos/kurs/kontobuch/actions/jobs/$AUFGABE/logs" \
      || { echo "Log von Aufgabe $AUFGABE nicht lesbar"; exit 2; }
    ROH="pipeline-$AUFGABE.log"
  else
    ROH=lauf.json
  fi
  GEPRUEFT_NACH=$(yq -r '.env.PRUEFHANDBUCH // "unbekannt"' ausliefern.yaml)
  PRUEFUNG=$(jq --arg c "$BUILD" --arg h "$GEPRUEFT_NACH" \
    '{commit: $c, lauf: .run_number, aufgabe: .id, lauf_ende: .updated_at, pruefhandbuch_der_pipeline: $h}' lauf.json)
  ERGEBNIS=$(jq '{status_lauf: (.status // "kein_lauf"),
                  status: (if .status == "success" then "erfuellt" else "nicht_erfuellt" end)}' lauf.json)
  yq -r '.jobs[].steps[].name' ausliefern.yaml | grep -o 'K-[0-9][0-9]' | sort -u > pipeline-kontrollen.txt
  while read -r ID; do
    nachweis "$ID" pipeline "$ZEIT" "$ROH" "$PRUEFUNG" "$ERGEBNIS"
  done < pipeline-kontrollen.txt
else
  echo "Kein Build-Commit am Pod – keine Nachweise aus der Pipeline"
fi

# 3b. Auszug aus dem Audit-Log der API: vom Ende des vorigen Auszugs (audit_bis im
# Lesezeichen) bis zu dem Zeitpunkt, an dem der Gehilfe das Log abgeschrieben hat.
# Ohne vorigen Auszug: alles, was die Abschrift enthält. So schließt jeder Auszug
# lückenlos an den vorigen an. Dazu die Audit-Richtlinie, nach der protokolliert wurde.
AUDIT_BIS=$(cat "$AUDIT/stand" 2>/dev/null) || { echo "Abschrift des Audit-Logs fehlt ($AUDIT/stand)"; exit 2; }
ls "$AUDIT"/audit*.log > audit-quellen.txt 2>/dev/null
# Zeilen werden einzeln gelesen: Eine Zeile, die beim Abschreiben noch nicht fertig
# war, wird übersprungen und gezählt, statt den ganzen Gang abzubrechen.
if [ -s audit-quellen.txt ]; then
  jq -c -R --arg von "$AUDIT_VON" --arg bis "$AUDIT_BIS" \
    'fromjson? | select(.stageTimestamp >= $von and .stageTimestamp < $bis)' "$AUDIT"/audit*.log > audit.jsonl \
    || { echo "Audit-Log nicht lesbar"; exit 2; }
  UNLESBAR=$(jq -R 'select([fromjson?] | length == 0)' "$AUDIT"/audit*.log | wc -l)
else
  : > audit.jsonl
  UNLESBAR=0
fi
jq -n --arg von "$AUDIT_VON" --arg bis "$AUDIT_BIS" --argjson anzahl "$(wc -l < audit.jsonl)" \
  --argjson unlesbar "$UNLESBAR" --rawfile quellen audit-quellen.txt \
  '{von: (if $von == "" then null else $von end), bis: $bis, ereignisse: $anzahl,
    unlesbare_zeilen: $unlesbar,
    quellen: [$quellen | split("\n")[] | select(length > 0) | split("/") | last]}' > audit.zeitraum.json
rm audit-quellen.txt
cp "$AUDIT/audit-richtlinie.yaml" audit-richtlinie.yaml || { echo "Audit-Richtlinie fehlt in der Abschrift"; exit 2; }
echo "Audit-Auszug: $(jq -r '"\(.ereignisse) Ereignisse von \(.von // "Anfang") bis \(.bis)"' audit.zeitraum.json)"

# 4. Alles ins Belegarchiv: Belegzettel, Rohbelege und der Katalog, nach dem geprüft wurde
FEHLER=0
ABGELEGT=0
for DATEI in *; do
  if ablegen "$DATEI" "$LAUF/$DATEI"; then
    ABGELEGT=$((ABGELEGT + 1))
  else
    echo "Ablage gescheitert: $DATEI"
    FEHLER=1
  fi
done
echo "Abgelegt: $ABGELEGT Dateien unter $ARCHIV/$LAUF/"
if [ "$FEHLER" -ne 0 ]; then
  echo "Kein Journalblatt: Ablage unvollständig"
  exit 1
fi

# 5. Das Journalblatt: Seitennummer, Übertrag (Fingerabdruck des vorigen Blatts) und
# der Fingerabdruck jeder Datei dieses Gangs – gesiegelt mit dem Schlüssel des Sammlers.
sha256sum -- * > "$HOME/inhalt.txt"
jq -n --argjson nummer "$NUMMER" --arg gang "$LAUF" --arg zeitpunkt "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
  --arg von "$VON" --arg ausgabe "$PRUEFHANDBUCH" --argjson vorgaenger "$VORGAENGER" \
  --rawfile inhalt "$HOME/inhalt.txt" \
  '{format: "pruefhandbuch/journal/v1", nummer: $nummer, gang: $gang, zeitpunkt: $zeitpunkt,
    erhoben_von: $von, pruefhandbuch: $ausgabe, vorgaenger: $vorgaenger,
    dateien: [$inhalt | split("\n")[] | select(length > 0)
              | capture("^(?<sha256>[0-9a-f]{64})  (?<datei>.+)$") | {datei, sha256}]}' > journal.json
cosign signing-config create --out "$HOME/ohne-dienste.json" > "$HOME/siegel.log" 2>&1 \
  && cosign sign-blob --key "$SIEGEL" --signing-config "$HOME/ohne-dienste.json" \
       --bundle journal.json.sigstore.json journal.json >> "$HOME/siegel.log" 2>&1 \
  || { cat "$HOME/siegel.log"; echo "Siegel gescheitert"; exit 1; }
jq -n --argjson nummer "$NUMMER" --arg gang "$LAUF" --arg sha "$(sha256sum journal.json | cut -d ' ' -f 1)" \
  --arg audit_bis "$AUDIT_BIS" \
  '{nummer: $nummer, gang: $gang, sha256: $sha, audit_bis: $audit_bis}' > "$HOME/kopf.json"
ablegen journal.json "$LAUF/journal.json" \
  && ablegen journal.json.sigstore.json "$LAUF/journal.json.sigstore.json" \
  && ablegen "$HOME/kopf.json" kette/kopf.json \
  || { echo "Journalblatt $NUMMER nicht abgelegt"; exit 1; }
echo "Journalblatt $NUMMER abgelegt, Übertrag: $(jq -r '.sha256 // "keiner (erstes Blatt)"' <<< "$VORGAENGER")"
