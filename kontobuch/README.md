# Kontobuch

Kontobuch is the small booking service used in the hands-on course **Continuous Compliance: audit
evidence as code** (ITDrills). It is a fictional product: a Python web service (Flask, served by
gunicorn) that records bookings on accounts, packaged as a container image and a Helm chart and
delivered by a Forgejo Actions pipeline.

> **Warning:** Kontobuch started **deliberately insecure** (0.1.0, day 0). The controls written in
> the course are meant to find its flaws. Do not run it outside a lab.

This folder holds the state at the end of the course: **app 0.2.0, chart 0.3.1** (day 16).

## Flaws and their status at the end of the course

| Flaw | Control | Status |
|---|---|---|
| Container runs privileged | K-01 | fixed in 0.2.0 (day 4): `securityContext.privileged: false` |
| Container runs as root | K-02 | fixed in 0.2.0 (day 4): `USER 10001` in the `Dockerfile`, `runAsNonRoot: true` and `fsGroup: 10001` in the chart |
| No memory limit | K-03 | fixed in 0.2.0 (day 4); limit raised to 384Mi in chart 0.3.1 (day 16) |
| Mutable image tag `:latest` | K-05 | fixed in chart 0.3.0 (day 5): `image.digest`, the pipeline deploys by digest |
| Image not signed, no SBOM | K-11, K-13 | fixed on day 5: the pipeline signs the image and attaches a signed SPDX SBOM with Cosign |
| Pipeline deploys with the cluster admin kubeconfig | K-07 | **open** – the "master key" stays until the end of the course |

## Layout

```text
app.py                               the service
requirements.txt                     pinned Python dependencies
Dockerfile                           container image (non-root, UID 10001)
chart/                               Helm chart 0.3.1 (Deployment, Service as NodePort 30080, PVC)
.forgejo/workflows/ausliefern.yaml   pipeline: build, push, conftest, Trivy, Syft, Cosign, helm upgrade by digest
```

The pipeline needs two Forgejo secrets, `COSIGN_PRIVATE_KEY` and `COSIGN_PASSWORD` – create your own
key pair with `cosign generate-key-pair`. No key is included.

## API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/gesund` | health check with version |
| `POST` | `/buchungen` | create a booking: JSON `{"konto": "1200", "betrag": "250.00", "text": "..."}` |
| `GET` | `/buchungen` | list all bookings |
| `GET` | `/konten/<konto>/saldo` | balance of one account |

Amounts are decimal strings with at most two decimal places and are stored as integer cents in
SQLite (`KONTOBUCH_DB`, default `/daten/kontobuch.db`).
