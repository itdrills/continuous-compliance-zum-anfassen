package k02_test

import data.k02

deployment(container) := {
	"kind": "Deployment",
	"metadata": {"name": "probe"},
	"spec": {"template": {"spec": {"containers": [container]}}},
}

test_ohne_angabe_wird_abgelehnt if {
	count(k02.deny) == 1 with input as deployment({"name": "app"})
}

test_false_wird_abgelehnt if {
	count(k02.deny) == 1 with input as deployment({"name": "app", "securityContext": {"runAsNonRoot": false}})
}

test_true_ist_erlaubt if {
	count(k02.deny) == 0 with input as deployment({"name": "app", "securityContext": {"runAsNonRoot": true}})
}
