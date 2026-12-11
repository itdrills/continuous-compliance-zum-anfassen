package k03_test

import data.k03

deployment(container) := {
	"kind": "Deployment",
	"metadata": {"name": "probe"},
	"spec": {"template": {"spec": {"containers": [container]}}},
}

test_ohne_resources_wird_abgelehnt if {
	count(k03.deny) == 1 with input as deployment({"name": "app"})
}

test_nur_cpu_limit_wird_abgelehnt if {
	count(k03.deny) == 1 with input as deployment({"name": "app", "resources": {"limits": {"cpu": "500m"}}})
}

test_speichergrenze_ist_erlaubt if {
	count(k03.deny) == 0 with input as deployment({"name": "app", "resources": {"limits": {"memory": "256Mi"}}})
}
