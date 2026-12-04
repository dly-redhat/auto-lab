# Bank of Hawaii: CIS Level 2 Server compliance with OpenSCAP

Status: built on branch `boh/cis-compliance`; Controller deployment and live runs
pending (see [Build status](#build-status)). Spec agreed with the user on
2026-12-04; this document records those decisions and is updated as work proceeds.

## Goal

Show the customer an agentless, auditable CIS compliance loop on RHEL 9 in
Ansible Automation Platform, in two layers:

1. **Layer 1** reproduces the published Ansible TMM solution guide
   ["RHEL 9 STIG and CIS Compliance Scanning"](https://ansible-tmm.github.io/solution-guides/README-STIG-CIS-compliance)
   for the two CIS profiles, so the customer's PoC can follow the guide.
2. **Layer 2** is our addition: it wraps the Layer 1 job templates without
   editing them and adds profile choice, exceptions in Git, approval, reboot
   handling, before/after reporting, and a drift schedule.

Scope: `rhel_standard` only (libvirt domain `aap-demo-rhel-standard`, 4 GiB).
`rhel_exception` keeps running but is not a CIS target. Nothing new is installed
on the M5 host itself.

## Decisions

| Topic | Decision |
| --- | --- |
| Profile | Workflow survey chooses CIS Level 1 Server or Level 2 Server; default Level 2 |
| Guide code | Not public (see [Provenance](#provenance)). Layer 1 is built by us from public Red Hat content following the guide's documented design, and will be replaced by the authors' code if it is published |
| Naming | Our own namespace `autolab.*`; folder layout follows the guide (`profiles/rhel9-cis-l1`, `profiles/rhel9-cis-l2`) |
| Execution environment | One image, `compliance-cis-rhel9`, for both profiles (the guide uses one per profile) |
| Tailoring | Exceptions become an autotailor JSON tailoring file, passed to `oscap --tailoring-file`. Excepted rules are also passed as `skip_tags` to remediation |
| Exception states | Classified from the NDJSON findings; expired, pending or revoked records are `exception_review_required`, never a pass |
| Remediation scope | `job_tags` = rule IDs the operator selected that are failing, have an SSG Ansible task and have no exception; `skip_tags` = excepted rules plus the lockout guard |
| API launch | Layer 2 launches the Layer 1 job templates through the Controller API, because a workflow cannot set `job_tags`/`skip_tags` or branch on a survey answer. A dedicated user with execute-only access does the launching |
| Credentials | Controller tokens live only in "Red Hat Ansible Automation Platform" credentials created with an empty secret; the user pastes the token in the UI. `install.yml` never takes a token as an extra var |
| Banner | Remediation passes the existing banner text as `cis_banner_text` so the SSG banner rule and the existing banner demo agree |
| Lockout guard | See [Lockout safety](#lockout-safety) |
| Snapshot | Keep `cis-baseline` (2026-11-16). The user takes `cis-baseline-2026-12` before the first remediation |
| Controller config | Separate playbook for CIS objects; the existing `configure_controller.yml` is not rerun because its pinned revision differs from the live project |

## Provenance

Recorded 2026-12-04.

| Item | Value |
| --- | --- |
| Guide page | `README-STIG-CIS-compliance.md` in `github.com/ansible-tmm/solution-guides`, commit `b77de26689a9540b2ffa9464a2be45108ef89b17` (2026-12-02); page front matter `last_verified: 2026-10-20` |
| Guide code | The guide describes `profiles/rhel9-stig`, `profiles/rhel9-cis-l1` and `profiles/rhel9-cis-l2` with collections, EE definitions and `install.yml`. None of these exist in that repository or its history, and the guide links no other source |
| SCAP Security Guide | `scap-security-guide-0.1.82-1.el9` (CentOS Stream 9) |
| OpenSCAP | `openscap-scanner-1.3.16-1.el9`, `openscap-utils-1.3.16-1.el9` (CentOS Stream 9) |
| `ansible.posix` | 2.2.0, Red Hat certified (Automation Hub) |
| `community.general` | 11.4.10 (Ansible Galaxy); see [Dependencies](#dependencies) |
| EE base image | `registry.redhat.io/ansible-automation-platform-27/ee-minimal-rhel9` — digest recorded at build |
| EE image | `compliance-cis-rhel9` — digest recorded after push |

### Mapping to the guide's names

| Guide | This repository |
| --- | --- |
| `security.compliance_rhel9_cis_l1` | `autolab.compliance_rhel9_cis_l1` |
| `security.compliance_rhel9_cis_l2` | `autolab.compliance_rhel9_cis_l2` |
| `profiles/rhel9-cis-l1/ee/`, `profiles/rhel9-cis-l2/ee/` | `profiles/ee/` (shared) |
| `install.yml` per profile | `profiles/rhel9-cis-l1/install.yml`, `profiles/rhel9-cis-l2/install.yml` |
| `normalize_xccdf` module | `autolab.compliance_rhel9_cis_l*.normalize_xccdf` |
| `/tmp/compliance-results/<host>-findings.ndjson` | same path, plus a persistent copy (see below) |

### Where Layer 1 differs from the guide's description

- One shared EE instead of one per profile.
- Collections are loaded from the playbook-adjacent `collections/` directory in Git
  rather than baked into the EE, so a Project sync updates them.
- The guide keeps findings only on the execution node. On Controller that is the
  job's container, which is removed after the job, so Layer 1 can also copy the
  NDJSON to an inventory host (`compliance_publish_host`).
- `ssg_version` is enforced: the assessment fails if the EE's SSG differs from the
  version registered on the job template.
- Remediation rejects job tags that are not remediable rule IDs (for example
  `medium_severity`), as well as an empty tag list.
- Rule counts differ from the guide's (~195 L1, ~262 L2): SSG 0.1.82 selects 295
  rules for L1 Server and 401 for L2 Server, so the guide was likely written
  against older content.

## Public reference for the customer

The guide's code is not public. The closest public, runnable example is
[`ansible/product-demos`, `linux/`](https://github.com/ansible/product-demos/tree/main/linux)
(checked at commit `90dea07`, 2026-11-20): a "Compliance Workflow" that runs an
OpenSCAP report for a chosen profile, refreshes an AWS inventory, and enforces
the profile with the `RedHatOfficial.rhel9_cis` role
(`linux/remediate_out_of_compliance.yml`).

| | product-demos | This build |
| --- | --- | --- |
| Remediation scope | Whole profile via the RedHatOfficial role | Only selected, failing rule IDs, via SSG playbook tags |
| Exceptions | None | Git records, tailoring, expiry and review states |
| Approval | None | Approval node before remediation |
| Reports | `oscap --report` HTML served by httpd installed on the target | NDJSON findings and an HTML/JSON report served by the existing lab report viewer; no httpd on targets |
| Inventory | AWS dynamic inventory and EC2 tags | Static lab inventory, no AWS |
| Lockout guard | Not present in that commit | Always-on `skip_tags` guard |

## Architecture

```text
Workflow "Auto Lab | CIS compliance" (survey: profile, rule IDs to remediate)
  validate ─▶ assess ─▶ classify ─▶ report ─▶ APPROVAL ─▶ remediate ─▶ reboot ─▶ rescan ─▶ report
     │          │                                            │                     │
     │          └─ API launch ─▶ "CIS L2 Server | Assessment"  (Layer 1) ◀─────────┘
     │                                                       └─ API launch ─▶ "CIS L2 Server | Remediation" (Layer 1)
     └─ reads exceptions/cis/*.yml and the SSG datastream
```

| Node | Job template | Playbook | EE |
| --- | --- | --- | --- |
| validate | Auto Lab \| CIS validate exceptions | `playbooks/cis_validate.yml` | compliance-cis-rhel9 |
| assess, rescan | Auto Lab \| CIS assess | `playbooks/cis_assess.yml` | supported (pinned) |
| classify | Auto Lab \| CIS classify findings | `playbooks/cis_classify.yml` | supported |
| report (twice) | Auto Lab \| CIS report | `playbooks/cis_report.yml` | supported |
| remediate | Auto Lab \| CIS remediate | `playbooks/cis_remediate.yml` | supported |
| reboot | Auto Lab \| CIS reboot if needed | `playbooks/cis_reboot.yml` | supported |

Data moves between nodes as workflow artifacts (`set_stats`): `cis_validation`
(tailoring and exception summary), `cis_assessments` (Layer 1 job IDs and
published findings), `cis_plan` (job/skip tags, reboot flag), `cis_remediation`.

### Layer 1 (`profiles/`)

See [`profiles/README.md`](../../profiles/README.md) for build, registration and
standalone use. Assessment: install `openscap-scanner` only if missing, copy the
datastream (and tailoring file), run `oscap xccdf eval` (exit 0 and 2 are both
valid), fetch results, remove the scanner again if this run installed it,
normalize to NDJSON. Remediation: guard the tags, then import the SSG playbook
unchanged.

### Exceptions (`exceptions/cis/`)

One YAML file per exception, named `<id>.yml`, using the same model as the SNMP
exception demo (`roles/compliance_exceptions`), generalized to accept any rule ID
in the selected profile's catalog.

| Field | Meaning |
| --- | --- |
| `id` | Record ID, also the file name |
| `profile` | `cis_server_l1` or `cis_server_l2` |
| `control` | SSG rule ID, as in the findings and remediation tags (for example `partition_for_var`) |
| `host` or `group` | Scope: exactly one inventory host or group |
| `status` | `approved`, `pending` or `revoked` |
| `kind` | `waiver` |
| `allowed_deviation` | What may differ from the rule |
| `reason` | Why |
| `approved_by`, `ticket` | Approval reference |
| `expires` | Quoted `YYYY-MM-DD`; valid through that UTC date |

Validation runs before every assessment: unknown fields, unknown rule IDs for the
profile, unknown hosts or groups, bad dates, duplicate IDs or a file name that does
not match the ID fail the workflow. Only approved, unexpired records are tailored
out; other records leave the rule scanned and report `exception_review_required`.

Seed record: `BOH-CIS-EXC-001`, `partition_for_var` on `rhel_standard` (L2 only).

### Report states

`pass` (pass or fixed), `fail`, `approved_exception`, `exception_review_required`,
`not_applicable`, `unknown` (error, not checked, not selected without an exception,
or missing from the scan). Every expected host appears; a host without findings is
shown as NO EVIDENCE. Reports are written to
`rhel_standard:/var/tmp/auto-lab-reports/<workflow job id>/` as
`cis-report-assessment.{html,json}` (before approval) and
`cis-report-before-after.{html,json}` (after the rescan), and are served by the
existing report viewer on port 8080.

## Lockout safety

The user asked to pass `sudo_require_authentication`, `sudo_remove_nopasswd`,
`sudo_remove_no_authenticate` and `accounts_password_set_max_life_existing` as
`false`. Those are rule on/off variables of the RedHatOfficial roles. The SSG
playbooks used here have no such variables (checked in SSG 0.1.82; neither
playbook defines them), so passing them would change nothing. The equivalent
control is tags: the guard list is always added to `skip_tags`.

| Guard entry | In SSG 0.1.82 CIS L2 | Why |
| --- | --- | --- |
| `sudo_remove_nopasswd` | yes | AAP's account `aapdemo` uses `NOPASSWD:ALL` sudo with no become password |
| `sudo_remove_no_authenticate` | yes | Same sudo path |
| `accounts_password_set_max_life_existing` | yes | Would age the existing account's password; an expired password blocks key-based SSH logins |
| `sudo_require_authentication` | no | Kept for parity with the request; harmless as a tag |

Other rules reviewed against the observed state of `rhel_standard` (2026-12-04:
`aapdemo` UID 1000, ed25519 key, `NOPASSWD:ALL`, password never expires,
firewalld inactive, SELinux enforcing, crypto policy DEFAULT, no authselect profile):

| Rules | Risk here | Handling |
| --- | --- | --- |
| `service_firewalld_enabled`, `package_firewalld_installed`, `firewalld_loopback_*` | SSH stays allowed by the default zone, but the report viewer on port 8080 would be blocked | Not selected for the demo; open question |
| `enable_authselect`, `accounts_password_pam_*`, faillock rules | Rewrites PAM; key auth and NOPASSWD sudo are unaffected in principle | Not selected for the demo; test separately |
| `configure_custom_crypto_policy_cis` | ed25519 keys remain allowed | Not selected for the demo |
| `sshd_set_idle_timeout`, `sshd_set_keepalive`, `sshd_set_max*` | Can drop idle sessions; not a lockout | Not selected for the demo |
| `no_shelllogin_for_systemaccounts`, `no_password_auth_for_systemaccounts` | `aapdemo` is UID 1000, not a system account | None needed |
| `grub2_*`, `selinux_state` | Need a reboot; reboot node handles it | Reboot only when a selected rule requires it |

If remediation ever locks AAP out (SSH, sudo, boot, kernel), stop and report;
recover only through the `cis-baseline-2026-12` snapshot under the user's control.

## Dependencies

| Content | Source | Why |
| --- | --- | --- |
| `scap-security-guide`, `openscap-scanner`, `openscap-utils` | CentOS Stream 9 at build time, GPG-checked with the CentOS official key (`99DB 70FA E1D7 CE22 7FB6 4882 05B5 55B3 8483 C65D`) | Guide's documented approach; `autotailor` is in `openscap-utils` (which also pulls `rpm-build` and `rpmdevtools`) |
| `ansible.posix` 2.2.0 | Red Hat certified Automation Hub | SSG playbooks use `ansible.posix.sysctl` and `ansible.posix.mount` |
| `community.general` 11.4.10 | Ansible Galaxy | The unmodified SSG playbooks call `community.general.ini_file` (19 tasks in each CIS playbook). No certified collection provides that FQCN. 11.4.x is the newest line supporting ansible-core 2.16 (12.x needs 2.17) |
| `ansible.controller` 4.8.6 | Already in the pinned supported EE | Layer 2 launch steps and `install.yml` run in that EE, so it is not added to the CIS EE |

## Measurements

Scan memory on `rhel_standard` for L1 and L2: pending live runs.

## Demo runbook

Pending Controller deployment; added after the first verified run.

## Build status

| Step | State |
| --- | --- |
| Layer 1 collections, `install.yml`, EE definition | Written |
| Exception model generalization (SNMP demo unchanged) | Written, unit-tested |
| Layer 2 roles, playbooks, inventory group, seed exception | Written, unit-tested |
| Controller configuration | Pending |
| EE build and push | Pending user registry logins |
| Live assessment, memory measurement | Pending push and Project sync |
| Remediation | Stopped by agreement until `cis-baseline-2026-12` exists |
