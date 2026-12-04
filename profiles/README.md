# Layer 1: RHEL 9 CIS assessment and remediation

Self-contained content that follows the design of the Ansible TMM solution guide
["RHEL 9 STIG and CIS Compliance Scanning"](https://ansible-tmm.github.io/solution-guides/README-STIG-CIS-compliance).
The guide's own code is not public; this layer was built from public Red Hat
content to match its documented design and will be replaced by the authors'
code if it is published. Provenance, versions and the mapping to the guide's
names are in [`docs/use-cases/boh-openscap-l2.md`](../docs/use-cases/boh-openscap-l2.md).

Nothing here depends on the Layer 2 workflow in `playbooks/` and `roles/`. A
customer can use this directory alone.

## Layout

```text
profiles/
├── ee/                         # one execution environment for both profiles
│   ├── execution-environment.yml
│   ├── requirements.yml
│   ├── centos-stream-9.repo
│   └── RPM-GPG-KEY-centosofficial
├── rhel9-cis-l1/               # CIS Level 1 Server
│   ├── install.yml             # registers the job templates
│   ├── assessment.yml          # Assessment job template playbook
│   ├── remediation.yml         # Remediation job template playbook
│   └── collections/ansible_collections/autolab/compliance_rhel9_cis_l1/
└── rhel9-cis-l2/               # CIS Level 2 Server (same structure)
```

The two collections are identical apart from the profile identity; a unit test
(`tests/test_cis_compliance.py`) enforces that. Each collection's README lists
its variables and the findings format.

| Profile | XCCDF profile | SSG playbook | Rules (SSG 0.1.82) |
| --- | --- | --- | --- |
| L1 Server | `xccdf_org.ssgproject.content_profile_cis_server_l1` | `rhel9-playbook-cis_server_l1.yml` | 295 |
| L2 Server | `xccdf_org.ssgproject.content_profile_cis` | `rhel9-playbook-cis.yml` | 401 |

## 1. Build the execution environment

Build on an x86_64-capable external device with `ansible-builder` v3 and Podman
(on Apple silicon, build for `linux/amd64`). Never build on the AAP host.

Prerequisites: a `registry.redhat.io` login, CentOS Stream 9 mirrors reachable,
and an Automation Hub token for certified `ansible.posix`, stored in a private
file outside Git (for example `~/.config/auto-lab/automation-hub-token`, mode 0600).

```bash
podman login registry.redhat.io
cd profiles/ee
ansible-builder create -f execution-environment.yml --output-filename Containerfile
podman build --platform linux/amd64 -f context/Containerfile -t compliance-cis-rhel9:latest \
  --build-arg ANSIBLE_GALAXY_SERVER_LIST=certified,galaxy \
  --build-arg ANSIBLE_GALAXY_SERVER_CERTIFIED_URL=https://console.redhat.com/api/automation-hub/content/published/ \
  --build-arg ANSIBLE_GALAXY_SERVER_CERTIFIED_AUTH_URL=https://sso.redhat.com/auth/realms/redhat-external/protocol/openid-connect/token \
  --build-arg ANSIBLE_GALAXY_SERVER_CERTIFIED_TOKEN="$(cat ~/.config/auto-lab/automation-hub-token)" \
  --build-arg ANSIBLE_GALAXY_SERVER_GALAXY_URL=https://galaxy.ansible.com/ \
  context
```

The token exists only in the discarded galaxy build stage. After building, remove
dangling intermediate images (`podman image prune`) and confirm that
`podman history --no-trunc compliance-cis-rhel9:latest` does not contain it.

The build fails if the SSG datastream, either CIS playbook, `autotailor` or the
two collections are missing. CentOS Stream mirrors keep only current packages, so
a pinned version can disappear; update the pins deliberately and re-run
`install.yml` with the new `ssg_version`.

## 2. Push to a registry and register the EE

```bash
podman login <private-hub>
podman push compliance-cis-rhel9:latest <private-hub>/compliance-cis-rhel9:<tag>
```

On macOS with a Podman machine, the client's Go TLS stack can reject a lab
certificate with "x509: certificate is not standards compliant" even when its CA is
trusted. Keep verification on: install the CA in the machine
(`/etc/containers/certs.d/<private-hub>/ca.crt`) and run `podman login` and
`podman push` inside it with `podman machine ssh <machine>`. Images built through
the Podman client live in the same rootless storage there.

Register it in Controller as an execution environment pinned by digest, with a
Container Registry credential if the hub requires authentication.

## 3. Register the job templates with `install.yml`

Following the guide: create a temporary job template that runs
`profiles/rhel9-cis-l2/install.yml` (and the L1 one) from the Project, in an EE that
contains `ansible.controller` (the supported EE does). Attach a **Red Hat Ansible
Automation Platform** credential holding the Controller URL and a token. Do not pass
tokens as extra vars; Controller stores extra vars in the job details. Enable
prompting for variables, then launch with:

```yaml
compliance_install_organization: <organization>
compliance_install_project: <project name>
compliance_install_inventory: <inventory>
compliance_install_credentials: [<machine credential>]
compliance_install_execution_environment: <EE name>
compliance_install_ssg_version: '0.1.82'
# optional: compliance_install_scm_url / compliance_install_scm_branch to create the project
```

It creates `CIS L2 Server | Assessment` and `CIS L2 Server | Remediation` (L1
likewise). Delete the temporary job template afterwards. Re-run `install.yml`
after an EE rebuild changes the SSG version.

## 4. Use

- **Assessment** (read-only for configuration): launch against the target hosts.
  Findings: `/tmp/compliance-results/<host>-findings.ndjson` in the job's EE, plus
  a persistent copy when `compliance_publish_host` is set. Optional per-host
  tailoring: `compliance_tailoring` (autotailor JSON).
- **Remediation**: launch with `job_tags` set to rule IDs from the findings
  (`rule_id`), and `skip_tags` for rules that must not change. Review the
  [lockout notes](../docs/use-cases/boh-openscap-l2.md#lockout-safety) first;
  rules flagged `reboot_required` take effect only after a reboot.
- **Drift detection**: schedule the Assessment job template.
