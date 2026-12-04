"""Run with unittest in the explicitly selected supported EE through Navigator:

    python3 tests/test_cis_compliance.py -v
"""
import base64
import copy
import importlib.util
import json
from pathlib import Path
import re
import unittest

from ansible.errors import AnsibleFilterError

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / 'tests/fixtures/cis'
L2 = ROOT / 'profiles/rhel9-cis-l2/collections/ansible_collections/autolab/compliance_rhel9_cis_l2'
L1 = ROOT / 'profiles/rhel9-cis-l1/collections/ansible_collections/autolab/compliance_rhel9_cis_l1'


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ssg = load('ssg_content', L2 / 'plugins/module_utils/ssg_content.py')
cis = load('cis_compliance', ROOT / 'roles/cis_compliance/filter_plugins/cis_compliance.py')

PROFILES = {
    'cis_server_l1': {'xccdf_id': 'xccdf_org.ssgproject.content_profile_cis_server_l1',
                      'base_profile': 'cis_server_l1', 'title': 'CIS L1'},
    'cis_server_l2': {'xccdf_id': 'xccdf_org.ssgproject.content_profile_cis',
                      'base_profile': 'cis', 'title': 'CIS RHEL 9 Level 2 Server'},
}


class SsgContentTests(unittest.TestCase):
    def test_profile_selection_titles_and_references(self):
        profile = ssg.load_profile(str(FIXTURES / 'ssg-fixture-ds.xml'),
                                   'xccdf_org.ssgproject.content_profile_cis')
        self.assertEqual(profile['ssg_version'], '0.1.82')
        # Unselected rules and selected groups are not expected rules.
        self.assertEqual(profile['rules'], ['partition_for_var', 'banner_etc_issue_cis',
                                            'grub2_audit_argument', 'sshd_set_keepalive'])
        self.assertEqual(profile['metadata']['banner_etc_issue_cis']['title'],
                         'Ensure Local Login Warning Banner Is Configured Properly')
        self.assertEqual(profile['metadata']['partition_for_var']['cis_ids'], ['1.1.2.3.1'])
        # CIS Controls and PCI DSS references are not CIS Benchmark sections.
        self.assertEqual(profile['metadata']['banner_etc_issue_cis']['cis_ids'], ['1.7.2'])

    def test_unknown_profile_is_an_error(self):
        with self.assertRaises(ValueError):
            ssg.load_profile(str(FIXTURES / 'ssg-fixture-ds.xml'), 'xccdf_org.ssgproject.content_profile_x')

    def test_playbook_tags_inherit_from_blocks_and_flag_reboots(self):
        rules = ssg.playbook_rule_tags(str(FIXTURES / 'rhel9-playbook-fixture.yml'),
                                       ['banner_etc_issue_cis', 'grub2_audit_argument', 'partition_for_var'])
        self.assertEqual(rules, {'banner_etc_issue_cis': {'reboot_required': False},
                                 'grub2_audit_argument': {'reboot_required': True}})

    def test_test_result_outcomes(self):
        scan = ssg.read_test_result(str(FIXTURES / 'xccdf-results.xml'))
        self.assertEqual(scan['profile_id'],
                         'xccdf_org.ssgproject.content_profile_cis_autolab_rhel_standard')
        self.assertEqual(scan['outcomes']['banner_etc_issue_cis'], 'fail')
        self.assertNotIn('sshd_set_keepalive', scan['outcomes'])


class LayerOneParityTests(unittest.TestCase):
    """L1 is generated from L2; only the profile identity may differ."""

    SUBSTITUTIONS = (
        (r'compliance_rhel9_cis_l2', 'compliance_rhel9_cis_l1'),
        (r'content_profile_cis(?![_a-z0-9])', 'content_profile_cis_server_l1'),
        (r'rhel9-playbook-cis\.yml', 'rhel9-playbook-cis_server_l1.yml'),
        (r'cis_server_l2', 'cis_server_l1'),
        (r'Level 2 Server', 'Level 1 Server'),
        (r'CIS L2 Server', 'CIS L1 Server'),
        (r'rhel9-cis-l2', 'rhel9-cis-l1'),
    )

    def test_l1_matches_l2_after_profile_substitution(self):
        l2_root, l1_root = L2.parents[3], L1.parents[3]
        l2_files = sorted(p.relative_to(l2_root) for p in l2_root.rglob('*')
                          if p.is_file() and '__pycache__' not in p.parts)
        for relative in l2_files:
            expected = (l2_root / relative).read_text()
            for pattern, replacement in self.SUBSTITUTIONS:
                expected = re.sub(pattern, replacement, expected)
            target = Path(re.sub('compliance_rhel9_cis_l2', 'compliance_rhel9_cis_l1', str(relative)))
            with self.subTest(file=str(relative)):
                self.assertEqual((l1_root / target).read_text(), expected)


class CisFilterTests(unittest.TestCase):
    def setUp(self):
        self.record = {'id': 'CIS-EXC-001', 'profile': 'cis_server_l2',
                       'control': 'partition_for_var', 'host': 'rhel_standard',
                       'status': 'approved', 'kind': 'waiver', 'allowed_deviation': 'one volume',
                       'reason': 'lab image', 'approved_by': 'reviewer', 'ticket': 'CHG-0001',
                       'expires': '2027-06-30'}
        self.catalogs = cis.catalogs(str(FIXTURES / 'ssg-fixture-ds.xml'), PROFILES)

    def check(self, record, name=None):
        return cis.check_records([record], ['exceptions/cis/%s.yml' % (name or record['id'])],
                                 self.catalogs, ['rhel_standard', 'rhel_exception'],
                                 ['cis_targets', 'rhel'])

    def resolve(self, records, date='2026-12-04'):
        scoped = cis.split_records(records, 'rhel_standard', ['cis_targets', 'rhel'], 'cis_server_l2')
        return cis.policy.resolve_policy({
            'date': date, 'host': 'rhel_standard', 'groups': ['cis_targets', 'rhel'],
            'profile': 'cis_server_l2', 'controls': self.catalogs['cis_server_l2'],
            'group': scoped['group'], 'host_records': scoped['host'], 'control': []})

    def test_catalogs_cover_both_profiles(self):
        self.assertEqual(self.catalogs['cis_server_l1'], ['banner_etc_issue_cis', 'sshd_set_keepalive'])
        self.assertIn('partition_for_var', self.catalogs['cis_server_l2'])

    def test_seed_record_in_git_is_valid(self):
        import yaml
        path = ROOT / 'exceptions/cis/CIS-EXC-001.yml'
        record = yaml.safe_load(path.read_text())
        self.assertEqual(self.check(record), [record])

    def test_record_validation(self):
        bad = ({'control': 'sshd_set_keepalive_typo'}, {'profile': 'cis_server_l1'},
               {'host': 'not_in_inventory'}, {'status': 'approved-ish'}, {'kind': 'alternate'},
               {'expires': '2027-02-30'}, {'expires': '2027-6-30'}, {'allowed_deviation': ''},
               {'surprise': 'field'}, {'group': 'cis_targets'})
        group_all = {k: v for k, v in self.record.items() if k != 'host'}
        with self.assertRaises(AnsibleFilterError):
            self.check(dict(group_all, group='all'))
        for change in bad:
            with self.subTest(change=change):
                with self.assertRaises(AnsibleFilterError):
                    self.check(dict(self.record, **change))
        with self.assertRaises(AnsibleFilterError):
            self.check(self.record, name='OTHER-NAME-1')
        group_scoped = {k: v for k, v in self.record.items() if k != 'host'}
        self.assertTrue(self.check(dict(group_scoped, group='cis_targets')))

    def test_tailoring_unselects_only_active_exceptions(self):
        doc = cis.tailoring(self.resolve([self.record]), 'rhel_standard', 'cis_server_l2',
                            PROFILES['cis_server_l2'])
        self.assertEqual(doc['profiles'][0]['id'], 'cis_autolab_rhel_standard')
        self.assertEqual(doc['profiles'][0]['base_profile_id'], 'cis')
        self.assertEqual(doc['profiles'][0]['rules'], {'partition_for_var': {'evaluate': False}})
        expired = self.resolve([dict(self.record, expires='2026-12-03')])
        self.assertEqual(cis.tailoring(expired, 'rhel_standard', 'cis_server_l2',
                                       PROFILES['cis_server_l2']), {})

    def findings(self, results):
        rows = []
        for rule, result in results.items():
            rows.append({'rule_id': rule, 'result': result, 'remediation_available': rule != 'partition_for_var',
                         'reboot_required': rule == 'grub2_audit_argument', 'ssg_version': '0.1.82'})
        return rows

    def test_classify_states_and_plan(self):
        findings = self.findings({'partition_for_var': 'notselected', 'banner_etc_issue_cis': 'fail',
                                  'grub2_audit_argument': 'fail', 'sshd_set_keepalive': 'missing'})
        rows = cis.classify(findings, self.resolve([self.record]))
        states = {row['rule_id']: row['state'] for row in rows}
        self.assertEqual(states, {'partition_for_var': 'approved_exception', 'banner_etc_issue_cis': 'fail',
                                  'grub2_audit_argument': 'fail', 'sshd_set_keepalive': 'unknown'})
        self.assertEqual(cis.state_counts(rows)['fail'], 2)
        guard = ['sudo_remove_nopasswd']
        plan = cis.remediation_plan(rows, 'banner_etc_issue_cis, partition_for_var sshd_set_keepalive '
                                          'sudo_remove_nopasswd medium_severity', guard)
        self.assertEqual(plan['job_tags'], ['banner_etc_issue_cis'])
        self.assertEqual(plan['skip_tags'], ['partition_for_var', 'sudo_remove_nopasswd'])
        self.assertFalse(plan['reboot_required'])
        self.assertEqual(sorted(plan['dropped']), ['medium_severity', 'partition_for_var',
                                                   'sshd_set_keepalive', 'sudo_remove_nopasswd'])
        everything = cis.remediation_plan(rows, 'all_failed', guard)
        self.assertEqual(everything['job_tags'], ['banner_etc_issue_cis', 'grub2_audit_argument'])
        self.assertTrue(everything['reboot_required'])
        self.assertEqual(cis.remediation_plan(rows, '', guard)['job_tags'], [])

    def test_expired_exception_is_review_required_and_never_remediated(self):
        findings = self.findings({'partition_for_var': 'fail', 'banner_etc_issue_cis': 'pass',
                                  'grub2_audit_argument': 'pass', 'sshd_set_keepalive': 'pass'})
        rows = cis.classify(findings, self.resolve([dict(self.record, expires='2026-12-03')]))
        self.assertEqual(rows[0]['state'], 'exception_review_required')
        plan = cis.remediation_plan(rows, 'all_failed', [])
        self.assertEqual(plan['job_tags'], [])
        self.assertIn('partition_for_var', plan['skip_tags'])

    def test_evidence_keeps_missing_hosts_visible(self):
        assessments = [{'job_id': 10, 'phase': 'before', 'profile': 'cis_server_l2',
                        'hosts': {'rhel_standard': {'published': 'rhel_standard:/r/10/a.ndjson'}}},
                       {'job_id': 11, 'phase': 'after', 'profile': 'cis_server_l2', 'hosts': {}}]
        where = cis.locations(assessments, 'rhel_standard')
        self.assertEqual(where, ['rhel_standard:/r/10/a.ndjson', ''])
        findings = self.findings({'partition_for_var': 'notselected', 'banner_etc_issue_cis': 'pass',
                                  'grub2_audit_argument': 'pass', 'sshd_set_keepalive': 'pass'})
        payload = base64.b64encode('\n'.join(json.dumps(f) for f in findings).encode()).decode()
        parsed = cis.parse_findings([{'item': where[0], 'content': payload}], where)
        self.assertEqual(len(parsed[0]), 4)
        self.assertEqual(parsed[1], [])
        evidence = cis.evidence(parsed, assessments, self.resolve([self.record]))
        self.assertTrue(evidence[0]['evidence'])
        self.assertFalse(evidence[1]['evidence'])
        self.assertEqual(evidence[0]['counts']['approved_exception'], 1)

    def test_native_report_links_are_relative_and_same_host_only(self):
        link = cis.report_link('rhel_standard:/var/tmp/auto-lab-reports/cis-scans/7/h-report.html',
                               'rhel_standard', '/var/tmp/auto-lab-reports')
        self.assertEqual(link, '../cis-scans/7/h-report.html')
        self.assertEqual(cis.report_link('other:/var/tmp/auto-lab-reports/x.html', 'rhel_standard',
                                         '/var/tmp/auto-lab-reports'), '')
        self.assertEqual(cis.report_link('rhel_standard:/var/tmp/elsewhere/x.html', 'rhel_standard',
                                         '/var/tmp/auto-lab-reports'), '')
        self.assertEqual(cis.report_link('', 'rhel_standard', '/r'), '')

    def test_business_summary_scores_only_scored_rules(self):
        rows = [
            {'rule_id': 'a', 'title': 'A', 'severity': 'high', 'cis_ids': ['1.2.3'], 'state': 'fail'},
            {'rule_id': 'b', 'title': 'B', 'severity': 'low', 'cis_ids': ['1.4'], 'state': 'pass'},
            {'rule_id': 'c', 'title': 'C', 'severity': 'medium', 'cis_ids': ['5.1'], 'state': 'pass'},
            {'rule_id': 'd', 'title': 'D', 'severity': 'medium', 'cis_ids': ['5.2'], 'state': 'approved_exception'},
            {'rule_id': 'e', 'title': 'E', 'severity': 'low', 'cis_ids': [], 'state': 'not_applicable'},
            {'rule_id': 'f', 'title': 'F', 'severity': 'medium', 'cis_ids': ['enable_x'], 'state': 'unknown'},
        ]
        result = cis.summary(rows)
        # pass 2 of scored 4 (fail, pass, pass, unknown); exception and N/A excluded.
        self.assertEqual((result['scored'], result['score']), (4, 50.0))
        self.assertEqual(result['failing_by_severity']['high'], 1)
        self.assertEqual([s['section'] for s in result['sections']], ['1', '5', 'other'])
        self.assertEqual(result['sections'][1]['score'], 100.0)
        self.assertEqual(result['priority'][0]['rule_id'], 'a')
        self.assertIsNone(cis.summary([])['score'])

    def test_changes_list_improvements_first(self):
        before = [{'rule_id': 'a', 'title': 'A', 'state': 'fail'},
                  {'rule_id': 'b', 'title': 'B', 'state': 'pass'},
                  {'rule_id': 'c', 'title': 'C', 'state': 'pass'}]
        after = [{'rule_id': 'a', 'title': 'A', 'state': 'pass'},
                 {'rule_id': 'b', 'title': 'B', 'state': 'fail'},
                 {'rule_id': 'c', 'title': 'C', 'state': 'pass'}]
        result = cis.changes(before, after)
        self.assertEqual([(c['rule_id'], c['improved']) for c in result], [('a', True), ('b', False)])

    def test_exception_summary_reports_review_state(self):
        summary = cis.exception_summary(self.resolve([copy.deepcopy(self.record)], date='2027-07-01'))
        self.assertEqual(list(summary), ['partition_for_var'])
        self.assertTrue(summary['partition_for_var']['review_required'])



class SetStatsKeyTests(unittest.TestCase):
    """set_stats does not template mapping keys; a '{{ }}' key reaches artifacts verbatim."""

    def test_no_templated_keys_in_set_stats_data(self):
        import yaml
        offenders = []

        def walk(node, path):
            if isinstance(node, dict):
                stats = node.get('ansible.builtin.set_stats') or node.get('set_stats')
                if isinstance(stats, dict):
                    def keys(data):
                        if isinstance(data, dict):
                            for key, value in data.items():
                                if '{{' in str(key):
                                    offenders.append('%s: %s' % (path, key))
                                keys(value)
                    keys(stats.get('data'))
                for value in node.values():
                    walk(value, path)
            elif isinstance(node, list):
                for value in node:
                    walk(value, path)

        for base in ('roles', 'profiles', 'playbooks'):
            for path in sorted((ROOT / base).rglob('*.yml')):
                walk(yaml.safe_load(path.read_text()), path.relative_to(ROOT))
        self.assertEqual(offenders, [])

if __name__ == '__main__':
    unittest.main()
