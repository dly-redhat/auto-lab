"""Resolve reviewed exceptions without turning waivers or missing evidence into passes.

Serves the fixed SNMP/banner demo catalog and rule-ID profiles such as CIS.
"""
from datetime import datetime
import re

from ansible.errors import AnsibleFilterError

# The SNMP/banner demo keeps its fixed three-control catalog and value rules.
DEMO_PROFILE = 'linux_demo'
CONTROLS = ('snmp_service', 'snmp_community', 'console_login_banner')
# Any other profile (for example cis_server_l2) supplies its own catalog of rule IDs,
# such as SCAP Security Guide rule IDs. Those records are waivers with a stated deviation.
RULE_ID = re.compile(r'[a-z0-9][a-z0-9_-]*')
CIS_RESULTS = {'pass': 'pass', 'fixed': 'pass', 'fail': 'fail', 'notapplicable': 'not_applicable'}


def require(condition, message):
    if not condition:
        raise AnsibleFilterError(message)


def iso_date(value):
    require(isinstance(value, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', value),
            'Exception dates must be quoted YYYY-MM-DD strings')
    try:
        return datetime.strptime(value, '%Y-%m-%d').date()
    except ValueError as error:
        raise AnsibleFilterError('Exception date is not a real calendar date') from error


def control_catalog(data):
    """Return the controls an exception may name for the requested profile."""
    if data['profile'] == DEMO_PROFILE:
        return CONTROLS
    controls = data.get('controls')
    require(isinstance(controls, list) and controls and
            all(isinstance(item, str) and RULE_ID.fullmatch(item) for item in controls),
            'This profile needs a catalog of lowercase rule IDs')
    require(len(set(controls)) == len(controls), 'Duplicate rule ID in the catalog')
    return tuple(controls)


def resolve_policy(data):
    """Explicit precedence: control record > host record > group record.

    Validate every supplied record and reject ambiguous same-level matches.
    An expired/revoked higher-priority record blocks fallback and enforcement.
    """
    today = iso_date(data['date'])
    demo = data['profile'] == DEMO_PROFILE
    candidates = {control: [] for control in control_catalog(data)}
    ids = set()
    for rank, scope in enumerate(('group', 'host', 'control')):
        records = data.get('host_records' if scope == 'host' else scope, [])
        require(isinstance(records, list), f'{scope} exceptions must be a list')
        for record in records:
            require(isinstance(record, dict), 'Exception records must be mappings')
            required = ('id', 'control', 'profile', 'status', 'kind', 'reason',
                        'approved_by', 'ticket', 'expires')
            require(all(isinstance(record.get(key), str) and record[key].strip()
                        for key in required), 'Exception metadata is incomplete')
            require(record['id'] not in ids, 'Duplicate exception ID')
            ids.add(record['id'])
            require(record['control'] in candidates,
                    'Unknown demo control ID' if demo else 'Rule ID is not in this profile')
            require(record['profile'] == data['profile'], 'Exception profile mismatch')
            require(record['status'] in ('approved', 'pending', 'revoked'),
                    'Invalid exception approval status')
            require(record['kind'] in ('alternate', 'waiver'), 'Invalid exception kind')
            expiry = iso_date(record['expires'])
            if scope == 'group':
                require(record.get('group') in data['groups'], 'Exception group scope mismatch')
            else:
                require(record.get('host') == data['host'], 'Exception host scope mismatch')
            value = record.get('value', {})
            require(isinstance(value, dict), 'Exception value must be a mapping')
            if not demo:
                require(record['kind'] == 'waiver' and not value,
                        'Rule exceptions are waivers without an alternate value')
                require(isinstance(record.get('allowed_deviation'), str)
                        and record['allowed_deviation'].strip(),
                        'Rule exceptions must state the allowed deviation')
            elif record['kind'] == 'waiver':
                require(not value, 'A waiver cannot also supply an alternate value')
            elif record['control'] == 'snmp_service':
                require(set(value) == {'enabled'} and type(value['enabled']) is bool,
                        'SNMP service alternate requires only a boolean enabled value')
            elif record['control'] == 'snmp_community':
                require(set(value) == {'community_ref'} and isinstance(value['community_ref'], str)
                        and re.fullmatch(r'[a-z][a-z0-9_]*', value['community_ref']),
                        'SNMP community alternate requires a credential reference, not a secret')
            else:
                require(set(value) == {'text'} and isinstance(value['text'], str)
                        and value['text'].strip() and value['text'].endswith('\n'),
                        'Banner alternate requires newline-terminated text')
            candidates[record['control']].append((rank, scope, record, expiry))
    resolutions = {}
    for control, matches in candidates.items():
        ranks = [item[0] for item in matches]
        require(len(ranks) == len(set(ranks)), f'Ambiguous exceptions for {control}')
        selected = max(matches, key=lambda item: item[0]) if matches else None
        record = selected[2] if selected else {}
        active = bool(selected and record['status'] == 'approved' and selected[3] >= today)
        resolutions[control] = {
            'exception': record, 'scope': selected[1] if selected else 'baseline',
            'active': active, 'review_required': bool(selected and not active),
            'waived': bool(active and record['kind'] == 'waiver'),
            'value': record.get('value', {}) if active else {},
            'superseded_ids': [item[2]['id'] for item in matches if item is not selected],
        }
    return resolutions


def disposition(resolution, baseline, effective, applicable=True, evidence=True):
    if not evidence:
        return 'unknown'
    if resolution['review_required']:
        return 'exception_review_required'
    if not applicable:
        return 'not_applicable'
    if resolution['waived']:
        return 'approved_waiver'
    if not effective:
        return 'drift'
    if resolution['active'] and not baseline:
        return 'approved_deviation'
    return 'pass'


def rule_disposition(resolution, result):
    """Classify one scanner result for a rule-ID profile.

    Expired, pending or revoked exceptions are never a silent pass, whatever the scan says.
    """
    if resolution['review_required']:
        return 'exception_review_required'
    if resolution['active']:
        return 'approved_exception'
    return CIS_RESULTS.get(result, 'unknown')


class FilterModule:
    def filters(self):
        return {'exception_policy_resolve': resolve_policy,
                'exception_policy_disposition': disposition,
                'exception_policy_rule_disposition': rule_disposition}
