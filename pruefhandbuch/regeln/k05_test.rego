package k05_test

import data.k05

deployment(image) := {
	"kind": "Deployment",
	"metadata": {"name": "probe"},
	"spec": {"template": {"spec": {"containers": [{"name": "app", "image": image}]}}},
}

test_tag_wird_abgelehnt if {
	count(k05.deny) == 1 with input as deployment("werk1:5000/kontobuch:latest")
}

test_digest_ist_erlaubt if {
	count(k05.deny) == 0 with input as deployment("werk1:5000/kontobuch@sha256:53b56f9c729c6dbca8daf29e183fed984fc6bc8d961f36d4d8c9ba358adf5de3")
}

test_tag_und_digest_ist_erlaubt if {
	count(k05.deny) == 0 with input as deployment("werk1:5000/kontobuch:latest@sha256:53b56f9c729c6dbca8daf29e183fed984fc6bc8d961f36d4d8c9ba358adf5de3")
}
