# METADATA
# title: K-02 Container laufen nicht als root
# description: Jeder Container eines Deployments hat securityContext.runAsNonRoot auf true.
# custom:
#   kontrolle: K-02
package k02

deny contains meldung if {
	input.kind == "Deployment"
	some container in input.spec.template.spec.containers
	not container.securityContext.runAsNonRoot == true
	meldung := sprintf("K-02: Container %q im Deployment %q hat runAsNonRoot nicht auf true", [container.name, input.metadata.name])
}
