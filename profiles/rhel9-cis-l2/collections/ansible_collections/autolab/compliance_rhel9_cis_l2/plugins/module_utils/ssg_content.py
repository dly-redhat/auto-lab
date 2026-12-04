# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see https://www.gnu.org/licenses/gpl-3.0.txt)
"""Read SCAP Security Guide (SSG) content shipped in the execution environment.

Shared by the normalize_xccdf and ssg_rule_tags modules. Only the Python
standard library and PyYAML (always present with ansible-core) are used.
"""
from __future__ import absolute_import, division, print_function
__metaclass__ = type

import xml.etree.ElementTree as ET

XCCDF = '{http://checklists.nist.gov/xccdf/1.2}'
RULE_PREFIX = 'xccdf_org.ssgproject.content_rule_'
PROFILE_PREFIX = 'xccdf_org.ssgproject.content_profile_'
# Only CIS Benchmark section numbers. SSG also cites the CIS Controls catalogue
# (cisecurity.org/controls/) and PCI DSS (pcisecuritystandards.org); exclude both.
CIS_BENCHMARK_REFERENCE = 'https://www.cisecurity.org/benchmark/'


def short_rule_id(idref):
    """Strip the SSG XCCDF prefix so IDs match the SSG remediation tags."""
    if idref.startswith(RULE_PREFIX):
        return idref[len(RULE_PREFIX):]
    return idref


def _benchmark(root):
    for benchmark in root.iter(XCCDF + 'Benchmark'):
        return benchmark
    raise ValueError('The datastream contains no XCCDF 1.2 Benchmark')


def load_profile(datastream, profile_id):
    """Return the SSG version, profile title, selected rule IDs and rule metadata."""
    benchmark = _benchmark(ET.parse(datastream).getroot())
    profile = None
    for candidate in benchmark.iter(XCCDF + 'Profile'):
        if candidate.get('id') == profile_id:
            profile = candidate
            break
    if profile is None:
        raise ValueError('Profile %s is not in %s' % (profile_id, datastream))

    metadata = {}
    for rule in benchmark.iter(XCCDF + 'Rule'):
        references = set()
        for reference in rule.findall(XCCDF + 'reference'):
            if reference.text and (reference.get('href') or '').startswith(CIS_BENCHMARK_REFERENCE):
                references.add(reference.text.strip())
        metadata[short_rule_id(rule.get('id'))] = {
            'title': ' '.join((rule.findtext(XCCDF + 'title') or '').split()),
            'severity': rule.get('severity', 'unknown'),
            'cis_ids': sorted(references),
        }

    selected = []
    for select in profile.findall(XCCDF + 'select'):
        rule_id = short_rule_id(select.get('idref', ''))
        if select.get('selected') == 'true' and rule_id in metadata and rule_id not in selected:
            selected.append(rule_id)

    return {
        'ssg_version': (benchmark.findtext(XCCDF + 'version') or '').strip(),
        'profile_title': ' '.join((profile.findtext(XCCDF + 'title') or '').split()),
        'rules': selected,
        'metadata': dict((rule_id, metadata[rule_id]) for rule_id in selected),
    }


def playbook_rule_tags(playbook, rule_ids):
    """Map each profile rule ID that has an SSG Ansible task to its reboot flag.

    Tags on a block apply to the tasks inside it, so they are inherited while walking.
    """
    import yaml
    loader = getattr(yaml, 'CSafeLoader', yaml.SafeLoader)
    with open(playbook, 'r') as handle:
        plays = yaml.load(handle, Loader=loader) or []
    known = set(rule_ids)
    found = {}

    def walk(tasks, inherited):
        for task in tasks or []:
            if not isinstance(task, dict):
                continue
            tags = task.get('tags') or []
            if not isinstance(tags, list):
                tags = [tags]
            tags = set(str(tag) for tag in tags) | inherited
            for rule_id in tags & known:
                entry = found.setdefault(rule_id, {'reboot_required': False})
                entry['reboot_required'] = entry['reboot_required'] or 'reboot_required' in tags
            for key in ('block', 'rescue', 'always'):
                walk(task.get(key), tags)

    for play in plays:
        if isinstance(play, dict):
            for key in ('pre_tasks', 'tasks', 'post_tasks'):
                walk(play.get(key), set())
    return found


def read_test_result(results):
    """Return the TestResult profile, times and a rule-result map from oscap output."""
    root = ET.parse(results).getroot()
    test_result = None
    for candidate in root.iter(XCCDF + 'TestResult'):
        test_result = candidate
    if test_result is None:
        raise ValueError('%s contains no XCCDF TestResult' % results)
    profile = test_result.find(XCCDF + 'profile')
    outcomes = {}
    for rule_result in test_result.findall(XCCDF + 'rule-result'):
        outcomes[short_rule_id(rule_result.get('idref', ''))] = (
            rule_result.findtext(XCCDF + 'result') or 'unknown').strip()
    return {
        'profile_id': profile.get('idref') if profile is not None else '',
        'start_time': test_result.get('start-time', ''),
        'end_time': test_result.get('end-time', ''),
        'outcomes': outcomes,
    }
