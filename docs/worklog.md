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
