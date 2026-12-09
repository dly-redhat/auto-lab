# patch_report

Renders the HTML patch report for one run of `playbooks/patch_servers.yml` from the
`patching_report_record` fact the `patching` role sets on each host. A check-mode run
(Patch preview) gives a preview of what will be patched; a real run (Patch apply) gives
what was patched.

The report is written to `<security_dashboard_directory>/<job id>/patch.html` on
`security_dashboard_report_host`, next to the dashboards, and served by the same report
viewer (`security_dashboard_web_port`). The play loads `roles/security_dashboard/defaults`
for these three values instead of repeating them. The role writes the report in check
mode too; that file is the only thing it changes. The location goes into `set_stats` as
`patch_report_location`. The link is printed as a tunnel URL; no IP address is shown.

| Variable | Default | Meaning |
| --- | --- | --- |
| `patch_report_hosts` | `[]` | Hosts whose records go into the report |
| `patch_report_environment` / `patch_report_change_ticket` | `''` | Report header |
| `patch_report_cves` | `[]` | Report header; empty shows the scope instead |
| `patch_report_scope` | `security` | Report header, scope mode only |
| `patch_report_reboot_choice` | `'yes'` | `yes` or `no`, as in the survey |
| `patch_report_mode` | from `ansible_check_mode` | `preview` or `applied` |
| `patch_report_demo_banner` | `true` | Show the "Demo environment" banner |

Job ID and launcher come from AWX's `awx_job_id` and `awx_user_name`; a local run uses
`local-<UTC timestamp>` as the job ID.
