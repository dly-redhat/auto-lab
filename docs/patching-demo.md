# CVE patching demo

From the security dashboard, pick CVEs and launch one AAP workflow. AAP previews the
change in check mode and waits for approval. It then patches only the hosts in the chosen
environment that need a fix for those CVEs, and reruns the dashboard. The preview and the
apply job each write an HTML patch report: what will be patched, then what was patched.

| Piece | Where |
| --- | --- |
| Playbook | `playbooks/patch_servers.yml`: play 1 validates the survey, play 2 patches |
| Role | `roles/patching`: record, select, precheck, collect, apply, reboot, postcheck ([README](../roles/patching/README.md)) |
| Report | `roles/patch_report` (play 3): `/var/tmp/auto-lab-reports/<job id>/patch.html` on rhel_standard, next to the dashboards ([README](../roles/patch_report/README.md)) |
| Hosts | Inventory groups `patch_eligible` intersected with `env_dev` / `env_test` / `env_prod` |

Lab mapping: `env_dev` = rhel_exception, `env_prod` = rhel_standard. `env_test` is
deliberately empty, so a run for test fails in play 1 and touches nothing.

## Survey variables

| Variable | Survey type | Values |
| --- | --- | --- |
| `patch_environment` | Multiple choice, required, default `dev` | `dev`, `test`, `prod` |
| `patch_cves` | Text, required | CVE IDs separated by commas or spaces (the dashboard's "Copy for survey" format) |
| `change_ticket` | Text, required | `CHG` and 7 digits, e.g. `CHG0012345` |
| `reboot_if_required` | Multiple choice, default `yes` | `yes`, `no` (see below) |

`reboot_if_required: no` still installs the fix but never reboots. When the fix needs a
reboot (a kernel, for example), the host is reported as **Patched, reboot pending** in
amber and the job passes. The CVEs stay open, in the report and in Lightspeed, until the
host reboots in a later approved window. This counts only when dnf has nothing left to
install for the CVEs; anything else still missing fails the host as before. With `yes`,
a host that has rebooted and still lists the advisory fails.

`patch_scope` (`security` or `all`) only applies when `patch_cves` is empty. The workflow
survey makes CVEs required, so the workflow always runs in CVE mode.

## Build the AAP objects (UI)

The steps below assume the existing lab objects. The organization is `Auto Lab`, the
project `Auto Lab | Policy Demo`, the inventory `Auto Lab | Managed targets` with source
`Auto Lab | Git inventory`, and the EE `Auto Lab | Supported RHEL 9 pinned`.

### 1. Sync the project and inventory

1. **Automation Execution → Projects → Auto Lab | Policy Demo → Sync**. Wait for
   *Successful*.
2. **Automation Execution → Infrastructure → Inventories → Auto Lab | Managed targets →
   Sources → Auto Lab | Git inventory → Sync**.
3. In the inventory's **Groups** tab, check that `patch_eligible`, `env_dev`, `env_test`
   and `env_prod` exist. `env_test` has no hosts.

### 2. Job template "Auto Lab | Patch servers"

**Automation Execution → Templates → Create template → Create job template**:

| Field | Value |
| --- | --- |
| Name | `Auto Lab | Patch servers` |
| Job type | Run, with **Prompt on launch** ticked |
| Inventory | `Auto Lab | Managed targets` |
| Project | `Auto Lab | Policy Demo` |
| Playbook | `playbooks/patch_servers.yml` |
| Execution environment | `Auto Lab | Supported RHEL 9 pinned` |
| Credentials | `Auto Lab | Guest SSH` and `Auto Lab | Verified guest host keys` |
| Limit | empty (the environment selects the hosts) |
| Extra variables | empty, with **Prompt on launch** ticked |
| Privilege escalation | unticked (the play sets `become: true`) |
| Survey | none (the survey is on the workflow) |

**Create job template**.

### 3. Workflow "Auto Lab | CVE patching"

**Automation Execution → Templates → Create template → Create workflow job template**:

- Name `Auto Lab | CVE patching`, organization `Auto Lab`, inventory
  `Auto Lab | Managed targets`.
- **Create workflow job template**. The workflow visualizer opens.

In the visualizer:

1. **Add step**: type *Job template*, `Auto Lab | Patch servers`, node name
   `Patch preview`. In the prompt step, set **Job type: Check** and leave the variables
   empty. **Finish**.
2. On `Patch preview`, **Add step and link**: run on **success**, type *Approval*. Set the
   name to `Approve patching for the requested CVEs` and the timeout to 30 minutes.
3. On the approval node, **Add step and link**: run on **approved** (success), type
   *Job template*, `Auto Lab | Patch servers`, node name `Patch apply`. Prompt:
   **Job type: Run**.
4. On `Patch apply`, **Add step and link**: run on **success**, type *Job template*,
   `Veolia | Security report`.
5. **Save**.

**Survey** tab of the workflow → **Create survey question**, four times:

| Question | Variable | Type | Required | Choices / default |
| --- | --- | --- | --- | --- |
| Environment | `patch_environment` | Multiple choice (single select) | yes | `dev`, `test`, `prod`; default `dev` |
| CVE IDs | `patch_cves` | Text | yes | paste from the dashboard |
| Change ticket | `change_ticket` | Text | yes | e.g. `CHG0012345` |
| Reboot if required | `reboot_if_required` | Multiple choice (single select) | no | `yes`, `no`; default `yes` |

Then turn on **Survey enabled**.

**Access**: on the workflow's **User access** or **Team access** tab, give
`Auto Lab Operators` the *Execute* role and `Auto Lab Approvers` the *Approve* role.

## Demo script

1. **Dashboard**: launch `Veolia | Security report` and open the link in its output.
   Point out the "Patch now" counts and the "CVEs ready to patch" panel.
2. **Pick CVEs**: expand `rhel-exception`, tick one or two CVEs (a known exploit, if
   one is listed), then **Copy for survey**.
3. **Launch for dev**: **Templates → Auto Lab | CVE patching → Launch**.
   - Environment `dev`, paste the CVE IDs, change ticket `CHG0012345`, reboot `yes`.
   - **Next → Launch**.
4. **Preview**: open the `Patch preview` job. Show:
   - each host's `<CVEs>: needs RHSA-…` line;
   - the prechecks;
   - the summary "Advisories to apply (preview)";
   - `changed=0` on the managed hosts, since check mode changes nothing. Only the report
     file is written, on the report host.
5. **Preview report**: open the link from the job's last lines,
   `http://localhost:8080/<preview job id>/patch.html` through the report tunnel. Show:
   - the blue "Preview (check mode)" banner;
   - "Will be patched" and "Skipped" counts;
   - each host's advisories, and the packages with their installed and new versions;
   - the pre-checks.
   This is what the approver signs off.
6. **Approve**: **Automation Execution → Workflow approvals →** select the request →
   **Approve**. An approver can also reject it, or it times out after 30 minutes.
7. **Apply**: open `Patch apply`. Show the dnf upgrade, the reboot decision, the
   postcheck, and the summary (advisories applied, rebooted, services stopped: none).
8. **Patch report**: open the link from the `Patch apply` job (`<apply job id>/patch.html`).
   Show:
   - packages before and after;
   - the kernel change and reboot time, if any;
   - the pre- and post-checks;
   - the installed-package list with the updated rows highlighted.
   **Export to PDF** attaches it to the change ticket.
9. **New dashboard**: open the `Veolia | Security report` job at the end of the workflow
   and its link. The patched CVEs should be gone from rhel-exception's list.
   - Lightspeed can take a few minutes to recount after the upload. If the numbers
     haven't moved, rerun `Veolia | Security report` a few minutes later.
10. **Prod**: launch the workflow again with environment `prod` and the same CVEs. Only
    rhel_standard is in scope. It is patched if it needs the fix, or stops with
    "already fixed" / "not affected, or Red Hat has no fix yet". It then shows as a
    "Skipped" row with that reason in both reports.
11. Optional: launch with environment `test`. `Patch preview` fails in play 1 with
    "No eligible hosts in test" and nothing is touched.

Repeating a run with the same CVEs is safe: the host reports "already fixed" and the
job shows `changed=0` on the managed hosts.

If a host fails (a pre-check, the upgrade, or a post-check), it is recorded as "Failed"
with the reason. Hosts after it are not patched and show "stopped after an earlier
failure". The report is still written, and then the job fails.

## Reset between rehearsals

Both guests have an internal snapshot `pre-patch-demo`, taken before the first patch
run. Revert on M5. Each guest comes back running:

```bash
sudo virsh snapshot-revert aap-demo-rhel-exception pre-patch-demo
sudo virsh snapshot-revert aap-demo-rhel-standard  pre-patch-demo
```

The reverted guests' clocks are days behind, so dnf cannot reach the CDN ("Cannot
download repomd.xml"). From the repository on the Mac, step the clock, refresh the
subscription certificates and clear the dnf cache:

```bash
ansible-navigator exec --eei localhost/ee-supported-rhel9:auto-lab-pinned --pp never -m stdout \
  "ansible patch_eligible -i inventories/lab/hosts.yml -i inventories/local/m5.yml -b \
   -m ansible.builtin.shell -a 'chronyc -a makestep && subscription-manager refresh && dnf clean all'"
```

Lightspeed still shows the patched state until the guests upload again. Upload now
(this changes nothing on the guests beyond the upload):

```bash
ansible-navigator exec --eei localhost/ee-supported-rhel9:auto-lab-pinned --pp never -m stdout \
  "ansible patch_eligible -i inventories/lab/hosts.yml -i inventories/local/m5.yml -b \
   -m ansible.builtin.command -a insights-client"
```

Wait a few minutes, then run `Veolia | Security report`. The CVEs should be back on
the dashboard.
