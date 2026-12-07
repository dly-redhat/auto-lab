# security_facts

Builds `security_facts_record` for each host: OS, kernel, and last package change from
gathered facts. When `security_facts_lightspeed_enabled` is true, it also adds CVE data
from the Red Hat Lightspeed vulnerability API.

Credentials come from the environment (`LIGHTSPEED_CLIENT_ID`, `LIGHTSPEED_CLIENT_SECRET`);
in AAP a credential injects them. The token request uses HTTP Basic client
authentication. Every API call runs on localhost with `no_log`.

## CVE variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `security_facts_cve_buckets` | 9 queries | One count query per bucket (severity x fix available, exploits) |
| `security_facts_cve_list_size` | `15` | CVEs listed per severity in `fixable_cves` |
| `security_facts_cve_list_params` | `sort=-cvss_score&page_size=…` | Sort and page size added to each list query |
| `security_facts_cve_list_queries` | Critical, Important | One list query per severity, so each dashboard toggle has a full list |
| `security_facts_impact_names` | 7/5/4/2 | Red Hat impact codes to names |
| `security_facts_api_timeout` / `_retries` | `90` / `3` | Per-call timeout (seconds) and retries |

## `fixable_cves`

Critical and Important CVEs that have an advisory, at most `security_facts_cve_list_size`
of each, ordered as follows: known exploits first, then Critical before Important, then
CVSS descending. Each item has:

- `cve`
- `severity`
- `known_exploit` (boolean)
- `cvss`: CVSS v3, else v2; left out when neither is set
- `advisory`: the advisory IDs, RHSA first; left out when there are none
- `published`: YYYY-MM-DD; left out when unknown

The API can't sort by `known_exploit`, so each list query sorts by CVSS. The role then
re-sorts the combined list. `tests/cve_list.yml` tests the ordering on fixture data.
