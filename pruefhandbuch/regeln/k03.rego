# METADATA
# title: K-03 Container haben eine Speichergrenze
# description: Jeder Container eines Deployments hat resources.limits.memory.
# custom:
#   kontrolle: K-03
package k03

deny contains meldung if {
	input.kind == "Deployment"
	some container in input.spec.template.spec.containers
	not container.resources.limits.memory
	meldung := sprintf("K-03: Container %q im Deployment %q hat keine Speichergrenze (resources.limits.memory)", [container.name, input.metadata.name])
}
