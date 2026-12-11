# Befund einer Kyverno-Richtlinie aus den PolicyReports (Nachweisformat v2).
# Aufruf: jq --arg p <richtlinie> -f befund.jq policyreports.json
# Gezählt werden die Ergebnisse aller Pods für die Richtlinie $p.
# skip = mit Passierschein (PolicyException) eingelassen: eine Abweichung,
# kein „erfüllt“. Ob sie genehmigt war, entscheidet der Bericht mit dem Ausnahmebuch.
[.items[] | select(.scope.kind == "Pod") | .results[]? | select(.policy == $p) | .result]
| {pass: map(select(. == "pass")) | length,
   fail: map(select(. == "fail")) | length,
   error: map(select(. == "error")) | length,
   skip: map(select(. == "skip")) | length}
| . + {status: (if .fail > 0 or .skip > 0 then "nicht_erfuellt"
                elif .error > 0 or .pass == 0 then "nicht_pruefbar"
                else "erfuellt" end)}
