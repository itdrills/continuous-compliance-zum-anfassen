# Continuous Compliance: audit evidence as code – companion repository

Code and configuration for the course **Continuous compliance: audit evidence as code** (German:
*Continuous Compliance: Nachweise als Code zum Anfassen*). The course proves compliance on every
commit instead of once a year: every control becomes a check command with an exit code, every result
becomes a piece of evidence that is stored immutably, chained, signed and described in OSCAL – and at
the end a job writes the assessment report.

- Course (English): https://itdrills.com/books/continuous-compliance
- Course (German): https://itdrills.de/buecher/continuous-compliance

No legal or audit advice. The control mapping (BSI C5, NIS2 Art. 21, ISO/IEC 27001 Annex A, CRA
Annex I, DORA) uses control IDs and short descriptions of our own; several mappings are marked as
interpretation in the catalog.

## Layout

The lab has two VMs: `werk1` (k3s server, Forgejo with Actions runner, zot registry, RustFS as
evidence store, all tools) and `werk2` (k3s agent running the product).

| Folder | Content |
|---|---|
| `kontobuch/` | the (fictional) product: a small Flask booking service, Dockerfile, Helm chart 0.3.1 and its delivery pipeline – see [kontobuch/README.md](kontobuch/README.md) |
| `pruefhandbuch/katalog.yaml` | the control catalog K-01 to K-15 with check command, expected exit code and mapping, release **0.11.2** |
| `pruefhandbuch/regeln/` | Rego rules for conftest (K-01, K-02, K-03, K-05) with `opa test` tests |
| `pruefhandbuch/kyverno/` | Kyverno `ValidatingPolicy` resources (K-01, K-02, K-03, K-05) and `kyverno test` fixtures |
| `pruefhandbuch/sammler/` | the evidence collector: `sammeln.sh`, `befund.jq` (evidence format v2), `Containerfile`, CronJob and RBAC (`sammler.yaml`) |
| `pruefhandbuch/kette/pruefen.sh` | the hash-chain checker (journal sheets, signatures, bookmark) |
| `pruefhandbuch/waechter/` | the drift watcher CronJob for K-14 |
| `pruefhandbuch/oscal/` | trestle workspace: translators `katalog_nach_oscal.py`, `umsetzung_nach_oscal.py`, `nachweise_nach_oscal.py`, the report writer `bericht.py`, profile `cra`, and the generated catalog and component definition |
| `pruefhandbuch/ausnahmen.yaml` | the exception register (A-01 open, A-02 and A-03 ended) |
| `pruefhandbuch/.forgejo/workflows/` | `pruefen.yaml` (checks the handbook itself) and `bericht.yaml` (writes, signs and stores the assessment report) |
| `pruefhandbuch/schluessel/kontobuch.pub` | public Cosign key of the lab pipeline (as printed in the course) |
| `lab/werk1/` | configuration files used in the course: k3s config and audit policy, registries, zot, Forgejo, systemd units, Kyverno Helm values |
| `lab/rustfs-policies/` | RustFS access policies for the collector, the report job and the auditor |

The files here are the **final state** after day 16. The course builds every release step by step
(handbook 0.1.0 to 0.11.2, Kontobuch 0.1.0 to chart 0.3.1) and shows the real output from the lab,
so the files alone are not a ready-made setup. Identifiers, messages and file names are in German,
as in the course. Addresses (`172.16.0.x`, `werk1:3000`, `werk1:5000`, `werk1:9000`) are examples.

`oscal/catalogs/kontrollkatalog/catalog.json` and `oscal/component-definitions/regeln/component-definition.json`
are generated from `katalog.yaml` and the rules with compliance-trestle 5.2.2; the pipeline regenerates
them and fails if they differ.

## This is lab code, not production

Known limits, all discussed in the course:

- The collector images (`sammler` 0.1.0–0.5.0) were built by hand and are **not signed**.
- The Forgejo runner uses a copy of the cluster admin kubeconfig (the "master key", K-07 stays
  *not checkable*); separate identities per job are left as an outlook.
- No TLS inside the lab, no Rekor/TSA for Cosign (`--insecure-ignore-tlog`), single-node RustFS.
- Kyverno 1.20.0 kept applying a `PolicyException` that expired while loaded (measured on day 13);
  K-15 reports expired exceptions independently.

## Not included

- **No keys, passwords or tokens.** Create your own Cosign key pairs (`kontobuch`, `sammler`,
  `revision`) and put the public keys into `pruefhandbuch/schluessel/` as `kontobuch.pub`,
  `sammler.pub` and `revision.pub`; the private keys belong in Forgejo secrets
  (`COSIGN_PRIVATE_KEY`, `COSIGN_PASSWORD`, `SIEGEL_REVISION`, `SIEGEL_PASSWORT`,
  `BERICHTER_GEHEIMNIS`) and Kubernetes secrets (`sammler-archiv`, `sammler-siegel`).
  `sammler.pub` and `revision.pub` of the lab are not printed in the course and are not included.
- `/etc/rustfs/rustfs.env` (contains the RustFS admin credentials) and the runner configuration
  (instance-specific runner IDs and token files).
- `pruefhandbuch/sammler/tests/policyreports-blatt33.json` – the calibration sample is a real policy
  report copied from the lab's evidence store on day 16. Copy one from your own store; until then the
  pipeline step "Befundregel geeicht" fails.
- The passes `ausnahmen/a02-werkzeug.yaml` and `ausnahmen/a03-analyse.yaml`: ended exceptions are
  deleted from the repository (day 13/16); their register entries remain.
- Collected evidence, journal sheets, assessment results and reports – you produce them yourself.

## Versions (lab run 2026-12-08 to 2026-12-10)

Ubuntu 24.04.5 · k3s v1.37.3+k3s1 · Helm v4.3.3 · Forgejo 17.0.2 · Forgejo Runner v13.3.0 ·
zot v2.1.24 · RustFS 1.0.7 · rc 0.1.38 · Podman 4.9.3 · OPA v1.23.0 · conftest v0.71.1 ·
Kyverno v1.20.0 (chart 3.10.0) · Kyverno CLI v1.20.0 · Trivy 0.77.0 · Syft 1.57.2 · Cosign v3.1.6 ·
compliance-trestle 5.2.2 · oscal-cli 3.2.0 · OpenJDK 21 · yq 3.1.0 (kislyuk) · jq 1.7 ·
Python 3.13 (python:3.13-slim) · Flask 3.1.3 · Gunicorn 27.0.1 · Debian 13 slim (collector)

## Author

Thomas Zachmann – [itdrills.de](https://itdrills.de) / [itdrills.com](https://itdrills.com)

## License

MIT
