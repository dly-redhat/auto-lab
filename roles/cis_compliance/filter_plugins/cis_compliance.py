"""CIS workflow helpers: Git exception records, tailoring, classification and scope.

Exception resolution and dispositions come from the shared exception model in
roles/compliance_exceptions so the SNMP demo and CIS use one implementation.
"""
from datetime import datetime
import importlib.util
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from ansible.errors import AnsibleFilterError

_POLICY_PATH = (Path(__file__).resolve().parents[2] /
                'compliance_exceptions/filter_plugins/exception_policy.py')
_SPEC = importlib.util.spec_from_file_location('autolab_exception_policy', _POLICY_PATH)
policy = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(policy)

XCCDF = '{http://checklists.nist.gov/xccdf/1.2}'
RULE_PREFIX = 'xccdf_org.ssgproject.content_rule_'
RECORD_ID = re.compile(r'[A-Z][A-Z0-9]*(-[A-Z0-9]+)+')
REQUIRED = ('id', 'control', 'profile', 'status', 'kind', 'allowed_deviation', 'reason',
            'approved_by', 'ticket', 'expires')
ALLOWED = set(REQUIRED) | {'host', 'group'}
STATES = ('pass', 'fail', 'approved_exception', 'exception_review_required',
          'not_applicable', 'unknown')


def require(condition, message):
    if not condition:
        raise AnsibleFilterError(message)


def catalogs(datastream, profiles):
    """Return {profile name: [rule IDs]} for each configured profile, from one parse."""
    require(isinstance(profiles, dict) and profiles, 'No CIS profiles are configured')
    try:
        root = ET.parse(datastream).getroot()
    except (OSError, ET.ParseError) as error:
        raise AnsibleFilterError('Cannot read the SSG datastream: %s' % error) from error
    wanted = {settings['xccdf_id']: name for name, settings in profiles.items()}
    rules = {rule.get('id') for rule in root.iter(XCCDF + 'Rule')}
    found = {}
    for profile in root.iter(XCCDF + 'Profile'):
        name = wanted.get(profile.get('id'))
        if name and name not in found:
            found[name] = [select.get('idref')[len(RULE_PREFIX):]
                           for select in profile.findall(XCCDF + 'select')
                           if select.get('selected') == 'true' and select.get('idref') in rules]
    missing = sorted(set(profiles) - set(found))
    require(not missing, 'Profiles missing from the datastream: %s' % ', '.join(missing))
    return found


def check_records(records, files, rule_catalogs, hosts, groups):
    """Validate every Git exception record, including ones for other hosts or profiles."""
    require(isinstance(records, list) and isinstance(files, list) and len(records) == len(files),
            'Exception records and file names do not line up')
    seen = set()
    for record, path in zip(records, files):
        name = Path(path).name
        require(isinstance(record, dict), '%s: record must be a mapping' % name)
        unknown = sorted(set(record) - ALLOWED)
        require(not unknown, '%s: unknown fields %s' % (name, ', '.join(unknown)))
        require(all(isinstance(record.get(key), str) and record[key].strip() for key in REQUIRED),
                '%s: every field in %s must be a non-empty string' % (name, ', '.join(REQUIRED)))
        require(RECORD_ID.fullmatch(record['id']), '%s: invalid record ID' % name)
        require(name == record['id'] + '.yml', '%s: file name must be <id>.yml' % name)
        require(record['id'] not in seen, '%s: duplicate record ID' % name)
        seen.add(record['id'])
        require(record['profile'] in rule_catalogs, '%s: unknown profile' % name)
        require(record['control'] in rule_catalogs[record['profile']],
                '%s: %s is not a rule of %s' % (name, record['control'], record['profile']))
        require(record['status'] in ('approved', 'pending', 'revoked'), '%s: invalid status' % name)
        require(record['kind'] == 'waiver', '%s: CIS exceptions are waivers' % name)
        require(re.fullmatch(r'\d{4}-\d{2}-\d{2}', record['expires']), '%s: expires must be '
                'a quoted YYYY-MM-DD date' % name)
        try:
            datetime.strptime(record['expires'], '%Y-%m-%d')
        except ValueError as error:
            raise AnsibleFilterError('%s: expires is not a real date' % name) from error
        scopes = [key for key in ('host', 'group') if key in record]
        require(len(scopes) == 1, '%s: set exactly one scope, host or group' % name)
        if scopes == ['host']:
            require(record['host'] in hosts, '%s: host is not in the inventory' % name)
        else:
            # Ansible never lists "all" in group_names, so such a record would never apply.
            require(record['group'] in groups and record['group'] != 'all',
                    '%s: group must be an inventory group other than all' % name)
    return records


def split_records(records, host, host_groups, profile):
    """Select this host's records for one profile, by scope, for the shared resolver."""
    selected = [record for record in records if record['profile'] == profile]
    return {
        'host': [record for record in selected if record.get('host') == host],
        'group': [record for record in selected if record.get('group') in host_groups],
    }


def exception_summary(resolved):
    """Rules that carry an exception, with the facts a reviewer needs."""
    summary = {}
    for rule, resolution in resolved.items():
        record = resolution['exception']
        if record:
            summary[rule] = {
                'id': record['id'], 'scope': resolution['scope'], 'status': record['status'],
                'expires': record['expires'], 'ticket': record['ticket'],
                'approved_by': record['approved_by'], 'reason': record['reason'],
                'allowed_deviation': record['allowed_deviation'],
                'active': resolution['active'], 'review_required': resolution['review_required'],
            }
    return summary


def tailoring(resolved, host, profile, settings):
    """Autotailor JSON that unselects rules with an active, approved exception.

    Expired, pending or revoked exceptions stay selected so the rule is still scanned.
    """
    unselect = sorted(rule for rule, resolution in resolved.items() if resolution['active'])
    if not unselect:
        return {}
    suffix = re.sub(r'[^a-z0-9_]', '_', host.lower())
    return {'profiles': [{
        'id': '%s_autolab_%s' % (settings['base_profile'], suffix),
        'base_profile_id': settings['base_profile'],
        'title': '%s with approved exceptions (%s)' % (settings['title'], host),
        'rules': {rule: {'evaluate': False} for rule in unselect},
    }]}


def classify(findings, resolved):
    """One row per finding with its report state; unknown results never count as passing."""
    rows = []
    for finding in findings:
        resolution = resolved.get(finding['rule_id'])
        require(resolution is not None, 'Finding %s has no resolution' % finding['rule_id'])
        record = resolution['exception']
        rows.append(dict(finding,
                         state=policy.rule_disposition(resolution, finding['result']),
                         exception_id=record.get('id', ''),
                         exception_expires=record.get('expires', '')))
    return rows


def locations(assessments, host):
    """Published 'results_host:path' of this host's findings, per assessment ('' if none)."""
    return [item.get('hosts', {}).get(host, {}).get('published', '') for item in assessments]


def parse_findings(slurp_results, where):
    """Decode slurped NDJSON, returning one findings list per location ('' gives [])."""
    import base64
    import json
    by_location = {}
    for result in slurp_results:
        text = base64.b64decode(result['content']).decode('utf-8')
        by_location[result['item']] = [json.loads(line) for line in text.splitlines() if line]
    return [by_location.get(location, []) if location else [] for location in where]


def evidence(findings_lists, assessments, resolved, host=''):
    """Classified rows and state counts for each assessment; no findings means no evidence."""
    out = []
    for findings, item in zip(findings_lists, assessments):
        rows = classify(findings, resolved) if findings else []
        native = item.get('hosts', {}).get(host, {}).get('published_native_report', '')
        out.append({'job_id': item['job_id'], 'phase': item['phase'], 'profile': item['profile'],
                    'rows': rows, 'counts': state_counts(rows), 'evidence': bool(rows),
                    'native_report': native})
    return out


def report_link(location, report_host, report_directory):
    """Relative link from <report_directory>/<run>/ to a published file on the same host."""
    if not location or ':' not in location:
        return ''
    host, path = location.split(':', 1)
    prefix = report_directory.rstrip('/') + '/'
    if host != report_host or not path.startswith(prefix):
        return ''
    return '../' + path[len(prefix):]


SEVERITY_ORDER = ('high', 'medium', 'low', 'unknown')


def _section(row):
    first = (row.get('cis_ids') or [''])[0].split('.')[0]
    return first if first.isdigit() else 'other'


def summary(rows):
    """Business summary of one scan: score, severity of failures, per-section pass rates.

    The score counts only rules that apply and are not covered by an approved
    exception; review-required and unknown results count against it, never for it.
    """
    counts = state_counts(rows)
    scored = counts['pass'] + counts['fail'] + counts['exception_review_required'] + counts['unknown']
    failing = [row for row in rows if row['state'] == 'fail']
    sections = {}
    for row in rows:
        entry = sections.setdefault(_section(row), dict.fromkeys(STATES, 0))
        entry[row['state']] += 1
    for entry in sections.values():
        total = entry['pass'] + entry['fail'] + entry['exception_review_required'] + entry['unknown']
        entry['scored'] = total
        entry['score'] = round(100.0 * entry['pass'] / total, 1) if total else None
    ordered = sorted(sections, key=lambda key: (key == 'other', int(key) if key.isdigit() else 0))
    rank = {name: index for index, name in enumerate(SEVERITY_ORDER)}
    return {
        'counts': counts,
        'total': len(rows),
        'scored': scored,
        'score': round(100.0 * counts['pass'] / scored, 1) if scored else None,
        'failing_by_severity': {name: sum(1 for row in failing if row['severity'] == name)
                                for name in SEVERITY_ORDER},
        'sections': [dict(sections[key], section=key) for key in ordered],
        'priority': sorted(failing, key=lambda row: (rank.get(row['severity'], 3),
                                                      row.get('cis_ids') or ['~'], row['rule_id'])),
    }


def changes(before_rows, after_rows):
    """Rules whose state differs between two scans, improvements first."""
    before = {row['rule_id']: row['state'] for row in before_rows}
    good = ('pass', 'approved_exception', 'not_applicable')
    out = []
    for row in after_rows:
        old = before.get(row['rule_id'], 'unknown')
        if old != row['state']:
            out.append({'rule_id': row['rule_id'], 'title': row['title'], 'before': old,
                        'after': row['state'], 'cis_ids': row.get('cis_ids', []),
                        'improved': row['state'] in good and old not in good})
    return sorted(out, key=lambda item: (not item['improved'], item['rule_id']))


def state_counts(rows):
    counts = dict.fromkeys(STATES, 0)
    for row in rows:
        counts[row['state']] += 1
    return counts


def remediation_plan(rows, requested, guard):
    """Turn the operator's selection into job_tags and skip_tags for one host.

    Only failing rules without an exception that the SSG playbook can remediate are
    applied. Rules under any exception and the lockout guard always go to skip_tags.
    """
    require(isinstance(guard, list), 'The lockout guard must be a list of rule IDs')
    by_rule = {row['rule_id']: row for row in rows}
    text = (requested or '').strip()
    if text == 'all_failed':
        wanted = sorted(rule for rule, row in by_rule.items() if row['state'] == 'fail')
    else:
        wanted = sorted(set(item for item in re.split(r'[\s,]+', text) if item))
    excepted = sorted(rule for rule, row in by_rule.items() if row['exception_id'])
    selected, dropped = [], {}
    for rule in wanted:
        row = by_rule.get(rule)
        if row is None:
            dropped[rule] = 'not a rule of this profile'
        elif rule in guard:
            dropped[rule] = 'protected by the lockout guard'
        elif row['exception_id']:
            dropped[rule] = 'covered by exception %s' % row['exception_id']
        elif row['state'] != 'fail':
            dropped[rule] = 'not failing (%s)' % row['state']
        elif not row['remediation_available']:
            dropped[rule] = 'no SSG Ansible remediation'
        else:
            selected.append(rule)
    return {
        'job_tags': selected,
        'skip_tags': sorted(set(excepted) | set(guard)),
        'dropped': dropped,
        'reboot_required': any(by_rule[rule]['reboot_required'] for rule in selected),
    }


class FilterModule:
    def filters(self):
        return {
            'cis_compliance_catalogs': catalogs,
            'cis_compliance_check_records': check_records,
            'cis_compliance_split_records': split_records,
            'cis_compliance_exception_summary': exception_summary,
            'cis_compliance_tailoring': tailoring,
            'cis_compliance_classify': classify,
            'cis_compliance_state_counts': state_counts,
            'cis_compliance_locations': locations,
            'cis_compliance_parse_findings': parse_findings,
            'cis_compliance_evidence': evidence,
            'cis_compliance_report_link': report_link,
            'cis_compliance_summary': summary,
            'cis_compliance_changes': changes,
            'cis_compliance_remediation_plan': remediation_plan,
        }
