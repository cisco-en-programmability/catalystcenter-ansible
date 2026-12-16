# Copyright (c) 2024 Cisco and/or its affiliates.

# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at

# http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

# Make coding more python3-ish

from __future__ import absolute_import, division, print_function

__metaclass__ = type

from unittest.mock import ANY, Mock, patch

from catalystcentersdk.exceptions import ApiError, catalystcentersdkException
from requests import Response
from requests.exceptions import ReadTimeout

from ansible_collections.cisco.catalystcenter.plugins.module_utils import catalystcenter
from ansible_collections.cisco.catalystcenter.plugins.modules import (
    user_role_workflow_manager,
)
from .catalystcenter_module import TestCatalystModule, set_module_args, loadPlaybookData

INVALID_MISSING_CONFIG_MSG = (
    "'Configuration parameters such as 'username', 'email', or 'role_name' are missing from the playbook' or "
    "'The 'user_details' key is invalid for role creation, update, or deletion' or "
    "'The 'role_details' key is invalid for user creation, update, or deletion'"
)


class TestCatalystCenterUserRoleWorkflowManager(TestCatalystModule):

    module = user_role_workflow_manager

    test_data = loadPlaybookData("user_role_workflow_manager")

    playbook_config_user = test_data.get("playbook_config_user")
    playbook_config_delete_existing_user = test_data.get(
        "playbook_config_delete_existing_user"
    )
    playbook_config_invalid_param_mandatory_field_not_present = test_data.get(
        "playbook_config_invalid_param_mandatory_field_not_present"
    )
    playbook_config_invalid_param_username_email_not_present = test_data.get(
        "playbook_config_invalid_param_username_email_not_present"
    )
    playbook_config_invalid_param_username_not_correct_formate = test_data.get(
        "playbook_config_invalid_param_username_not_correct_formate"
    )
    playbook_config_invalid_param_user_rolelist_not_type_list = test_data.get(
        "playbook_config_invalid_param_user_rolelist_not_type_list"
    )
    playbook_config_invalid_param_firstname_not_correct_formate = test_data.get(
        "playbook_config_invalid_param_firstname_not_correct_formate"
    )
    playbook_config_invalid_param_lastname_not_correct_formate = test_data.get(
        "playbook_config_invalid_param_lastname_not_correct_formate"
    )
    playbook_config_invalid_param_email_not_correct_formate = test_data.get(
        "playbook_config_invalid_param_email_not_correct_formate"
    )
    playbook_config_invalid_param_password_not_correct_formate = test_data.get(
        "playbook_config_invalid_param_password_not_correct_formate"
    )
    playbook_config_user_invalid_param_rolelist_not_found = test_data.get(
        "playbook_config_user_invalid_param_rolelist_not_found"
    )
    playbook_config_role = test_data.get("playbook_config_role")
    playbook_config_1_role = test_data.get("playbook_config_1_role")
    playbook_config_invalid_param_rolename_not_present = test_data.get(
        "playbook_config_invalid_param_rolename_not_present"
    )
    playbook_config_invalid_param_role_not_type_list = test_data.get(
        "playbook_config_invalid_param_role_not_type_list"
    )
    playbook_config_invalid_param_with_all_permision_deny = test_data.get(
        "playbook_config_invalid_param_with_all_permision_deny"
    )
    playbook_config_invalid_param_rolename_not_correct_formate = test_data.get(
        "playbook_config_invalid_param_rolename_not_correct_formate"
    )
    playbook_config_invalid_param_type_list_missing = test_data.get(
        "playbook_config_invalid_param_type_list_missing"
    )
    playbook_config_invalid_param_role_invalid_permission = test_data.get(
        "playbook_config_invalid_param_role_invalid_permission"
    )
    playbook_config_for_creating_default_role = test_data.get(
        "playbook_config_for_creating_default_role"
    )
    playbook_config_invalid_invalid_param_state = test_data.get(
        "playbook_config_invalid_invalid_param_state"
    )
    playbook_new_version_user_create = test_data.get("playbook_new_version_user_create")
    playbook_create_access_group = test_data.get("playbook_create_access_group")
    playbook_already_exists = test_data.get("playbook_already_exists")
    playbook_update_access_group = test_data.get("playbook_update_access_group")
    negative_scenario_nonexisting_site = test_data.get(
        "negative_scenario_nonexisting_site"
    )
    negative_scenario_nonexisting_role = test_data.get(
        "negative_scenario_nonexisting_role"
    )
    playbook_delete_access_group = test_data.get("playbook_delete_access_group")
    playbook_delete_nonexisting_access_group = test_data.get(
        "playbook_delete_nonexisting_access_group"
    )
    playbook_invalid_name_access_group = test_data.get(
        "playbook_invalid_name_access_group"
    )
    playbook_missing_role_access_group = test_data.get(
        "playbook_missing_role_access_group"
    )

    def setUp(self):
        super(TestCatalystCenterUserRoleWorkflowManager, self).setUp()

        self.mock_catalystcenter_init = patch(
            "ansible_collections.cisco.catalystcenter.plugins.module_utils.catalystcenter.CatalystCenterSDK.__init__"
        )
        self.run_catalystcenter_init = self.mock_catalystcenter_init.start()
        self.run_catalystcenter_init.side_effect = [None]
        self.mock_catalystcenter_exec = patch(
            "ansible_collections.cisco.catalystcenter.plugins.module_utils.catalystcenter.CatalystCenterSDK._exec"
        )
        self.run_catalystcenter_exec = self.mock_catalystcenter_exec.start()

    def tearDown(self):
        super(TestCatalystCenterUserRoleWorkflowManager, self).tearDown()
        self.mock_catalystcenter_exec.stop()
        self.mock_catalystcenter_init.stop()

    def load_fixtures(self, response=None, device=""):
        """
        Load fixtures for user.
        """
        if "create_user" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("create_get_user_response"),
                self.test_data.get("create_user_get_role_response"),
                self.test_data.get("create_user_response"),
            ]
        elif "user_update_needed" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("update_needed_get_user_response"),
                self.test_data.get("update_user_needed_get_role_response"),
                self.test_data.get("update_needed_user_response"),
            ]
        elif "user_update_not_needed" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("update_not_needed_get_user_response"),
                self.test_data.get("update_user_not_needed_get_role_response"),
                self.test_data.get("update_not_needed_user_response"),
            ]
        elif "delete_existing_user" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("delete_existing_get_user_response"),
                self.test_data.get("delete_existing_user_get_role_response"),
                self.test_data.get("delete_existing_user_response"),
            ]
        elif "delete_non_existing_user" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("delete_non_existing_get_user_response"),
                self.test_data.get("delete_non_existing_user_get_role_response"),
                self.test_data.get("delete_non_existing_user_response"),
            ]
        elif "user_invalid_mandatory_field_not_present_param" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get(
                    "invalid_param_mandatory_field_not_present_get_user_response"
                ),
                self.test_data.get(
                    "invalid_param_mandatory_field_not_present_get_role_response"
                ),
                Exception(),
                self.test_data.get(
                    "user_invalid_mandatory_field_not_present_param_responce"
                ),
            ]
        elif "user_invalid_username_email_not_present_param" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get(
                    "user_invalid_username_email_not_present_param_responce"
                )
            ]
        elif "user_invalid_param_not_correct_formate" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get(
                    "invalid_param_not_correct_formate_get_user_response"
                ),
                self.test_data.get(
                    "invalid_param_not_correct_formate_get_role_response"
                ),
                self.test_data.get("user_invalid_param_not_correct_formate_responce"),
            ]
        elif "user_invalid_param_not_type_list" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("user_invalid_param_not_type_list_response")
            ]
        elif "user_invalid_param_rolelist_not_found" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get(
                    "invalid_param_rolelist_not_found_get_user_response"
                ),
                self.test_data.get(
                    "invalid_param_rolelist_not_found_get_role_response"
                ),
                self.test_data.get("user_invalid_param_rolelist_not_found_responce"),
            ]
        elif "user_invalid_param_update_rolelist_not_found" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get(
                    "invalid_param_update_rolelist_not_found_get_user_response"
                ),
                self.test_data.get(
                    "invalid_param_rolelist_not_found_get_role_response"
                ),
                self.test_data.get(
                    "user_invalid_param_update_rolelist_not_found_responce"
                ),
            ]
        elif "create_role" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("create_get_role_response"),
                self.test_data.get("create_role_response"),
            ]
        elif "create_1_role" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("create_1_get_role_response"),
                self.test_data.get("create_1_role_response"),
            ]
        elif "role_update_needed" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("update_needed_get_role_response"),
                self.test_data.get("update_needed_role_response"),
            ]
        elif "role_update_not_needed" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("update_not_needed_get_role_response"),
                self.test_data.get("update_not_needed_role_response"),
            ]
        elif "delete_existing_role" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("delete_existing_get_role_response"),
                self.test_data.get("delete_existing_role_response"),
            ]
        elif "delete_non_existing_role" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("delete_non_existing_get_role_response"),
                self.test_data.get("delete_non_existing_role_response"),
            ]
        elif "role_invalid_param_rolename_not_present" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("role_invalid_rolename_not_present_param_response")
            ]
        elif "role_invalid_param_not_type_list" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("role_invalid_param_not_type_list_response")
            ]
        elif "role_param_with_all_permision_deny" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get(
                    "role_param_with_all_permision_deny_get_role_responce"
                ),
                Exception(),
                self.test_data.get("role_param_with_all_permision_deny_responce"),
            ]
        elif "role_invalid_param_rolename_not_correct_formate" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get(
                    "invalid_param_rolename_not_correct_formate_get_role_responce"
                ),
                self.test_data.get(
                    "role_invalid_param_rolename_not_correct_formate_responce"
                ),
            ]
        elif "invalid_param_type_list_missing" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("invalid_param_type_list_missing_response")
            ]
        elif "invalid_param_role_invalid_permission" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get(
                    "invalid_param_invalid_permission_role_get_response"
                ),
                self.test_data.get("invalid_param_role_invalid_permission_response"),
            ]
        elif "invalid_param_role_update_invalid_permission" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get(
                    "invalid_param_invalid_permission_update_role_get_response"
                ),
                self.test_data.get(
                    "invalid_param_role_update_invalid_permission_response"
                ),
            ]
        elif "create_default_role" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("create_default_get_role_response"),
                self.test_data.get("create_default_role_response"),
            ]
        elif "invalid_param_state" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("invalid_param_state_responce"),
            ]

        elif "playbook_new_version_user_create" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("get_users_api"),
                self.test_data.get("get_roles_api"),
                self.test_data.get("create_user"),
                self.test_data.get("get_users_api1"),
                self.test_data.get("get_roles_api2"),
            ]

        elif "playbook_create_access_group" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("get_access_groups"),
                self.test_data.get("get_sites"),
                self.test_data.get("get_roles"),
                self.test_data.get("add_access_group"),
                self.test_data.get("get_access_groups1"),
            ]

        elif "playbook_already_exists" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("get_access_groups2"),
                self.test_data.get("get_sites1"),
                self.test_data.get("get_roles1"),
                self.test_data.get("get_access_groups2"),
            ]

        elif "playbook_update_access_group" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("get_access_groups4"),
                self.test_data.get("get_sites2"),
                self.test_data.get("get_roles2"),
                self.test_data.get("update_access_group"),
                self.test_data.get("get_access_groups5"),
            ]

        elif "negative_scenario_nonexisting_site" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("get_access_groups6"),
                self.test_data.get("get_sites3"),
                self.test_data.get("get_access_groups7"),
            ]

        elif "negative_scenario_nonexisting_role" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("get_access_groups8"),
                self.test_data.get("get_sites4"),
                self.test_data.get("get_roles4"),
                self.test_data.get("get_access_groups9"),
            ]

        elif "version_check" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = []

        elif "playbook_delete_access_group" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("get_access_groups10"),
                self.test_data.get("delete_access_group"),
                self.test_data.get("get_access_groups11"),
            ]

        elif "playbook_delete_nonexisting_access_group" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("get_access_groups12"),
                self.test_data.get("get_access_groups13"),
            ]

        elif "playbook_invalid_name_access_group" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("get_access_groups14"),
            ]

        elif "playbook_missing_role_access_group" in self._testMethodName:
            self.run_catalystcenter_exec.side_effect = [
                self.test_data.get("get_access_groups15"),
            ]

    def test_user_role_workflow_manager_create_user(self):
        """
        Test case for user role workflow manager when creating a user.

        This test case checks the behavior of the user workflow when creating a new user in the specified Cisco Catalyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.9",
                catalystcenter_log=True,
                state="merged",
                config=self.playbook_config_user,
            )
        )
        result = self.execute_module(changed=True, failed=False)
        print(result)
        self.assertEqual(
            result.get("response"),
            "User(s) 'ajithandrewj' created successfully in Cisco Catalyst Center.",
        )

    def test_user_role_workflow_manager_user_update_needed(self):
        """
        Test case for user role workflow manager when updating a user.

        This test case checks the behavior of the user workflow when updating a user in the specified Cisco Catalyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.9",
                catalystcenter_log=True,
                state="merged",
                config=self.playbook_config_user,
            )
        )
        result = self.execute_module(changed=True, failed=False)
        print(result)
        self.assertEqual(
            result.get("response"),
            "User(s) 'ajithandrewj' updated successfully in Cisco Catalyst Center.",
        )

    def test_user_role_workflow_manager_user_update_not_needed(self):
        """
        Test case for user role workflow manager when user update not needed.

        This test case checks the behavior of the user workflow when user update not needed in the specified Cisco Catalyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.9",
                catalystcenter_log=True,
                state="merged",
                config=self.playbook_config_user,
            )
        )
        result = self.execute_module(changed=False, failed=False)
        print(result)
        self.assertEqual(
            result.get("response"),
            "User(s) 'ajithandrewj' need no update in Cisco Catalyst Center.",
        )

    def test_user_role_workflow_manager_delete_existing_user(self):
        """
        Test case for user role workflow manager when deleting a user.

        This test case checks the behavior of the user workflow when deleting a user in the specified Cisco Catalyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.9",
                catalystcenter_log=True,
                state="deleted",
                config=self.playbook_config_delete_existing_user,
            )
        )
        result = self.execute_module(changed=True, failed=False)
        print(result)
        self.assertEqual(
            result.get("response"),
            "User(s) 'ajithandrewj' deleted successfully from the Cisco Catalyst Center.",
        )

    def test_user_role_workflow_manager_delete_non_existing_user(self):
        """
        Test case for user role workflow manager when deleting a non existing user.

        This test case checks the behavior of the user workflow when deleting a non existing user in the specified Cisco Catalyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.9",
                catalystcenter_log=True,
                state="deleted",
                config=self.playbook_config_user,
            )
        )
        result = self.execute_module(changed=False, failed=False)
        print(result)
        self.assertEqual(
            result.get("response"),
            "The specified user 'ajithandrewj' does not exist in Cisco Catalyst Center. Please provide a valid 'username' or 'email' for user deletion.",
        )

    def test_user_role_workflow_manager_user_invalid_mandatory_field_not_present_param(
        self,
    ):
        """
        Test case for user workflow manager when invalid user param given.

        This test case checks the behavior of the user workflow when invalid user param given in the specified Cisco Catalyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.9",
                catalystcenter_log=True,
                state="merged",
                config=self.playbook_config_invalid_param_mandatory_field_not_present,
            )
        )
        result = self.execute_module(changed=False, failed=True)
        print(result)
        expected_msg = (
            "Invalid parameters in playbook config: "
            "password: A password is required when creating a new user "
            "account. Please provide a password that is at least 9 "
            "characters long and includes at least three of the following "
            "character types: lowercase letters, uppercase letters, digits, "
            "and special characters. Additionally, the password must not "
            "contain repetitive or sequential characters., "
            "username: The 'username' field is required for user "
            "create, update, and delete operations. Please provide "
            "a valid username in the playbook."
        )
        self.assertEqual(result.get("msg"), expected_msg)

    def test_user_role_workflow_manager_user_invalid_username_email_not_present_param(
        self,
    ):
        """
        Test case for user workflow manager when invalid user param given.

        This test case checks the behavior of the user workflow when invalid user param given in the specified Cisco Catalyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.9",
                catalystcenter_log=True,
                state="merged",
                config=self.playbook_config_invalid_param_username_email_not_present,
            )
        )
        result = self.execute_module(changed=False, failed=True)
        print(result)
        expected_msg = (
            "'Configuration parameters such as 'username', 'email', "
            "'role_name', or 'name' (for access groups) are missing "
            "from the playbook' or "
            "'The key used is invalid for the intended operation'"
        )
        self.assertEqual(result.get("msg"), expected_msg)

    def test_user_role_workflow_manager_user_invalid_param_not_correct_formate(self):
        """
        Test case for user workflow manager when invalid user param given.

        This test case checks the behavior of the user workflow when invalid user param given in the specified Cisco Catalyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.9",
                catalystcenter_log=True,
                state="merged",
                config=self.playbook_config_invalid_param_username_not_correct_formate,
            )
        )
        result = self.execute_module(changed=False, failed=True)
        print(result.get("msg"))
        self.assertEqual(
            result.get("msg"),
            "Invalid parameters in playbook config: first_name: First name 'ajith ' can have alphanumeric "
            "characters only and must be 2 to 50 characters long., "
            "last_name: Last name 'andrew ' can have alphanumeric characters only and must be 2 to 50 characters long., "
            "The password must be at least 9 characters long and include at least three of the following character types: "
            "lowercase letters, uppercase letters, digits, and special characters. "
            "Additionally, the password must not contain repetitive or sequential characters., "
            "username: 'ajithandrewj ' The username must not contain any special characters and must be 3 to 50 characters long.",
        )

    def test_user_role_workflow_manager_user_invalid_param_not_type_list(self):
        """
        Test case for user role workflow manager when invalid user param given.

        This test case checks the behavior of the role workflow when invalid user param given in the specified Cisco Calyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.9",
                catalystcenter_log=True,
                state="merged",
                config=self.playbook_config_invalid_param_user_rolelist_not_type_list,
            )
        )
        result = self.execute_module(changed=False, failed=True)
        print(result)
        self.assertEqual(
            result.get("msg"),
            "Invalid parameter(s) found in playbook: Super-Admin-Role : is not a valid list",
        )

    def test_user_role_workflow_manager_user_invalid_param_rolelist_not_found(self):
        """
        Test case for user role workflow manager when invalid user param given.

        This test case checks the behavior of the role workflow when invalid user param given in the specified Cisco Calyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.9",
                catalystcenter_log=True,
                state="merged",
                config=self.playbook_config_user_invalid_param_rolelist_not_found,
            )
        )
        result = self.execute_module(changed=False, failed=True)
        print(result)
        self.assertEqual(
            result.get("msg"),
            "The role name in the user details role_list is not present in the Cisco Catalyst Center, Please provide a valid role name",
        )

    def test_user_role_workflow_manager_user_invalid_param_update_rolelist_not_found(
        self,
    ):
        """
        Test case for user role workflow manager when invalid user param given.

        This test case checks the behavior of the role workflow when invalid user param given in the specified Cisco Calyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.9",
                catalystcenter_log=True,
                state="merged",
                config=self.playbook_config_user_invalid_param_rolelist_not_found,
            )
        )
        result = self.execute_module(changed=False, failed=True)
        print(result)
        self.assertEqual(
            result.get("msg"),
            "The role name in the user details 'role_list' is not present in the Cisco Catalyst Center. Please provide a valid role name.",
        )

    def test_user_role_workflow_manager_create_role(self):
        """
        Test case for user role workflow manager when creating a role.

        This test case checks the behavior of the role workflow when creating a new role in the specified Cisco Calyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.9",
                catalystcenter_log=True,
                state="merged",
                config=self.playbook_config_role,
            )
        )
        result = self.execute_module(changed=True, failed=False)
        print(result)
        self.assertEqual(
            result.get("response"),
            "Role(s) 'Test_Role_1' created successfully in Cisco Catalyst Center.",
        )

    def test_user_role_workflow_manager_create_1_role(self):
        """
        Test case for user role workflow manager when creating a role.

        This test case checks the behavior of the role workflow when creating a new role in the specified Cisco Calyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.9",
                catalystcenter_log=True,
                state="merged",
                config=self.playbook_config_1_role,
            )
        )
        result = self.execute_module(changed=True, failed=False)
        print(result)
        self.assertEqual(
            result.get("response"),
            "Role(s) 'Test_Role_1' created successfully in Cisco Catalyst Center.",
        )

    def test_user_role_workflow_manager_role_update_needed(self):
        """
        Test case for user role workflow manager when update for a role is needed.

        This test case checks the behavior of the role workflow when updating a existing role in the specified Cisco Calyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.9",
                catalystcenter_log=True,
                state="merged",
                config=self.playbook_config_role,
            )
        )
        result = self.execute_module(changed=True, failed=False)
        print(result)
        self.assertEqual(
            result.get("response"),
            "Role(s) 'Test_Role_1' updated successfully in Cisco Catalyst Center.",
        )

    def test_user_role_workflow_manager_role_update_not_needed(self):
        """
        Test case for user role workflow manager when update is not needed for a role .

        This test case checks the behavior of the role workflow when update is not needed for a role in the specified Cisco Calyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.9",
                catalystcenter_log=True,
                state="merged",
                config=self.playbook_config_role,
            )
        )
        result = self.execute_module(changed=False, failed=False)
        print(result)
        self.assertEqual(
            result.get("response"),
            "Role(s) 'Test_Role_1' need no update in Cisco Catalyst Center.",
        )

    def test_user_role_workflow_manager_delete_existing_role(self):
        """
        Test case for user role workflow manager when deleting a role.

        This test case checks the behavior of the role workflow when deleting a role in the specified Cisco Calyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.9",
                catalystcenter_log=True,
                state="deleted",
                config=self.playbook_config_role,
            )
        )
        result = self.execute_module(changed=True, failed=False)
        print(result)
        self.assertEqual(
            result.get("response"),
            "Role(s) 'Test_Role_1' deleted successfully from the Cisco Catalyst Center.",
        )

    def test_user_role_workflow_manager_delete_non_existing_role(self):
        """
        Test case for user role workflow manager when deleting a non existing role.

        This test case checks the behavior of the role workflow when deleting a non existing role in the specified Cisco Calyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.9",
                catalystcenter_log=True,
                state="deleted",
                config=self.playbook_config_role,
            )
        )
        result = self.execute_module(changed=False, failed=False)
        print(result)
        self.assertEqual(
            result.get("response"),
            "The specified role 'Test_Role_1' does not exist in Cisco Catalyst Center. Please provide a valid 'role_name' for user deletion.",
        )

    def test_user_role_workflow_manager_role_invalid_param_rolename_not_present(self):
        """
        Test case for user role workflow manager when invalid role param given.

        This test case checks the behavior of the role workflow when invalid role param given in the specified Cisco Calyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.9",
                catalystcenter_log=True,
                state="merged",
                config=self.playbook_config_invalid_param_rolename_not_present,
            )
        )
        result = self.execute_module(changed=False, failed=True)
        print(result)
        expected_msg = (
            "'Configuration parameters such as 'username', 'email', "
            "'role_name', or 'name' (for access groups) are missing "
            "from the playbook' or "
            "'The key used is invalid for the intended operation'"
        )
        self.assertEqual(result.get("msg"), expected_msg)

    def test_user_role_workflow_manager_role_invalid_param_not_type_list(self):
        """
        Test case for user role workflow manager when invalid role param given.

        This test case checks the behavior of the role workflow when invalid role param given in the specified Cisco Calyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.9",
                catalystcenter_log=True,
                state="merged",
                config=self.playbook_config_invalid_param_role_not_type_list,
            )
        )
        result = self.execute_module(changed=False, failed=True)
        print(result)
        self.assertEqual(
            result.get("msg"),
            "Invalid parameter(s) found in playbook: {'overall': 'read'} : is not a valid list",
        )

    def test_user_role_workflow_manager_role_param_with_all_permision_deny(self):
        """
        Test case for user role workflow manager when invalid role param given.

        This test case checks the behavior of the role workflow when invalid role param given in the specified Cisco Calyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.9",
                catalystcenter_log=True,
                state="merged",
                config=self.playbook_config_invalid_param_with_all_permision_deny,
            )
        )
        result = self.execute_module(changed=False, failed=True)
        print(result)
        self.assertEqual(
            result.get("msg"),
            "The Catalyst Center user 'dummy' does not have the necessary permissions to 'create a role' through the API.",
        )

    def test_user_role_workflow_manager_role_invalid_param_rolename_not_correct_formate(
        self,
    ):
        """
        Test case for user workflow manager when invalid role param given.

        This test case checks the behavior of the user workflow when invalid role param given in the specified Cisco Catalyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.9",
                catalystcenter_log=True,
                state="merged",
                config=self.playbook_config_invalid_param_rolename_not_correct_formate,
            )
        )
        result = self.execute_module(changed=False, failed=True)
        print(result)
        self.assertEqual(
            result.get("msg"),
            "Invalid parameters in playbook config: role_name: 'Test_Role_1 ' Role names must be 1 to 25 characters long and should contain only letters, \
numbers, periods, underscores, and hyphens.",
        )

    def test_user_role_workflow_manager_invalid_param_type_list_missing(self):
        """
        Test case for user workflow manager when invalid role param given.

        This test case checks the behavior of the user workflow when invalid role param given in the specified Cisco Catalyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.9",
                catalystcenter_log=True,
                state="merged",
                config=self.playbook_config_invalid_param_type_list_missing,
            )
        )
        result = self.execute_module(changed=False, failed=True)
        print(result)
        self.assertEqual(
            result.get("msg"),
            "Configuration is not available in the playbook for validation or user/role details are not type list",
        )

    def test_user_role_workflow_manager_invalid_param_role_invalid_permission(self):
        """
        Test case for user workflow manager when invalid role param given.

        This test case checks the behavior of the user workflow when invalid role param given in the specified Cisco Catalyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.9",
                catalystcenter_log=True,
                state="merged",
                config=self.playbook_config_invalid_param_role_invalid_permission,
            )
        )
        result = self.execute_module(changed=False, failed=True)
        print(result)
        self.assertEqual(
            result.get("msg"),
            "Invalid permission 'aaa' for assurance resource 'overall' under the role 'None'",
        )

    def test_user_role_workflow_manager_invalid_param_role_update_invalid_permission(
        self,
    ):
        """
        Test case for user workflow manager when invalid role param given.

        This test case checks the behavior of the user workflow when invalid role param given in the specified Cisco Catalyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.9",
                catalystcenter_log=True,
                state="merged",
                config=self.playbook_config_invalid_param_role_invalid_permission,
            )
        )
        result = self.execute_module(changed=False, failed=True)
        print(result)
        self.assertEqual(
            result.get("msg"),
            "Invalid permission 'aaa' for assurance resource 'overall' under the role 'Test_Role_1'",
        )

    def test_user_role_workflow_manager_create_default_role(self):
        """
        Test case for user role workflow manager when update is not needed for a role .

        This test case checks the behavior of the role workflow when update is not needed for a role in the specified Cisco Calyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.9",
                catalystcenter_log=True,
                state="merged",
                config=self.playbook_config_for_creating_default_role,
            )
        )
        result = self.execute_module(changed=True, failed=False)
        print(f"result --> {result}")
        self.assertEqual(
            result.get("response"),
            "Role(s) 'default_role' created successfully in Cisco Catalyst Center.",
        )

    def test_user_role_workflow_manager_invalid_param_state(self):
        """
        Test case for user role workflow manager when update is not needed for a role .

        This test case checks the behavior of the role workflow when update is not needed for a role in the specified Cisco Calyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.9",
                catalystcenter_log=True,
                state="mergeddd",
                config=self.playbook_config_invalid_invalid_param_state,
            )
        )
        result = self.execute_module(changed=False, failed=True)
        print(f"result --> {result}")
        self.assertEqual(
            result.get("msg"),
            "value of state must be one of: merged, deleted, got: mergeddd",
        )

    def test_user_role_workflow_manager_playbook_new_version_user_create(self):
        """
        Test case for user role workflow manager when update is not needed for a role .

        This test case checks the behavior of the role workflow when update is not needed for a role in the specified Cisco Calyst Center.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_version="3.1.3.0",
                catalystcenter_log=True,
                state="merged",
                config=self.playbook_new_version_user_create,
            )
        )
        result = self.execute_module(changed=True, failed=False)
        print(f"result --> {result}")
        self.assertEqual(
            result.get("response"),
            "User(s) 'Priyadharshini' created successfully in Cisco Catalyst Center.",
        )

    def test_user_role_workflow_manager_password_update_string_type_rejected(self):
        """
        Test that password_update provided as a string (not bool) is
        rejected with a clear error message at the module level.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="admin",
                catalystcenter_password="dummy",
                catalystcenter_version="2.3.7.6",
                catalystcenter_log=True,
                state="merged",
                config=dict(
                    user_details=[
                        dict(
                            username="testuser",
                            first_name="Test",
                            last_name="User",
                            email="test@example.com",
                            password="<User_Password_1>",
                            password_update="true",  # string, not bool
                            role_list=["OBSERVER-ROLE"],
                        )
                    ]
                ),
            )
        )
        result = self.execute_module(changed=False, failed=True)
        self.assertIn("password_update", result.get("msg", ""))
        self.assertIn("expected bool", result.get("msg", ""))

    def test_user_role_workflow_manager_playbook_create_access_group(self):
        """
        Test case for successful access group creation operation in Cisco Catalyst Center.
        Verifies that the workflow manager correctly creates access group 'Test_access_group_new' with proper configuration.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_log=True,
                state="merged",
                config_verify=True,
                catalystcenter_version="3.1.6.0",
                config=self.playbook_create_access_group,
            )
        )
        result = self.execute_module(changed=True, failed=False)
        print(result)
        self.assertEqual(
            result.get("response"),
            "Access group(s) 'Test_access_group_new' created successfully in Cisco Catalyst Center.",
        )

    def test_user_role_workflow_manager_playbook_already_exists(self):
        """
        Test case for successful no update operation in Cisco Catalyst Center.
        Verifies that the workflow manager correctly identifies that access group 'Test_access_group_new' needs no update.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_log=True,
                state="merged",
                config_verify=True,
                catalystcenter_version="3.1.6.0",
                config=self.playbook_already_exists,
            )
        )
        result = self.execute_module(changed=False, failed=False)
        print(result)
        self.assertEqual(
            result.get("response"),
            "Access group(s) 'Test_access_group_new' need no update in Cisco Catalyst Center.",
        )

    def test_user_role_workflow_manager_playbook_update_access_group(self):
        """
        Test case for successful access group update operation in Cisco Catalyst Center.
        Verifies that the workflow manager correctly updates access group 'Test_access_group_new' with proper configuration.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_log=True,
                state="merged",
                config_verify=True,
                catalystcenter_version="3.1.6.0",
                config=self.playbook_update_access_group,
            )
        )
        result = self.execute_module(changed=True, failed=False)
        print(result)
        self.assertEqual(
            result.get("response"),
            "Access group(s) 'Test_access_group_new' updated successfully in Cisco Catalyst Center.",
        )

    def test_user_role_workflow_manager_negative_scenario_nonexisting_site(self):
        """
        Test case for negative scenario in access group update operation in Cisco Catalyst Center.
        Verifies that the workflow manager handles non-existing site correctly.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_log=True,
                state="merged",
                config_verify=True,
                catalystcenter_version="3.1.6.0",
                config=self.negative_scenario_nonexisting_site,
            )
        )
        result = self.execute_module(changed=False, failed=True)
        print(result)
        self.assertEqual(
            result.get("response"),
            "Site 'Global/Austalia' not found in Cisco Catalyst Center. Please provide a valid site_hierarchy.",
        )

    def test_user_role_workflow_manager_negative_scenario_nonexisting_role(self):
        """
        Test case for negative scenario in access group update operation in Cisco Catalyst Center.
        Verifies that the workflow manager handles non-existing role correctly.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_log=True,
                state="merged",
                config_verify=True,
                catalystcenter_version="3.1.6.0",
                config=self.negative_scenario_nonexisting_role,
            )
        )
        result = self.execute_module(changed=False, failed=True)
        print(result)
        self.assertEqual(
            result.get("response"),
            "No role exists with the name 'role_3' in Cisco Catalyst Center. Please create the role first and then assign it to the access group.",
        )

    def test_user_role_workflow_manager_version_check(self):
        """
        Test case for version check in access group operation in Cisco Catalyst Center.
        Verifies that the workflow manager handles version check correctly.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_log=True,
                state="merged",
                config_verify=True,
                catalystcenter_version="3.1.3.0",
                config=self.playbook_create_access_group,
            )
        )
        result = self.execute_module(changed=False, failed=True)
        print(result)
        self.assertEqual(
            result.get("response"),
            "Access group operations are not supported on Cisco Catalyst Center version '3.1.3.0'. Minimum supported version is '3.1.6.0'.",
        )

    def test_user_role_workflow_manager_playbook_delete_access_group(self):
        """
        Test case for delete access group operation in Cisco Catalyst Center.
        Verifies that the workflow manager handles delete access group correctly.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_log=True,
                state="deleted",
                config_verify=True,
                catalystcenter_version="3.1.6.0",
                config=self.playbook_delete_access_group,
            )
        )
        result = self.execute_module(changed=True, failed=False)
        print(result)
        self.assertEqual(
            result.get("response"),
            "Access group(s) 'Test_access_group_new' deleted successfully from the Cisco Catalyst Center.",
        )

    def test_user_role_workflow_manager_playbook_delete_nonexisting_access_group(self):
        """
        Test case for delete non-existing access group operation in Cisco Catalyst Center.
        Verifies that the workflow manager handles delete non-existing access group correctly.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_log=True,
                state="deleted",
                config_verify=True,
                catalystcenter_version="3.1.6.0",
                config=self.playbook_delete_nonexisting_access_group,
            )
        )
        result = self.execute_module(changed=False, failed=False)
        print(result)
        expected_response = "Access group(s) 'Test_access_group_new' is already absent in Cisco Catalyst Center. Nothing to delete."
        self.assertEqual(result.get("response"), expected_response)

    def test_user_role_workflow_manager_playbook_invalid_name_access_group(self):
        """
        Test case for invalid name in access group operation in Cisco Catalyst Center.
        Verifies that the workflow manager handles invalid name in access group correctly.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_log=True,
                state="merged",
                config_verify=True,
                catalystcenter_version="3.1.6.0",
                config=self.playbook_invalid_name_access_group,
            )
        )
        result = self.execute_module(changed=False, failed=True)
        print(result)
        expected_response = (
            "Invalid parameters in playbook config: name: Access group name 'Te' must be 3 to 25 "
            "characters long and contain only letters, numbers, periods, underscores, hyphens, or spaces."
        )
        self.assertEqual(result.get("response"), expected_response)

    def test_user_role_workflow_manager_playbook_missing_role_access_group(self):
        """
        Test case for missing role in access group operation in Cisco Catalyst Center.
        Verifies that the workflow manager handles missing role in access group correctly.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_log=True,
                state="merged",
                config_verify=True,
                catalystcenter_version="3.1.6.0",
                config=self.playbook_missing_role_access_group,
            )
        )
        result = self.execute_module(changed=False, failed=True)
        print(result)
        self.assertEqual(
            result.get("response"),
            "Invalid parameters in playbook config: role_name: Required when creating a new access group.",
        )

    def test_user_role_workflow_manager_resolve_role_api_failure(self):
        """
        Verify that when get_roles raises an exception during
        access group creation, the module fails gracefully with
        a clear error instead of passing 'self' as a role ID.
        """
        set_module_args(
            dict(
                catalystcenter_host="1.1.1.1",
                catalystcenter_username="dummy",
                catalystcenter_password="dummy",
                catalystcenter_log=True,
                state="merged",
                config_verify=False,
                catalystcenter_version="3.1.6.0",
                config=self.playbook_create_access_group,
            )
        )
        # Mock get_access_groups to return no match,
        # get_sites to succeed, get_roles to raise
        self.run_catalystcenter_exec.side_effect = [
            self.test_data.get("get_access_groups"),
            self.test_data.get("get_sites"),
            Exception("Connection timeout"),
        ]
        result = self.execute_module(changed=False, failed=True)
        self.assertIn("role", result.get("msg", "").lower())


class TestUserUpdateFailures(TestCatalystModule):
    module = user_role_workflow_manager

    def assert_update_failure(self, update_side_effect, expected_detail):
        api = Mock()
        user_and_roles = api.user_and_roles
        user_and_roles.get_users_api.return_value = {
            "response": {
                "users": [
                    {
                        "userId": "user-id",
                        "username": "testuser",
                        "firstName": "Oldname",
                        "lastName": "Smith",
                        "email": "testuser@example.com",
                        "roleList": ["role-id"],
                    }
                ]
            }
        }
        user_and_roles.get_roles_api.return_value = {
            "response": {"roles": [{"name": "observer-role", "roleId": "role-id"}]}
        }
        user_and_roles.update_user_api.side_effect = update_side_effect
        set_module_args(
            dict(
                catalystcenter_host="192.0.2.10",
                catalystcenter_username="automation",
                catalystcenter_password="<password>",
                catalystcenter_version="2.3.7.9",
                config={"user_details": [{"username": "testuser", "first_name": "Newname"}]},
            )
        )

        with patch.object(catalystcenter.api, "CatalystCenterAPI", return_value=api), patch.object(
            self.module.UserandRole, "log", autospec=True
        ) as log:
            result = self.failed()

        user_and_roles.update_user_api.assert_called_once()
        update_params = user_and_roles.update_user_api.call_args.kwargs
        self.assertEqual(update_params["firstName"], "Newname")
        self.assertEqual(update_params["email"], "testuser@example.com")
        self.assertFalse(result.get("changed", False))
        expected_msg = "Failed to update user 'testuser' in Catalyst Center. " + expected_detail
        self.assertEqual(result["msg"], expected_msg)
        self.assertNotIn("<token>", str(result))
        log.assert_any_call(ANY, expected_msg, "ERROR")
        self.assertNotIn("<token>", str(log.call_args_list))

    def test_update_user_http_403(self):
        response = Response()
        response.status_code = 403
        response.headers["Content-Type"] = "application/json"
        response._content = b'{"message": "Permission denied for Bearer <token>"}'
        self.assert_update_failure(ApiError(response), "The API returned HTTP 403.")

    def test_update_user_timeout(self):
        self.assert_update_failure(
            ReadTimeout("Read timed out with Authorization: Bearer <token>"),
            "The request timed out.",
        )

    def test_update_user_sdk_wrapped_timeout(self):
        def raise_sdk_timeout(**kwargs):
            try:
                raise ReadTimeout("Read timed out with Authorization: Bearer <token>")
            except ReadTimeout as error:
                raise catalystcentersdkException("Socket error {0}".format(error))

        self.assert_update_failure(raise_sdk_timeout, "The request timed out.")
