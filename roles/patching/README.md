# patching

Patches RHEL 9 hosts in one of two modes:

- **CVE mode** (`patching_cves` set): only hosts that need an advisory for those CVEs are
  patched, and only the packages that fix them. Other hosts stop after printing why
  (already fixed, or not affected / no Red Hat fix yet).
- **Scope mode** (`patching_cves` empty): security errata or all updates
  (`patching_scope`).

Order: select (CVE mode) -> precheck -> apply -> reboot -> postcheck.

| Step | What it does |
| --- | --- |
| select | `dnf --refresh updateinfo list --cve=…`; ends the host when it needs nothing |
| precheck | Registered (`subscription-manager identity`), BaseOS and AppStream enabled, free space on /var and /boot, running services recorded. Fails before any change |
| apply | CVE mode: `dnf upgrade --cve=…`. Scope mode: `ansible.builtin.dnf` `name: '*'`, `state: latest`, `security` per scope. Both honour `patching_exclude_packages` |
| reboot | Installs dnf-utils (run mode only). `needs-restarting -r`; reboots only when needed and `patching_reboot: if_required` |
| postcheck | CVE mode: no advisory still missing. Reports whether a reboot is still pending, runs `insights-client` after a change on registered hosts, prints a summary, and fails if a service that was running has stopped |

Check mode changes nothing: read-only commands run for real so the preview shows
the advisories each host needs, and the upgrade, the dnf-utils install, the reboot
and the Lightspeed upload are skipped. A second run with the same CVEs reports
"already fixed" and changes nothing.

## Variables

Types and choices are enforced by `meta/argument_specs.yml`.

| Variable | Default | Meaning |
| --- | --- | --- |
| `patching_cves` | `[]` | CVE IDs; empty = scope mode |
| `patching_scope` | `security` | `security` or `all` (scope mode only) |
| `patching_reboot` | `if_required` | `if_required` or `never` |
| `patching_exclude_packages` | `[]` | Packages dnf must not update |
| `patching_min_var_mb` / `patching_min_boot_mb` | `2048` / `300` | Minimum free space (MB) |
| `patching_environment` / `patching_change_ticket` | `''` | Shown in the summary |

Run it with `serial: 1` and `max_fail_percentage: 0` so one failing host stops the run,
as `playbooks/patch_servers.yml` does.
