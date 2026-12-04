# CIS Level 2 Server compliance with OpenSCAP

Status: demo-ready on branch `cis/compliance` (commit `e81e773` in Controller); the full
runbook below ran end to end on 2026-12-04 (see [Build status](#build-status)). Spec agreed with the user on
2026-12-04; this document records those decisions and is updated as work proceeds.

## Goal

Show an agentless, auditable CIS compliance loop on RHEL 9 in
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
| Snapshot | Keep `cis-baseline` (2026-11-16). `cis-baseline-2026-12` (2026-12-04 13:15 EST, internal, taken while running) captures the demo-ready state after the verified runs; see [Resetting the demo](#resetting-the-demo) |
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
| EE base image | `registry.redhat.io/ansible-automation-platform-27/ee-minimal-rhel9@sha256:e5fbdcbf59c6d737139a342a66a5c14302be5ac50a4173d411d71afaf66c1460` (tag 2.16; ansible-core 2.16.20, RHEL 9.9) |
| EE image | `rhel-m5.lan/compliance-cis-rhel9@sha256:db46eb599864dc3678f9935f69ab7a4c52959919c79616d6bb11d384689e6c46` (tag 0.1.82-1, image ID `55df6a5f5233`) |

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

Seed record: `CIS-EXC-001`, `partition_for_var` on `rhel_standard` (L2 only).

### Report states

`pass` (pass or fixed), `fail`, `approved_exception`, `exception_review_required`,
`not_applicable`, `unknown` (error, not checked, not selected without an exception,
or missing from the scan). Every expected host appears; a host without findings is shown as NO EVIDENCE.

### Where the reports are and how to open them

Both reports live on `rhel_standard` under the existing report viewer's root
(`/var/tmp/auto-lab-reports`, served by `auto-lab-reports.service` on port 8080). The
CIS files use their own folders there; the security dashboard and CMDB reports in
their numbered folders are unaffected.

| Report | Path on `rhel_standard` | Written by |
| --- | --- | --- |
| Our report, before approval | `/var/tmp/auto-lab-reports/<workflow job id>/cis-report-assessment.html` (+ `.json`) | Layer 2 report node |
| Our report, before/after | `/var/tmp/auto-lab-reports/<workflow job id>/cis-report-before-after.html` (+ `.json`) | Layer 2 final report node |
| OpenSCAP native report | `/var/tmp/auto-lab-reports/cis-scans/<Layer 1 job id>/<host>-report.html` | Layer 1 assessment (one per host and scan) |
| Findings and tailoring | same folder: `<host>-findings.ndjson`, `<host>-tailoring.xml` | Layer 1 assessment |

The native report is generated in the EE with `oscap xccdf generate report` from the
fetched XCCDF results, not on the target. OpenSCAP 1.3.16 has no tailoring option for
report generation, and the native report lists evaluated rules only, so a rule
excluded by an approved exception does not appear in it (its header shows the
tailored profile ID). Our report lists that rule as `approved_exception` and links to
each scan's native report.

To open them during the demo, tunnel through M5 from the Mac (the guest is on the
NAT network):

```bash
ssh -N -L 8080:192.168.122.101:8080 diem@192.168.86.44
```

Then browse to `http://localhost:8080/<workflow job id>/cis-report-assessment.html`
(the job output of the report node prints the location). The native report link at the
top of each host section opens `../cis-scans/<job id>/<host>-report.html`.
`http://localhost:8080/` lists every report folder.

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
| `accounts_password_set_min_life_existing` | yes | Changes aging on existing accounts; skipped with its max-life sibling (user decision) |
| `sudo_require_authentication` | no | Kept for parity with the request; harmless as a tag |

Other rules reviewed against the observed state of `rhel_standard` (2026-12-04:
`aapdemo` UID 1000, ed25519 key, `NOPASSWD:ALL`, password never expires,
firewalld inactive, SELinux enforcing, crypto policy DEFAULT, no authselect profile):

| Rules | Risk here | Handling |
| --- | --- | --- |
| `service_firewalld_enabled`, `package_firewalld_installed`, `firewalld_loopback_*` | SSH stays allowed by the default zone; port 8080 is pre-opened permanently | Remediated normally, no exception (see below) |
| `enable_authselect`, `accounts_password_pam_*`, faillock rules | Rewrites PAM; key auth and NOPASSWD sudo are unaffected in principle | Not selected for the demo; test separately |
| `configure_custom_crypto_policy_cis` | ed25519 keys remain allowed | Not selected for the demo |
| `sshd_set_idle_timeout`, `sshd_set_keepalive`, `sshd_set_max*` | Can drop idle sessions; not a lockout | Not selected for the demo |
| `no_shelllogin_for_systemaccounts`, `no_password_auth_for_systemaccounts` | `aapdemo` is UID 1000, not a system account | None needed |
| `grub2_*`, `selinux_state` | Need a reboot; reboot node handles it. SELinux already Enforcing (2026-12-04 11:22 EST); the report viewer runs as `unconfined_service_t`, so the `http_cache_port_t` label on 8080 does not block it; no AVC denials this week | Reboot only when a selected rule requires it |

### Access to the Layer 1 job templates

Only administrators and the dedicated launcher user (`autolab-cis-launcher`) may
launch the four Layer 1 job templates. Operators run the Layer 2 workflow, and
approvers approve it. The workflow configuration stage fails if any other user or
team holds a role on those templates.

**Known limitation (accepted for the lab):** the remediation guard runs as tasks
tagged `always`. A direct launch of a Remediation job template with
`skip_tags=always` skips the guard, and with no `job_tags` would apply the whole SSG
playbook. The restricted access above is the mitigation.

### Report viewer and firewalld

The CIS firewalld rules (`package_firewalld_installed`, `service_firewalld_enabled`,
`firewalld_loopback_*`) are remediated normally with no exception. The
`security_dashboard` setup (on the `servicenow-cmdb` line, which runs the report
viewer) records a permanent firewalld rule for its port 8080. On 2026-12-04
firewalld was not installed on `rhel_standard`, so that setup installs the package,
leaving the service disabled, and writes the rule offline. Once CIS remediation
starts firewalld, the port is already open.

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

Measured 2026-12-04 on `rhel_standard` (2 vCPU, 4 GiB, 3.6 GiB visible), scans run from
the Mac through Navigator with `compliance-cis-rhel9:0.1.82-1`. Memory was sampled every
2 seconds over SSH, so peaks are approximate.

| Profile | Rules | Result counts | `oscap` time | Peak `oscap` RSS | Lowest MemAvailable |
| --- | --- | --- | --- | --- | --- |
| L1 Server | 295 | pass 150, fail 110, not applicable 35 | ~8 s | ~403 MiB | ~2.7 GiB (from ~3.1) |
| L2 Server, tailored (`CIS-EXC-001`) | 401 | fail 194, pass 170, not applicable 36, not selected 1 | ~10 s | ~375 MiB | ~2.7 GiB (from ~3.1) |

In L2, 184 of the failing rules have an SSG Ansible task and 64 are tagged
`reboot_required`. `sudo_remove_nopasswd` fails on this guest, so without the lockout
guard a broad remediation would remove AAP's passwordless sudo. A whole assessment job
takes about 1 minute 15 seconds from the Mac, mostly copying the 28 MB datastream and
installing and removing the scanner.

## Deployment

Everything runs from the external device; nothing is installed on the M5 host.
Steps marked **user** need the user's credentials or approval.

1. **user** `podman login registry.redhat.io`; store an Automation Hub offline token
   in a private file (mode 0600) outside Git.
2. Build `compliance-cis-rhel9` for `linux/amd64` as in
   [`profiles/README.md`](../../profiles/README.md); record the base and result digests.
3. Validate the EE through Navigator on the Mac: `oscap`/`autotailor` present,
   syntax-check of the remediation playbooks, and an assessment of `rhel_standard`
   (scanner installed and removed again; no configuration change). Measure scan memory.
4. **user** trust the lab CA for `rhel-m5.lan` in the Podman machine, `podman login
   rhel-m5.lan`; push the image to the private hub and record its digest.
5. **user** push the branch; note the reviewed commit SHA.
6. Bootstrap stage (with the private admin session, as for `configure_controller.yml`):

   ```bash
   ansible-navigator run playbooks/configure_cis_controller.yml -e @/run/aap-session/auth.json \
     -e aap_cis_stage=bootstrap -e aap_cis_revision=<sha> \
     -e aap_cis_ee_image=rhel-m5.lan/compliance-cis-rhel9@sha256:<digest>
   ```

7. **user** in the Controller UI: fill the hub registry password, and paste an admin
   token into `Auto Lab | CIS installer token`. Launch both
   `Auto Lab | CIS L* Server install (temporary)` job templates.
8. Re-run step 6 with `-e aap_cis_install_templates_state=absent` to delete the
   temporary templates, then with `-e aap_cis_stage=workflow`.
9. **user** set a password for `autolab-cis-launcher` in the UI, sign in as it once,
   create a token, paste it into `Auto Lab | CIS launcher token`, and clear the password
   if desired. Revoke the admin installer token.
10. **user** take the `cis-baseline-2026-12` snapshot before the first remediation.

## Demo runbook

Verified end to end on 2026-12-04: baseline workflow 220, break-and-fix workflow 247,
no-change rerun workflow 260 (project revision `e81e773`).

Before the demo: open the tunnel (`ssh -N -L 8080:192.168.122.101:8080 diem@192.168.86.44`)
and keep `http://localhost:8080/` open.

1. **Baseline.** Launch **Auto Lab | CIS compliance** with the defaults (CIS profile
   `cis_server_l2`, rules `banner_etc_issue_cis file_permissions_etc_issue`).
   - *validate* shows `partition_for_var` unselected by tailoring.
   - *assess* starts `CIS L2 Server | Assessment` as `autolab-cis-launcher` (open it from
     the Jobs list) on the tailored profile: 194 fail, 170 pass, 36 not applicable.
   - *classify* shows an empty `job_tags` list (both banner rules pass), `skip_tags` with
     `partition_for_var` and the lockout guard.
   - Open `http://localhost:8080/<workflow id>/cis-report-assessment.html`, then the
     *OpenSCAP report* link for the native report.
   - Approve: nothing is remediated, no reboot; the before/after report shows no change.
2. **Exception shown.** Show `exceptions/cis/CIS-EXC-001.yml` in Git and the report's
   exception table (approval reference, expiry, allowed deviation). The native report
   does not list the rule; our report shows it as `approved_exception`.
3. **Break the login banner.** Launch **Auto Lab | Seed intentional drift - admin only**
   with extra vars:

   ```yaml
   demo_drift_allowed: true
   demo_drift_control: console_login_banner
   demo_drift_text: "\\S\nKernel \\r on an \\m\n"
   ```

   This writes OS details into `/etc/issue` (and mode 0600, which CIS accepts as
   stricter than 0644).
4. **Rescan fails.** Launch the CIS workflow again with the defaults.
   `banner_etc_issue_cis` is `fail` (195 fail); *classify* lists it as the only `job_tags`
   entry and reports `file_permissions_etc_issue` as not failing.
5. **Approve.** An approver opens the pending approval, checks the pre-remediation report
   and the classify output, and approves.
6. **Remediate.** `CIS L2 Server | Remediation` runs as `autolab-cis-launcher` with
   `job_tags=banner_etc_issue_cis`, the skip list, and `cis_banner_text` set to the existing
   banner text. No reboot is needed.
7. **Rescan passes.** The final `cis-report-before-after.html` shows the score up
   0.3 points (46% -> 47%), "What changed: Ensure Local Login Warning Banner … Failing ->
   Passing", the exception unchanged, and links to both native reports. The Remediation
   job reports `changed=1` (only `/etc/issue`, mode 0644, existing banner text).
8. **Rerun shows no changes.** Launch the workflow again: *classify* has nothing to remediate,
   no Remediation job is launched, and the before/after report shows no state changes.

Reset between rehearsals: rerun step 3 to break the banner again. The existing banner/SNMP
demo still passes after step 6, because the CIS remediation writes the same banner text.

## Resetting the demo

`cis-baseline-2026-12` holds `rhel_standard` in its demo-ready state (banner compliant,
scanner absent, report viewer running). To return to it, on M5 as the user:

```bash
sudo virsh snapshot-revert aap-demo-rhel-standard cis-baseline-2026-12
```

The snapshot includes memory, so the guest resumes running. Reverting discards guest
changes made after 2026-12-04 13:15 EST (including later report folders under
`/var/tmp/auto-lab-reports`). Between rehearsals, rerunning runbook step 3 is usually enough.

## Validation

| Check | Where | Result |
| --- | --- | --- |
| `yamllint`, `ansible-lint` (production) on all CIS code | Mac, dev-tools image | Pass (merged Veolia/ServiceNow files keep their pre-existing findings) |
| Unit tests: exception model (19), CIS filters and Layer 1 helpers (17) | Mac, supported EE | Pass |
| Syntax check of every playbook; remediation playbooks in the compliance EE | Mac | Pass |
| Fixture test `tests/cis_workflow.yml` | Mac, supported EE | Pass |
| Existing SNMP/banner tests | Mac, supported EE | Pass |
| L1 and L2 scans of `rhel_standard`, memory, scanner cleanup | Mac -> guest via Navigator | Pass (see Measurements) |
| `install.yml` for both profiles | Controller jobs 196, 197 | Pass |
| Workflow baseline / break-and-fix / no-change rerun | Controller workflows 220, 247, 260 | Pass |
| Launcher-only access to Layer 1 job templates | Configuration check; Layer 1 jobs created by the launcher user | Pass |
| Automation account after remediation | Guest: passwordless sudo, password aging | Unchanged |
| Existing policy demo after CIS remediation | `Auto Lab | Check policy` job 272 | Pass, changed=0 |

Not verified: Level 1 through the Controller workflow (scanned from the Mac only); a
remediation that needs a reboot; expired-exception handling on Controller (unit and
fixture tests only); the drift schedule (created disabled); the `servicenow-cmdb`
firewalld/8080 change (pushed, waiting for the user to advance that project).

## Build status

| Item | State |
| --- | --- |
| Layer 1 collections, `install.yml`, EE `rhel-m5.lan/compliance-cis-rhel9@sha256:db46eb59…` | Deployed |
| Exception model generalization, Layer 2 roles, business report | Deployed (`e81e773`) |
| Controller: project 27, inventory 4, EE 7, Layer 1 JTs 31–34, Layer 2 JTs, workflow 41, disabled schedule | Configured |
| Demo state of `rhel_standard` | Banner remediated; runbook step 3 re-breaks it |
