# METADATA
# title: K-01 Container laufen nicht privilegiert
# description: Jeder Container eines Deployments hat securityContext.privileged ausdrücklich auf false.
# custom:
#   kontrolle: K-01
package k01

deny contains meldung if {
	input.kind == "Deployment"
	some container in input.spec.template.spec.containers
	not container.securityContext.privileged == false
	meldung := sprintf("K-01: Container %q im Deployment %q hat privileged nicht ausdrücklich auf false", [container.name, input.metadata.name])
}
