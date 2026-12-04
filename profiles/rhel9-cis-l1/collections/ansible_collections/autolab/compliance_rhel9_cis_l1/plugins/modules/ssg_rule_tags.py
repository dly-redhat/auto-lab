#!/usr/bin/python
# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see https://www.gnu.org/licenses/gpl-3.0.txt)
from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r'''
module: ssg_rule_tags
short_description: List the profile rule IDs an SSG remediation playbook can apply
description:
  - Returns the rule IDs selected by an SSG profile that appear as task tags in the
    matching SSG Ansible playbook, with each rule's reboot flag.
  - Used to reject remediation job tags that are not rule IDs, such as severity or
    strategy tags that would select large groups of tasks.
options:
  datastream:
    description: SSG source datastream.
    type: path
    required: true
  profile_id:
    description: XCCDF profile ID of the playbook's profile.
    type: str
    required: true
  playbook:
    description: SSG Ansible playbook for that profile.
    type: path
    required: true
author: Auto Lab
'''

RETURN = r'''
rules:
  description: Remediable rule IDs, each mapped to a dict with a boolean reboot_required.
  type: dict
  returned: success
ssg_version:
  description: SSG (benchmark) version of the datastream.
  type: str
  returned: success
'''

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.autolab.compliance_rhel9_cis_l1.plugins.module_utils.ssg_content import (
    load_profile, playbook_rule_tags)


def main():
    module = AnsibleModule(
        argument_spec=dict(
            datastream=dict(type='path', required=True),
            profile_id=dict(type='str', required=True),
            playbook=dict(type='path', required=True),
        ),
        supports_check_mode=True,
    )
    try:
        profile = load_profile(module.params['datastream'], module.params['profile_id'])
        rules = playbook_rule_tags(module.params['playbook'], profile['rules'])
    except (IOError, OSError, ValueError) as error:
        module.fail_json(msg=str(error))
    module.exit_json(changed=False, rules=rules, ssg_version=profile['ssg_version'])


if __name__ == '__main__':
    main()
