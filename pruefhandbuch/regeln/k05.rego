# METADATA
# title: K-05 Images sind per Digest festgelegt
# description: Jeder Container eines Deployments nennt sein Image mit @sha256:<digest>.
# custom:
#   kontrolle: K-05
package k05

deny contains meldung if {
	input.kind == "Deployment"
	some container in input.spec.template.spec.containers
	not contains(container.image, "@sha256:")
	meldung := sprintf("K-05: Container %q im Deployment %q hat kein Image mit Digest: %s", [container.name, input.metadata.name, container.image])
}
