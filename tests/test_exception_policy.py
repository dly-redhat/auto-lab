"""Run with unittest in the explicitly selected supported EE through Navigator."""
import copy
import importlib.util
from pathlib import Path
import unittest

from ansible.errors import AnsibleFilterError

path = Path(__file__).resolve().parents[1] / 'roles/compliance_exceptions/filter_plugins/exception_policy.py'
spec = importlib.util.spec_from_file_location('exception_policy', path)
policy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(policy)


class ExceptionPolicyTests(unittest.TestCase):
    def setUp(self):
        self.data = {'date': '2026-10-23', 'host': 'server1', 'groups': ['database_servers'],
                     'profile': 'linux_demo', 'group': [], 'host_records': [], 'control': []}
        self.record = {'id': 'EXC-001', 'control': 'snmp_service', 'profile': 'linux_demo',
                       'group': 'database_servers', 'status': 'approved', 'kind': 'alternate',
                       'reason': 'Approved database policy', 'approved_by': 'reviewer',
                       'ticket': 'CHG-001', 'expires': '2026-12-31', 'value': {'enabled': False}}

    def resolved(self, control='snmp_service'):
        return policy.resolve_policy(self.data)[control]

    def test_baseline_pass_and_drift(self):
        self.assertEqual(policy.disposition(self.resolved(), True, True), 'pass')
        self.assertEqual(policy.disposition(self.resolved(), False, False), 'drift')

    def test_group_alternate_is_enforced_not_blanket_skipped(self):
        self.data['group'] = [self.record]
        result = self.resolved()
        self.assertEqual(result['value'], {'enabled': False})
        self.assertEqual(policy.disposition(result, False, True), 'approved_deviation')
        self.assertEqual(policy.disposition(result, False, False), 'drift')

    def test_host_overrides_group_and_retains_provenance(self):
        self.data['group'] = [self.record]
        self.data['host_records'] = [dict(self.record, id='EXC-002', host='server1', value={'enabled': True})]
        result = self.resolved()
        self.assertEqual(result['scope'], 'host')
        self.assertEqual(result['value'], {'enabled': True})
        self.assertEqual(result['superseded_ids'], ['EXC-001'])

    def test_control_waiver_never_becomes_a_pass(self):
        self.data['control'] = [dict(self.record, host='server1', kind='waiver', value={})]
        for matches in (True, False):
            self.assertEqual(policy.disposition(self.resolved(), matches, matches), 'approved_waiver')

    def test_expired_high_priority_record_blocks_fallback(self):
        self.data['group'] = [self.record]
        self.data['control'] = [dict(self.record, id='EXC-002', host='server1', expires='2000-01-01')]
        result = self.resolved()
        self.assertTrue(result['review_required'])
        self.assertEqual(result['value'], {})
        self.assertEqual(policy.disposition(result, True, True), 'exception_review_required')

    def test_expiry_includes_whole_utc_date(self):
        self.data['group'] = [dict(self.record, expires=self.data['date'])]
        self.assertTrue(self.resolved()['active'])

    def test_revoked_and_pending_are_not_active(self):
        for status in ('revoked', 'pending'):
            self.data['group'] = [dict(self.record, status=status)]
            self.assertTrue(self.resolved()['review_required'])

    def test_unknown_and_not_applicable_are_distinct(self):
        self.assertEqual(policy.disposition(self.resolved(), False, False, evidence=False), 'unknown')
        self.assertEqual(policy.disposition(self.resolved(), False, False, applicable=False), 'not_applicable')

    def test_scope_date_metadata_control_and_boolean_validation(self):
        for change in ({'group': 'wrong'}, {'profile': 'wrong'}, {'expires': '2026-02-30'},
                       {'expires': '2026-1-1'}, {'ticket': ''}, {'control': 'CIS-1.1'},
                       {'value': {'enabled': 'false'}}, {'kind': 'waiver', 'value': {'enabled': False}}):
            with self.subTest(change=change):
                self.data['group'] = [dict(self.record, **change)]
                with self.assertRaises(AnsibleFilterError):
                    self.resolved()

    def test_duplicate_ids_and_same_priority_ambiguity_are_rejected(self):
        for second in (copy.deepcopy(self.record), dict(self.record, id='EXC-OTHER')):
            self.data['group'] = [self.record, second]
            with self.assertRaises(AnsibleFilterError):
                self.resolved()

    def test_host_scope_mismatch_is_rejected(self):
        self.data['host_records'] = [dict(self.record, host='wrong')]
        with self.assertRaises(AnsibleFilterError):
            self.resolved()

    def test_community_is_a_reference_not_a_secret(self):
        self.data['host_records'] = [dict(self.record, host='server1', control='snmp_community',
                                          value={'community_ref': 'special'})]
        self.assertEqual(self.resolved('snmp_community')['value'], {'community_ref': 'special'})
        self.data['host_records'][0]['value'] = {'community': 'not-allowed'}
        with self.assertRaises(AnsibleFilterError):
            self.resolved()


class RuleProfileTests(unittest.TestCase):
    """Rule-ID profiles (CIS) reuse the same model without the SNMP value rules."""

    def setUp(self):
        self.data = {'date': '2026-12-04', 'host': 'rhel_standard', 'groups': ['cis_targets'],
                     'profile': 'cis_server_l2', 'controls': ['partition_for_var', 'banner_etc_issue_cis'],
                     'group': [], 'host_records': [], 'control': []}
        self.record = {'id': 'CIS-EXC-001', 'control': 'partition_for_var',
                       'profile': 'cis_server_l2', 'host': 'rhel_standard', 'status': 'approved',
                       'kind': 'waiver', 'allowed_deviation': '/var stays on the root filesystem',
                       'reason': 'Lab guest has one root volume', 'approved_by': 'reviewer',
                       'ticket': 'CHG-001', 'expires': '2027-06-30'}

    def resolved(self, rule='partition_for_var'):
        return policy.resolve_policy(self.data)[rule]

    def test_any_catalog_rule_id_is_accepted(self):
        self.data['host_records'] = [self.record]
        result = self.resolved()
        self.assertTrue(result['active'])
        self.assertEqual(policy.rule_disposition(result, 'notselected'), 'approved_exception')
        self.assertEqual(policy.rule_disposition(self.resolved('banner_etc_issue_cis'), 'fail'), 'fail')

    def test_expired_exception_requires_review_and_never_passes(self):
        self.data['host_records'] = [dict(self.record, expires='2026-12-03')]
        for scanned in ('pass', 'fail', 'notselected'):
            self.assertEqual(policy.rule_disposition(self.resolved(), scanned),
                             'exception_review_required')

    def test_scanner_results_map_to_report_states(self):
        baseline = self.resolved()
        expected = {'pass': 'pass', 'fixed': 'pass', 'fail': 'fail', 'notapplicable': 'not_applicable',
                    'error': 'unknown', 'notchecked': 'unknown', 'notselected': 'unknown',
                    'missing': 'unknown'}
        for scanned, state in expected.items():
            self.assertEqual(policy.rule_disposition(baseline, scanned), state)

    def test_rule_records_are_validated(self):
        for change in ({'control': 'not_in_catalog'}, {'kind': 'alternate'}, {'allowed_deviation': ''},
                       {'value': {'text': 'x'}}, {'profile': 'cis_server_l1'}, {'expires': '2027-02-30'},
                       {'host': 'rhel_exception'}):
            with self.subTest(change=change):
                self.data['host_records'] = [dict(self.record, **change)]
                with self.assertRaises(AnsibleFilterError):
                    self.resolved()

    def test_catalog_is_required_and_validated(self):
        for controls in (None, [], ['Bad-ID'], ['dup', 'dup']):
            with self.subTest(controls=controls):
                self.data['controls'] = controls
                with self.assertRaises(AnsibleFilterError):
                    policy.resolve_policy(self.data)

    def test_ssg_rule_ids_with_hyphens_are_valid(self):
        self.data['controls'].append('package_net-snmp_removed')
        self.data['host_records'] = [dict(self.record, control='package_net-snmp_removed')]
        self.assertTrue(self.resolved('package_net-snmp_removed')['active'])

    def test_demo_profile_ignores_supplied_catalog(self):
        demo = {'date': '2026-12-04', 'host': 'h', 'groups': [], 'profile': 'linux_demo',
                'controls': ['partition_for_var'], 'group': [], 'host_records': [], 'control': []}
        self.assertEqual(sorted(policy.resolve_policy(demo)), sorted(policy.CONTROLS))


if __name__ == '__main__':
    unittest.main()
