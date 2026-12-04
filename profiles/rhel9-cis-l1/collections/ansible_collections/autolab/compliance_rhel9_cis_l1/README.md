# autolab.compliance_rhel9_cis_l1

RHEL 9 CIS Benchmark Level 1 Server: agentless OpenSCAP assessment and
tag-scoped SCAP Security Guide (SSG) remediation. It follows the design of the
Ansible TMM "RHEL 9 STIG and CIS Compliance Scanning" solution guide; the
guide's own `security.compliance_rhel9_cis_l1` collection is not public. See
[`profiles/README.md`](../../../../../README.md) for provenance.

Requires the `compliance-cis-rhel9` execution environment, which provides
`scap-security-guide`, `openscap-scanner`, `openscap-utils` (`autotailor`),
`ansible.posix`, and `community.general`.

## Content

| Item | Purpose |
| --- | --- |
| `playbooks/assessment.yml` | Scan with `oscap xccdf eval`, fetch results, normalize to NDJSON |
| `playbooks/remediation.yml` | Guard job tags, then import the SSG playbook unchanged |
| `playbooks/normalize.yml` | Standalone normalization of an existing XCCDF results file |
| `roles/compliance` | Assessment tasks used by the assessment playbook |
| `plugins/modules/normalize_xccdf.py` | XCCDF results to Common Findings Format NDJSON |
| `plugins/modules/ssg_rule_tags.py` | Profile rule IDs that the SSG playbook can remediate |

Profile: `xccdf_org.ssgproject.content_profile_cis_server_l1`.
SSG playbook: `/usr/share/scap-security-guide/ansible/rhel9-playbook-cis_server_l1.yml`.

## Assessment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `ssg_version` | `''` | Expected SSG version; mismatch fails the job. Set by `install.yml` |
| `compliance_tailoring` | `{}` | Per-host autotailor JSON tailoring (one profile extending the base profile) |
| `compliance_publish_host` | `''` | Inventory host that keeps a copy of the NDJSON findings |
| `compliance_publish_dir` | `/var/tmp/compliance-results` | Directory on that host, one subdirectory per run |
| `compliance_results_dir` | `/tmp/compliance-results` | Findings on the execution node (lost with the container) |
| `target_results_dir` | `/tmp/compliance-scan` | Raw XCCDF results on the target |
| `ndjson_batch_size` | `500` | Findings buffered per write |
| `compliance_remove_scanner` | `true` | Remove `openscap-scanner` and the dependencies it pulled in, when this run installed it |

Each run also writes OpenSCAP's native HTML report (`<host>-report.html`), generated in
the EE from the XCCDF results with `oscap xccdf generate report`. The native report
lists evaluated rules only: rules unselected by tailoring are absent from it, and the
NDJSON findings record them as `notselected`. With a publish host, the findings, the
native report and the tailoring file (`<host>-tailoring.xml`) are copied there.

The assessment reports no configuration changes from the scan itself. It does
report changes when it installs or removes the scanner and copies the datastream.

## Findings format

One JSON object per rule selected by the base profile, per host:
`host`, `profile_id`, `evaluated_profile_id`, `ssg_version`, `scan_start`,
`scan_end`, `rule_id` (SSG tag form), `title`, `severity`, `cis_ids`, `result`
(XCCDF result, or `missing` when the scanner did not report the rule),
`remediation_available`, and `reboot_required`. Rules unselected by tailoring
report `notselected`.

## Remediation

Launch with `job_tags` set to rule IDs, for example
`banner_etc_issue_cis,file_permissions_etc_issue`. The guard rejects an empty
tag list, `all`, and any tag that is not a remediable rule ID of this profile
(such as `medium_severity` or `CCE-*`). Use `skip_tags` for rules that must not
change. Some rules (`reboot_required` in the findings) only take effect after a reboot.
