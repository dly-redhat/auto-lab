# Work log

Chronological record of each step, including every command run on M5. This file never
contains passwords, tokens, private keys, community strings, or other secret values;
credentials are named by their Controller object only. (Earlier entries live in the
copy of this file on the `cis/compliance` branch; the two merge by concatenation.)

## 2026-12-06 — Security dashboard: "CVEs ready to patch" list (branch `dashboard/cve-list`)

- Branch `dashboard/cve-list` created from `origin/main` (2edf6ee), recreated after a first attempt on the wrong base.
- `roles/security_dashboard/templates/dashboard.html.j2` replaced with the user's new
  version (copied unchanged from their download). It expects `fixable_cves` on each record.
- Step 1 API check: a curl script (not in Git; kept in the session scratchpad) reads
  `LIGHTSPEED_CLIENT_ID` / `LIGHTSPEED_CLIENT_SECRET`, sends the secret through stdin and the
  token through a temporary header file (mode 700, deleted on exit), and prints only
  attribute names, one example CVE record, `meta`, and the HTTP status for each candidate
  sort value. The user runs it; no API call was made from this session.
- Branch recreated from `origin/main` (2edf6ee) because `cis/compliance` carries unrelated
  work; `git log --oneline origin/main..HEAD` is empty (changes staged, not committed).
  `origin/main` has no `docs/worklog.md`, so this file starts here.
- Check script, first run by the user: `jq: parse error: Invalid numeric literal at line 1,
  column 20` (an API body that was not JSON). Script revised: each request prints its
  label and HTTP status; a non-JSON body prints its first 300 characters with the token,
  client ID and secret replaced, then stops. The credentials in the token request are now
  URL-encoded. Dry run on the Mac with dummy credentials only: SSO answered 401
  `invalid_client` as expected; no real credentials used from this session.
- Second run by the user: token request `HTTP 401 unauthorized_client` ("Invalid client or
  Invalid client credentials"). With a made-up client ID, SSO answers `invalid_client`
  instead, so SSO recognises this client ID and is rejecting the secret. Script revised
  again: prints only the length and yes/no character-class facts for each variable
  (never the values), and on a 401 retries with HTTP Basic auth (credentials passed
  through a temporary curl config file, not the command line). Dry run with dummy values only.
- Third run by the user: both variables are clean (36 / 32 characters, no whitespace, quotes
  or special characters). Credentials in the form body: `401 unauthorized_client`. Same
  credentials as HTTP Basic auth: `200`. System lookup `200`, but no system with the exact
  display name `rhel-exception`. Script revised: when there's no exact match it lists the
  partial matches (display name and last upload).
- Fourth run by the user: the host's Lightspeed display name is `aap-demo-rhel-exception`
  (last upload 2026-12-06 18:17 UTC).
- Step 1 result (fifth run, `aap-demo-rhel-exception`): CVE ID in `synopsis` (same as the
  record `id`); `cvss3_score` / `cvss2_score` as strings or null; `known_exploit` boolean;
  `public_date` ISO timestamp; `advisories_list` lists advisory IDs (the sample was an RHBA,
  so it isn't RHSA-only). Accepted sorts: `cvss_score`, `cvss3_score`, `cvss2_score`,
  `impact_id`, `impact`, `public_date`, `synopsis`, `business_risk_id`,
  `advisory_available`, `first_reported`; `known_exploit` is rejected (400). 5 Critical
  CVEs with a fix on that host.
- Step 2 (Mac): `security_facts` gets `security_facts_cve_list_size: 15` and two list
  queries (impact 7 / 5, `advisory_available=true`, `sort=-cvss_score`). New
  `tasks/fixable_cves.yml` builds `fixable_cves`: known exploits first, then Critical, then
  CVSS (v3, else v2) descending; `advisory` = the advisory IDs, RHSA first, only when the
  list is non-empty; `published` = YYYY-MM-DD. The token request now uses HTTP Basic client
  authentication (`url_username` / `url_password` / `force_basic_auth`). Bucket counts and
  the "buckets add up" assert are unchanged.
- Step 3 (Mac): the dashboard completeness assert also requires `fixable_cves` on each record.
- Step 4 (Mac, read-only review): `cmdb_sync` copies only the seven keys named in
  `cmdb_sync_security_fields` (`fixable_critical`, `fixable_important`, `fixable_total`,
  `known_exploit`, `no_fix_critical_important`, `last_package_change_date`,
  `lightspeed_last_evaluation`) into ServiceNow fields; nothing writes the whole record.
  `cmdb_report` reads ServiceNow, not the record. The dashboard's summary task picks
  single fields. Only `security_facts`' "Show the security record" debug prints the whole
  record, so job output gets longer (up to 30 CVE entries per host); nothing else changes.
- Step 5 (Mac, Navigator): new fixture test `tests/cve_list.yml` (no API, no hosts) passed
  in `localhost/ee-supported-rhel9:auto-lab-pinned`: ordering, optional fields, no
  leftover sort keys, and a dashboard render with the toggle data, "Showing the top 5 of
  22" and the empty-host message. Syntax checks passed for `playbooks/security_report.yml`,
  `playbooks/security_facts.yml` and the test. `ansible-lint --offline` (dev-tools
  v26.8.0) on the changed files: no findings on new or changed lines; 27 findings remain
  on untouched lines from earlier work (line length, trailing spaces, missing final
  newline, `command-instead-of-module`), left as they were.
- Step 5 [CHECK]: the user ran `playbooks/security_report.yml` locally through Navigator
  (pinned EE, both inventories, the two Lightspeed variables passed with `--penv`) and
  confirmed the dashboard is correct, including the All/Critical/Important toggle and
  "Copy for survey". The user decided not to add a short CVE description; the template
  is unchanged.
- Step 6: two local commits on `dashboard/cve-list` (`security_facts` data; dashboard
  template and assert), plus a new `roles/security_facts/README.md` documenting the
  variables and the `fixable_cves` fields. Not pushed; the user pushes, opens the PR and
  syncs the AAP project.
credentials are named by their Controller object only. (Other branches keep their own
copy of this file; the copies merge by concatenation.)

## 2026-12-06 — CVE patching demo (branch `patching/cve-demo`)

- `git fetch`; branch `patching/cve-demo` created from `origin/main` (2edf6ee);
  `git log --oneline origin/main..HEAD` empty.
- Spec: the user's draft `~/Downloads/patch_servers_cve_survey.yml` ("CVE mode" header),
  read only; no code copied from it or from ansible/product-demos.
- Step 1 (Mac): new role `roles/patching` (defaults, meta, `argument_specs`, README, tasks
  select / precheck / apply / reboot / postcheck). CVE mode uses `dnf` through
  `ansible.builtin.command` with argv (no module supports `--cve`); scope mode uses
  `ansible.builtin.dnf`. Read-only commands run in check mode; the upgrade, the dnf-utils
  install, the reboot and the `insights-client` upload are skipped in check mode.
  `insights-client` runs only after a change, so a repeat run stays at zero changes.
- Step 2 (Mac): `playbooks/patch_servers.yml`. Play 1 (localhost) normalises `patch_cves`
  and checks the environment, change ticket, reboot choice, CVE IDs and that
  `patch_eligible:&env_<environment>` is not empty. Play 2 runs the role with `serial: 1`,
  `max_fail_percentage: 0`, `become: true`.
- Step 3 (Mac): inventory groups `patch_eligible` (both guests), `env_dev`
  (rhel_exception), `env_test` (empty), `env_prod` (rhel_standard). Existing groups
  unchanged.
- Step 4 (Mac, Navigator, no managed hosts contacted):
  - `yamllint` and `ansible-lint --offline` (dev-tools v26.8.0, production profile) on the
    role, playbook and inventory: passed, 0 findings. One intentional
    `# noqa: package-latest` on the scope-mode `dnf state: latest` task.
  - Syntax check in `localhost/ee-supported-rhel9:auto-lab-pinned`: passed. Inventory graph
    shows the new groups.
  - Play 1 in check mode, limited to localhost (temporary local inventory, removed):
    `test` fails with "No eligible hosts in test; nothing was changed."; a bad ticket plus
    `cve-1` fails and names the rejected ID; a mixed comma/space string with a duplicate
    normalises to a unique list; a list input passes. In all four, play 2 matched no hosts.
  - `argument_specs`: `patching_reboot: sometimes` fails validation before any task runs.
- Step 4 [CHECK] (user-run): CVEs chosen CVE-2026-96512 (sudo, non-kernel) and
  CVE-2026-89450 (kernel). The user took `pre-patch-demo` snapshots of both guests (sudo
  on M5). Dev check mode: rhel_exception needs RHSA-2026:75571, prechecks passed,
  `changed=0` (ok=23, skipped=7). Test: play 1 failed with "No eligible hosts in test;
  nothing was changed." and no host was contacted.
- Fix (Mac): the "Report what this host needs" message is now one line
  (`<CVEs>: needs <advisories>` / `already fixed` / `not affected, or Red Hat has no fix
  yet`); before, the folded YAML left a stray newline in it. Lint passed again; all three
  message forms were rendered with Jinja in the EE.
- Step 5a (user-run, real run): dev, CVE-2026-96512. rhel_exception got RHSA-2026:75571;
  rebooted False, reboot pending False, services stopped none, Lightspeed upload ran;
  `changed=2`, `failed=0`.
- Step 5b (user-run, real run): dev, CVE-2026-89450 (kernel). rhel_exception got
  RHSA-2026:105696 and rebooted; reboot pending False, services stopped none; `changed=3`
  (upgrade, reboot, Lightspeed upload), `failed=0`.
- Step 5c (user-run, real run): dev, CVE-2026-96512 again. "CVE-2026-96512: already
  fixed"; the host stopped after select; `changed=0`. Idempotence confirmed.
- Step 5d (user-run, real run): prod, CVE-2026-96512. rhel_standard needed RHSA-2026:75571
  and was patched; rebooted False, services stopped none; `changed=2`, `failed=0`.
- Step 6 (Mac): `docs/patching-demo.md`: survey variables, UI steps for the
  `Auto Lab | Patch servers` job template and the `Auto Lab | CVE patching` workflow
  (preview in check mode -> 30-minute approval -> apply -> `Veolia | Security report`),
  demo script, and the reset (snapshot revert plus an `insights-client` upload). The
  README links it. Links checked; no playbook run claimed for the docs.
- Step 7: three local commits (role; playbook and inventory; docs). Not pushed. The user
  pushes, opens the PR, merges, syncs the project and inventory, and builds the AAP
  objects by hand.

## 2026-12-09 — Dashboard: hide host IP addresses (branch `dashboard/hide-ip`)

- Step 1 (Mac): `git fetch`; branch `dashboard/hide-ip` from origin/main (c98b050).
- Step 2: `dashboard.html.j2`, "Inventory and patch level" table: the sub-line under the
  system name now shows only the FQDN (removed ` &middot; {{ r.ip }}`). The "Lightspeed
  evaluated" line and the rest of the template are unchanged.
- Step 3 (search): no other place in the dashboard shows the record's `ip`. The job
  output does show the report host's address: `security_dashboard/tasks/publish.yml`
  builds the report link and the SSH tunnel hint from `ansible_host`. Left unchanged.
  `security_facts` still collects `ip` for the CMDB sync; `docs/servicenow-cmdb.md`
  mentions the CMDB IP, which is unrelated to the dashboard.
- Step 4 (Mac, Navigator): `tests/cve_list.yml` gained two checks: the FQDN sub-line
  renders alone and no dotted IPv4 address appears in the HTML (the fixture record keeps
  `ip: 192.0.2.10`). Passed in `localhost/ee-supported-rhel9:auto-lab-pinned`; against
  the old template the test fails. The regex was checked separately (matches
  `192.0.2.10`, not the kernel version). Syntax check of `playbooks/security_report.yml`
  passed. `yamllint` clean on the test; `ansible-lint --offline` (dev-tools v26.8.0): no
  findings in the changed files; 32 findings remain in untouched files.
- Step 5: one commit, pushed by Claude at the user's request.

## 2026-12-09 — Patch report for the CVE patching demo (branch `patching/report`)

- Branch (Mac): `git fetch`; `patching/report` from origin/main (f6b94ef), clean.
- Template: `~/Downloads/patch_report.html.j2` (the only copy) copied unchanged to
  `roles/patch_report/templates/patch_report.html.j2` (`cmp`: identical). It reads
  `packages_changed` and `rebooted` without defaults, so every record carries them.
- Step 1, `roles/patching` (variable names, survey and behaviour unchanged):
  - `record.yml` starts `patching_report_record` first; `select.yml` stores the skip
    reason before `end_host` (the "Report what this host needs" message is unchanged).
  - `precheck.yml` adds the five pre-checks to the record before its assert.
  - New `collect.yml` (read-only, runs in check mode): `dnf updateinfo info` + filter
    (advisory ID, severity, CVEs), `package_facts` before, and in check mode
    `dnf check-update` + filter (rc 100 = updates) for the planned packages.
  - `reboot.yml` re-reads the running kernel after a reboot.
  - `postcheck.yml`: `package_facts` after (run mode), then the record is finished
    (result, packages changed, installed packages, kernel, reboot, post-checks) before
    the asserts. The "no advisory still missing" check moved from `failed_when` to its
    own assert after the summary, so it is recorded first; same outcome.
  - New derived defaults: `patching_filter_args` (CVE args, `--security`, or none),
    `patching_installed_nvra` / `patching_rpms` (from `package_facts`).
- Step 2, `playbooks/patch_servers.yml` play 2: the role runs in block/rescue. A failure
  is recorded as `failed` with "<task>: <message>" (200 characters at most) instead of
  ending the run. Later hosts get a `skipped` record, "stopped after an earlier failure",
  and `end_host` before patching. `serial: 1` and `max_fail_percentage: 0` stay as they
  were (an unreachable host still ends the run, without a report).
- Step 3: new role `roles/patch_report`, run by play 3 on localhost. It loads
  `roles/security_dashboard/defaults/main.yml` through `vars_files` for the report host,
  folder and port. It writes `<job id>/patch.html` on rhel_standard in check mode too,
  prints the file and a `http://localhost:<port>/<job id>/patch.html` tunnel link (no
  IP), and records `patch_report_location` with `set_stats`. Play 3 then fails the job if
  any record is `failed`.
- Step 4 (Mac, Navigator, no managed hosts contacted):
  - New fixture test `tests/patch_report.yml` runs the real role against `add_host`
    fixture hosts, rendering to localhost. Preview (in a `check_mode: true` block, which
    proves the file is still written) with preview and skipped rows; applied with
    patched, skipped and failed rows. It checks titles, banners, advisory, package
    versions, kernel arrow, reboot time, failure reason, inventory highlight, and no
    IPv4 address. Passed in `localhost/ee-supported-rhel9:auto-lab-pinned`
    (ansible-core 2.16.19). `tests/cve_list.yml` still passes.
  - The parsing expressions were run in the EE (temporary playbook, deleted) on sample
    `dnf updateinfo info` and `dnf check-update` output: advisory ID, severity and CVEs;
    a wrapped long package name; an epoch stripped; the "Obsoleting Packages" section
    ignored; a second kernel reported with the previous kernel as "before". The real dnf
    output format is confirmed only by the check-mode run on the guests.
  - Syntax check passed for `playbooks/patch_servers.yml` and the test. `yamllint`
    clean; `ansible-lint --offline` (dev-tools v26.8.0, production profile) on both
    roles, the playbook and the test: 0 findings.
- Step 4a (user-run, sudo on M5): both guests reverted to `pre-patch-demo` and running;
  `insights-client` upload succeeded on both.
- Step 4b [CHECK] (user-run, check mode): dev, CVE-2026-96512. rhel_exception `changed=0`
  (ok=34, skipped=12); localhost `changed=2` (report directory and file on rhel_standard,
  written in check mode as intended). The preview report rendered correctly:
  RHSA-2026:75571 (Important, CVE-2026-96512); sudo 1.9.17p2-3.el9_8 -> 1.9.17p2-4.el9_9.3;
  all five pre-checks passed. This confirms the real `dnf updateinfo info` and
  `dnf check-update` output parse as expected.
- Step 4c [CHECK] (user-run, real run): dev, CVE-2026-96512. rhel_exception `changed=2`,
  `failed=0`; localhost `changed=2`. Patch report (`local-20261209T150625Z`; preview was
  `local-20261209T150227Z`) correct: sudo 1.9.17p2-3.el9_8 -> 1.9.17p2-4.el9_9.3, reboot
  not needed, all pre- and post-checks passed, sudo highlighted in the installed list.
- Step 4d [CHECK] (user-run, real run): prod, CVE-2014-0160 (no RHEL 9 advisory).
  rhel_standard `changed=0` (stopped after select), localhost `changed=2`, the "any host
  failed" assert passed. Claude read the rendered report on rhel_standard (read-only
  ad-hoc `grep`, no become): "Patch report", prod, CVE-2014-0160; hosts checked 1,
  patched 0, skipped 1, failed 0, advisories 0, packages 0; the Skipped chip with "not
  affected, or Red Hat has no fix yet" in the table and the details panel.
- Not verified on real hosts: a failed host and the "stopped after an earlier failure"
  row (the fixture test covers how they render), a reboot in the report (kernel
  arrow, reboot time), and anything in AAP (`awx_job_id`, `awx_user_name`).
- Step 5 (Mac): `docs/patching-demo.md`: the report in the pieces table; the demo script
  opens the preview report before approving and the patch report after Patch apply; what
  a failure looks like. Relative links checked. Three commits (patching role and
  playbook; patch_report role, template and test; docs and worklog), pushed by Claude at
  the user's request.

## 2026-12-11 — Patching demo follow-ups (branch `patching/report-fixes`)

- Branch (Mac): `git fetch`; `patching/report-fixes` from origin/main (4e30fa3), clean.
- Reset steps (`docs/patching-demo.md`): after the snapshot revert, a new ad-hoc step on
  `patch_eligible` (become) runs `chronyc -a makestep && subscription-manager refresh &&
  dnf clean all`, then the existing `insights-client` upload. Reason (user report): the
  reverted guests' clocks are days behind and dnf fails with "Cannot download
  repomd.xml". The step itself has not been run by Claude.
- Patch report, failed hosts (`patch_report.html.j2`): Reboot shows "Not run" instead
  of "Not needed" (a reboot that did happen, or a pending one, still shows); Post-checks
  shows "Not run" instead of "All passed" (a failed check still shows "✘ N failed");
  "Not listed in check mode" is hidden.
- `playbooks/patch_servers.yml` rescue: `fail_reason` is "<task>: <first non-empty stderr
  line>", falling back to the task's message when there is no stderr (asserts, modules).
  Checked in the EE with a temporary playbook (deleted): a failing command gives its
  first stderr line; a non-command failure keeps its message.
- `tests/patch_report.yml`: new fixture host `fixture-failed-cmd` (all checks passed,
  repomd reason) in both reports; checks that the reason shows, "Not listed in check
  mode" is absent, and its row has "Not run" twice and neither "All passed" nor "Not
  needed". Passed in `localhost/ee-supported-rhel9:auto-lab-pinned`; fails against the
  old template. Syntax checks passed; `yamllint` clean; `ansible-lint --offline`
  (dev-tools v26.8.0, production profile): 0 findings.
- Two commits (docs; report fixes and worklog), pushed by Claude at the user's request.

## 2026-12-11 — "Patched, reboot pending" when a reboot is not allowed (branch `patching/reboot-pending`)

- Cause (read-only on the guests and reports): AAP jobs 391 and 399 (dev,
  CVE-2026-4631 and CVE-2026-98432, reboot "no") installed kernel 5.14.0-741.35.1.el9_9
  on rhel_exception but kept running 5.14.0-687.5.3.el9_8. dnf still lists the kernel
  advisories while the old kernel runs, so the "no advisory still missing" check failed
  the host, although nothing was left to install.
- Decision (user): industry pattern 2. With reboot "no", install, report "Patched,
  reboot pending" in amber, pass the job, keep the CVEs open until the reboot.
- `roles/patching/tasks/postcheck.yml`: a host waits for a reboot only when the
  reboot is set to `never`, `needs-restarting -r` reports one is needed, and
  `dnf -q check-update --cve=…` (no `--exclude`) finds nothing left to install. Then the
  check is recorded as not run with "installed, active after a reboot: <advisories>",
  the summary says the CVEs stay open, and the assert passes. Everything else still
  fails, including reboot "yes" with the advisory still listed after a reboot.
- `patch_report.html.j2`: patched and reboot pending shows an amber "Patched, reboot
  pending" chip and a note that the CVEs stay open until the reboot; "Reboot pending" is
  amber; the Patched count shows "N reboot pending".
- Docs: survey note in `docs/patching-demo.md`; postcheck row in the role README.
- Checks (Mac, Navigator): `tests/patch_report.yml` gained `fixture-pending` (amber chip,
  count, note, detail) and passed; the decision expression was checked in the EE with a
  temporary playbook (deleted) for five cases (only "kernel installed, reboot not
  allowed" is true). Syntax checks passed; `yamllint` clean; `ansible-lint --offline`
  (dev-tools v26.8.0, production profile): 0 findings. Not yet run on a guest.
- Guest run (user-run, real run, this branch): dev, CVE-2026-4631 and CVE-2026-98432,
  reboot "no", on rhel_exception with kernel 741.35.1 installed but 687.5.3 running.
  rhel_exception `changed=0`, `failed=0`, `rescued=0`; localhost `changed=2`; the job
  passed. Report `local-20261211T224028Z` (read by Claude, read-only grep): amber
  "Patched, reboot pending" in the table and details, "1 reboot pending", amber "Reboot
  pending", post-checks "All passed", the open-CVE note, and "installed, active after a
  reboot: RHSA-2026:93412, RHSA-2026:97873". Pushed by Claude.
