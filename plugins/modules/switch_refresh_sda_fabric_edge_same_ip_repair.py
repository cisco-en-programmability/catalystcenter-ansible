# Copyright (c) 2026 Cisco Systems
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r"""
---
module: switch_refresh_sda_fabric_edge_same_ip_repair
short_description: Prepare a recovery snapshot for an SDA edge switch serial correction
description:
  - Controller-local action used by the C(switch_refresh_sda_fabric_edge_same_ip) role during restore.
  - Validates explicitly declared replacement serial corrections against the saved source snapshot.
  - Writes a separate recovery snapshot or validates a matching recovery snapshot from a previous attempt.
version_added: '2.14.0'
author:
  - Vivek Raj Penke (@vpenke)
notes:
  - The role supplies the inputs and holds the source snapshot lock when calling this action.
  - Run serial correction through the role, which validates live inventory and LAN Automation state before onboarding.
attributes:
  action:
    description: Runs entirely through the action plugin on the Ansible controller.
    support: full
  check_mode:
    description: The enclosing role rejects check mode.
    support: none
  diff_mode:
    description: Reports the recovery snapshot path and corrected targets.
    support: none
options:
  source:
    description: Absolute path to the original snapshot directory on the Ansible controller.
    type: path
    required: true
  destination:
    description: Absolute path to the separate recovery snapshot directory on the Ansible controller.
    type: path
    required: true
  batches:
    description: Full role batch input with the corrected replacement serials.
    type: list
    elements: dict
    required: true
  plans:
    description: Validated batch plans derived by the role from O(batches).
    type: list
    elements: dict
    required: true
  corrections:
    description: Declared serial corrections for the saved snapshot.
    type: list
    elements: dict
    required: true
    suboptions:
      batch:
        description: Name of the affected batch in the source snapshot.
        type: str
        required: true
      management_ip:
        description: Management IP of the mapped device whose replacement serial is corrected.
        type: str
        required: true
      expected_saved_serial:
        description: Original replacement serial recorded in the source snapshot.
        type: str
        required: true
  controller:
    description: Catalyst Center controller identifier used to validate the snapshot.
    type: str
    required: true
  swim_enabled:
    description: Whether the role enables SWIM image preparation for the batch plans.
    type: bool
    required: true
"""

EXAMPLES = r"""
- name: Prepare the recovery snapshot inside the role while holding the source lock
  cisco.catalystcenter.switch_refresh_sda_fabric_edge_same_ip_repair:
    source: "{{ edge_same_ip_source_root }}"
    destination: "{{ switch_refresh_sda_fabric_edge_same_ip_recovery_snapshot_dir }}"
    batches: "{{ switch_refresh_sda_fabric_edge_same_ip_batches }}"
    plans: "{{ edge_same_ip_plans }}"
    corrections: "{{ switch_refresh_sda_fabric_edge_same_ip_serial_corrections }}"
    controller: "{{ edge_same_ip_controller }}"
    swim_enabled: "{{ switch_refresh_sda_fabric_edge_same_ip_swim_enabled }}"
  no_log: true
"""

RETURN = r"""
snapshot_dir:
  description: Absolute path to the validated recovery snapshot directory.
  type: str
  returned: success
targets:
  description: Map from affected batch names to management IPs with corrected replacement serials.
  type: dict
  returned: success
repair_error:
  description: Explanation when the action cannot prepare or validate the recovery snapshot.
  type: str
  returned: failure
"""
