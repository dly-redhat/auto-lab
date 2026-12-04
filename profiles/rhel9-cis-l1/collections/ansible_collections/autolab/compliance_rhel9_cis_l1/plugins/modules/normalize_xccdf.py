#!/usr/bin/python
# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see https://www.gnu.org/licenses/gpl-3.0.txt)
from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r'''
module: normalize_xccdf
short_description: Convert OpenSCAP XCCDF results to per-host Common Findings Format NDJSON
description:
  - Reads an C(oscap xccdf eval --results) file and writes one JSON object per rule
    selected by the base SSG profile, so every expected rule appears even when a
    tailoring file unselected it or the scan did not report it.
  - Rule IDs drop the C(xccdf_org.ssgproject.content_rule_) prefix so they match the
    tags in the SCAP Security Guide Ansible remediation playbooks.
  - Runs on the execution node (delegate to localhost); it never contacts targets.
options:
  src:
    description: XCCDF results file fetched from the target.
    type: path
    required: true
  dest:
    description: NDJSON file to write; replaced atomically.
    type: path
    required: true
  host:
    description: Inventory hostname the results belong to.
    type: str
    required: true
  datastream:
    description: SSG source datastream used for the scan.
    type: path
    required: true
  profile_id:
    description: Base (untailored) XCCDF profile ID that defines the expected rules.
    type: str
    required: true
  remediation_playbook:
    description: SSG Ansible playbook for the same profile, used to flag remediable rules.
    type: path
    required: true
  batch_size:
    description: Findings buffered before each write.
    type: int
    default: 500
author: Auto Lab
'''

RETURN = r'''
ssg_version:
  description: SSG (benchmark) version of the datastream.
  type: str
  returned: success
counts:
  description: Number of findings per XCCDF result value.
  type: dict
  returned: success
rule_count:
  description: Rules selected by the base profile (lines written).
  type: int
  returned: success
'''

import json
import os
import tempfile

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.autolab.compliance_rhel9_cis_l1.plugins.module_utils.ssg_content import (
    load_profile, playbook_rule_tags, read_test_result)


def build_findings(params):
    profile = load_profile(params['datastream'], params['profile_id'])
    scan = read_test_result(params['src'])
    remediable = playbook_rule_tags(params['remediation_playbook'], profile['rules'])
    for rule_id in profile['rules']:
        meta = profile['metadata'][rule_id]
        yield {
            'schema': 'autolab.cff/1',
            'host': params['host'],
            'profile_id': params['profile_id'],
            'evaluated_profile_id': scan['profile_id'],
            'profile_title': profile['profile_title'],
            'ssg_version': profile['ssg_version'],
            'scan_start': scan['start_time'],
            'scan_end': scan['end_time'],
            'rule_id': rule_id,
            'title': meta['title'],
            'severity': meta['severity'],
            'cis_ids': meta['cis_ids'],
            # A selected rule the scanner did not report is evidence of nothing.
            'result': scan['outcomes'].get(rule_id, 'missing'),
            'remediation_available': rule_id in remediable,
            'reboot_required': remediable.get(rule_id, {}).get('reboot_required', False),
        }


def main():
    module = AnsibleModule(
        argument_spec=dict(
            src=dict(type='path', required=True),
            dest=dict(type='path', required=True),
            host=dict(type='str', required=True),
            datastream=dict(type='path', required=True),
            profile_id=dict(type='str', required=True),
            remediation_playbook=dict(type='path', required=True),
            batch_size=dict(type='int', default=500),
        ),
        supports_check_mode=False,
    )
    params = module.params
    if params['batch_size'] < 1:
        module.fail_json(msg='batch_size must be at least 1')

    counts = {}
    total = 0
    ssg_version = ''
    directory = os.path.dirname(params['dest']) or '.'
    handle, temporary = tempfile.mkstemp(dir=directory, prefix='.findings-')
    try:
        with os.fdopen(handle, 'w') as output:
            batch = []
            for finding in build_findings(params):
                ssg_version = finding['ssg_version']
                counts[finding['result']] = counts.get(finding['result'], 0) + 1
                total += 1
                batch.append(json.dumps(finding, sort_keys=True))
                if len(batch) >= params['batch_size']:
                    output.write('\n'.join(batch) + '\n')
                    batch = []
            if batch:
                output.write('\n'.join(batch) + '\n')
        os.chmod(temporary, 0o600)
        os.rename(temporary, params['dest'])
    except (IOError, OSError, ValueError) as error:
        if os.path.exists(temporary):
            os.unlink(temporary)
        module.fail_json(msg='Cannot normalize %s: %s' % (params['src'], error))

    module.exit_json(changed=True, ssg_version=ssg_version, counts=counts,
                     rule_count=total, dest=params['dest'])


if __name__ == '__main__':
    main()
