# Work log

Chronological record of each step, including every command run on M5. This file never
contains passwords, tokens, private keys, community strings, or other secret values;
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
