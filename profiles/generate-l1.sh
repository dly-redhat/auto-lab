#!/bin/sh
# Regenerate profiles/rhel9-cis-l1 from profiles/rhel9-cis-l2. Edit L2 only, then run
# this from the repository root. tests/test_cis_compliance.py checks the result.
set -eu
cd "$(dirname "$0")"
rm -rf rhel9-cis-l1
cp -R rhel9-cis-l2 rhel9-cis-l1
find rhel9-cis-l1 -name __pycache__ -type d -prune -exec rm -rf {} +
mv rhel9-cis-l1/collections/ansible_collections/autolab/compliance_rhel9_cis_l2 \
   rhel9-cis-l1/collections/ansible_collections/autolab/compliance_rhel9_cis_l1
find rhel9-cis-l1 -type f -exec perl -pi -e '
  s/compliance_rhel9_cis_l2/compliance_rhel9_cis_l1/g;
  s/content_profile_cis(?![_a-z0-9])/content_profile_cis_server_l1/g;
  s/rhel9-playbook-cis\.yml/rhel9-playbook-cis_server_l1.yml/g;
  s/cis_server_l2/cis_server_l1/g;
  s/Level 2 Server/Level 1 Server/g;
  s/CIS L2 Server/CIS L1 Server/g;
  s/rhel9-cis-l2/rhel9-cis-l1/g' {} +
