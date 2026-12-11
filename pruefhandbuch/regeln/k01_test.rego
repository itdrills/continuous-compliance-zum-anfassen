package k01_test

import data.k01

deployment(container) := {
	"kind": "Deployment",
	"metadata": {"name": "probe"},
	"spec": {"template": {"spec": {"containers": [container]}}},
}

test_privilegiert_wird_abgelehnt if {
	count(k01.deny) == 1 with input as deployment({"name": "app", "securityContext": {"privileged": true}})
}

test_ohne_angabe_wird_abgelehnt if {
	count(k01.deny) == 1 with input as deployment({"name": "app"})
}

test_ausdruecklich_false_ist_erlaubt if {
	count(k01.deny) == 0 with input as deployment({"name": "app", "securityContext": {"privileged": false}})
}

test_zweiter_container_wird_geprueft if {
	eingabe := {
		"kind": "Deployment",
		"metadata": {"name": "probe"},
		"spec": {"template": {"spec": {"containers": [
			{"name": "app", "securityContext": {"privileged": false}},
			{"name": "helfer", "securityContext": {"privileged": true}},
		]}}},
	}
	k01.deny == {"K-01: Container \"helfer\" im Deployment \"probe\" hat privileged nicht ausdrücklich auf false"} with input as eingabe
}

test_andere_arten_werden_ignoriert if {
	count(k01.deny) == 0 with input as {"kind": "Service", "metadata": {"name": "probe"}}
}
