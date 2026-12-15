# Copyright (c) 2026 Cisco Systems
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Offline planning and recovery checks for same-IP SDA edge refreshes.

These filters never contact Catalyst Center or modify their input. Workflow
payloads and saved device identities are checked before the role uses them.
"""

from copy import deepcopy
import hashlib
import ipaddress
import json
import re

from ansible.errors import AnsibleFilterError


STAGES = (
    "captured", "ports_removed", "fabric_removed", "old_inventory_absent",
    "awaiting_ip_release", "restore_started", "lan_automated", "inventory_ready",
    "provisioned", "fabric_added", "ports_restored", "complete",
)
PAYLOAD_NAMES = ("inventory", "provision", "fabric", "cleanup", "restore")
CAPTURE_FIELDS = (
    "schema_version", "controller", "fingerprint", "name", "site", "ips",
    "serial_by_ip", "old_devices", "payloads", "hashes",
)


def _fail(message):
    raise AnsibleFilterError("Same-IP edge refresh: " + message)


def _mapping(value, label, allowed=None):
    if not isinstance(value, dict):
        _fail(label + " must be a dictionary")
    if allowed is not None and set(value) - set(allowed):
        _fail(label + " contains unsupported keys: " + ", ".join(sorted(set(value) - set(allowed))))
    return value


def _list(value, label, nonempty=True):
    if not isinstance(value, list) or (nonempty and not value):
        _fail(label + " must be " + ("a non-empty list" if nonempty else "a list"))
    return value


def _string(value, label):
    if not isinstance(value, str) or not value or value != value.strip():
        _fail(label + " must be a non-empty, trimmed string")
    return value


def _ip(value, label="management IP"):
    _string(value, label)
    try:
        address = ipaddress.IPv4Address(value)
    except ipaddress.AddressValueError:
        _fail(label + " must be an IPv4 address")
    if address.is_unspecified or address.is_multicast or address.is_loopback:
        _fail(label + " must be a usable unicast management address")
    return value


def _serial(value):
    _string(value, "serial number")
    members = [member.strip() for member in value.split(",")]
    if any(not re.fullmatch(r"[A-Za-z0-9_-]+", member) for member in members):
        _fail("serial number must contain valid comma-separated member serials")
    members = [member.upper() for member in members]
    if len(members) != len(set(members)):
        _fail("a serial number cannot contain duplicate stack members")
    return ",".join(sorted(members))


def _hierarchy(value, label="fabric site hierarchy"):
    _string(value, label)
    if value.split("/")[0] != "Global" or any(not part or part != part.strip() for part in value.split("/")):
        _fail(label + " must be a complete Global/... hierarchy")
    return value


def _hash(value):
    try:
        content = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    except (TypeError, ValueError):
        _fail("input must contain JSON-compatible data")
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _unique(values, label):
    if len(values) != len(set(values)):
        _fail(label + " must be unique")


def _interface_pairs(value, label):
    pairs = []
    for item in _list(value, label, nonempty=False):
        _mapping(item, label + " entry", {"source", "destination"})
        pairs.append({"source": _string(item.get("source"), label + " source"),
                      "destination": _string(item.get("destination"), label + " destination")})
    _unique([item["source"].casefold() for item in pairs], label + " source interfaces")
    _unique([item["destination"].casefold() for item in pairs], label + " destination interfaces")
    return pairs


def _golden_image_plan(plan, new, swim_enabled):
    """Keep stable golden-image intent separate from runtime import secrets."""
    golden = new.get("golden_image")
    if "golden_image" not in new:
        if swim_enabled and plan["onboarding_method"] == "lan_automation":
            _fail("new_devices.golden_image is required when SWIM is enabled for LAN automation")
        return plan
    if plan["onboarding_method"] != "lan_automation":
        _fail("new_devices.golden_image is supported only for LAN automation")
    _mapping(golden, "golden_image", {"image_name", "device_image_family_name", "import_image_details"})
    tagging = {
        "image_name": _string(golden.get("image_name"), "golden image name"),
        "device_image_family_name": _string(golden.get("device_image_family_name"), "device image family name"),
        "site_name": plan["site"], "device_role": "ALL", "tagging": True,
    }
    config = {"tagging_details": deepcopy(tagging)}
    if "import_image_details" in golden:
        source = _mapping(golden["import_image_details"], "golden image import",
                          {"type", "url_details", "cco_image_details"})
        kind = source.get("type")
        if kind not in ("remote", "CCO"):
            _fail("golden image import type must be remote or CCO")
        detail_key = "url_details" if kind == "remote" else "cco_image_details"
        if set(source) != {"type", detail_key}:
            _fail("golden image import must select exactly one source")
        if kind == "remote":
            details = _mapping(source[detail_key], "remote image import", {"payload"})
            entries = _list(details.get("payload"), "remote image payload")
            if len(entries) != 1:
                _fail("remote image import requires exactly one payload entry")
            entry = _mapping(entries[0], "remote image payload entry", {"source_url", "is_third_party"})
            if not isinstance(entry.get("is_third_party", False), bool) or entry.get("is_third_party", False):
                _fail("golden image import requires is_third_party=false")
            names = entry.get("source_url")
        else:
            details = _mapping(source[detail_key], "CCO image import", {"image_name"})
            names = details.get("image_name")
        names = names if isinstance(names, list) else [names]
        if len(names) != 1:
            _fail("golden image import requires exactly one image source")
        name = _string(names[0], "golden image source")
        if kind == "remote":
            if "?" in name or "#" in name or name.split("/")[-1] != tagging["image_name"]:
                _fail("remote source filename must match golden image name without a query or fragment")
            normalized = {"type": kind, "url_details": {"payload": [
                {"source_url": [name], "is_third_party": False}]}}
        else:
            if name != tagging["image_name"]:
                _fail("CCO source image name must match golden image name")
            normalized = {"type": kind, "cco_image_details": {"image_name": [name]}}
        config["import_image_details"] = normalized
    plan["golden_image"] = tagging
    plan["swim_config"] = [config]
    # Existing plans retain their exact fingerprint when no image is declared.
    # URLs and their credentials may rotate without changing the desired image.
    plan["fingerprint"] = _hash({"fingerprint": plan["fingerprint"], "golden_image": tagging})
    return plan


def _legacy_plan(batches):
    """Validate every batch before any capture or network mutation."""
    plans, names, addresses, serials, seed_ports = [], [], [], [], []
    batch_keys = {"name", "fabric_site_name_hierarchy", "onboarding_method", "new_devices",
                  "device_mapping", "allow_empty_host_port_config"}
    lan_keys = {"discovered_device_site_name_hierarchy", "primary_device_management_ip_address",
                "peer_device_management_ip_address", "primary_device_interface_names", "ip_pools",
                "multicast_enabled", "host_name_prefix", "redistribute_isis_to_bgp", "isis_domain_pwd",
                "discovery_level", "discovery_timeout", "discovery_devices", "launch_and_wait",
                "pnp_authorization", "device_serial_number_authorization"}
    for batch in _list(batches, "batches"):
        _mapping(batch, "batch", batch_keys)
        name = _string(batch.get("name"), "batch name")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name) or name in (".", ".."):
            _fail("batch name must be a safe filename containing letters, digits, dots, underscores or hyphens")
        names.append(name.casefold())
        site = _hierarchy(batch.get("fabric_site_name_hierarchy"))
        if batch.get("onboarding_method", "lan_automation") != "lan_automation":
            _fail("only lan_automation onboarding is supported")
        allow_empty = batch.get("allow_empty_host_port_config", False)
        if not isinstance(allow_empty, bool):
            _fail("allow_empty_host_port_config must be a boolean")
        new = _mapping(batch.get("new_devices"), "new_devices", {"device_ips", "lan_automation_config"})
        ips = [_ip(ip) for ip in _list(new.get("device_ips"), "new_devices.device_ips")]
        if len(ips) > 500:
            _fail("a batch supports at most 500 management IPs")
        _unique(ips, "batch management IPs")
        addresses.extend(ips)
        mappings = []
        for mapping in _list(batch.get("device_mapping"), "device_mapping"):
            _mapping(mapping, "device_mapping entry", {"management_ip", "interface_migration"})
            migration = _mapping(mapping.get("interface_migration", {}), "interface_migration",
                                 {"only_mapped", "port_assignments", "port_channels"})
            only_mapped = migration.get("only_mapped", False)
            if not isinstance(only_mapped, bool):
                _fail("interface_migration.only_mapped must be a boolean")
            assignments = _interface_pairs(migration.get("port_assignments", []), "port_assignments")
            channels = _interface_pairs(migration.get("port_channels", []), "port_channels")
            if only_mapped and not assignments and not channels:
                _fail("only_mapped requires at least one interface mapping")
            destinations = [item["destination"].casefold() for item in assignments + channels]
            _unique(destinations, "assignment/channel destination interfaces")
            mappings.append({"management_ip": _ip(mapping.get("management_ip")),
                             "interface_migration": {"only_mapped": only_mapped,
                                                     "port_assignments": assignments, "port_channels": channels}})
        if sorted(mapping["management_ip"] for mapping in mappings) != sorted(ips):
            _fail("device_mapping must cover exactly every device_ips address once")
        lan_config = deepcopy(_list(new.get("lan_automation_config"), "lan_automation_config"))
        serial_by_ip = {}
        for session in lan_config:
            _mapping(session, "LAN automation operation", {"lan_automation"})
            lan = _mapping(session.get("lan_automation"), "lan_automation", lan_keys)
            if lan.get("launch_and_wait") is not True:
                _fail("each LAN automation session requires launch_and_wait: true")
            discovered_site = _hierarchy(lan.get("discovered_device_site_name_hierarchy"), "discovery site hierarchy")
            if not (site == discovered_site or site.startswith(discovered_site + "/")):
                _fail("the discovery site must equal or be an ancestor of the fabric target")
            seed = _ip(lan.get("primary_device_management_ip_address"), "primary seed address")
            ports = [_string(port, "seed interface") for port in
                     _list(lan.get("primary_device_interface_names"), "primary_device_interface_names")]
            _unique([port.casefold() for port in ports], "seed interfaces")
            seed_ports.extend((seed, port.casefold()) for port in ports)
            if lan.get("peer_device_management_ip_address") is not None:
                peer = _ip(lan["peer_device_management_ip_address"], "peer seed address")
                if peer == seed:
                    _fail("primary and peer seed addresses must differ")
            pools = _list(lan.get("ip_pools"), "LAN IP pools")
            roles = []
            for pool in pools:
                _mapping(pool, "LAN IP pool", {"ip_pool_name", "ip_pool_role"})
                _string(pool.get("ip_pool_name"), "LAN IP pool name")
                role = pool.get("ip_pool_role")
                if role not in ("MAIN_POOL", "PHYSICAL_LINK_POOL"):
                    _fail("LAN pool role must be MAIN_POOL or PHYSICAL_LINK_POOL")
                roles.append(role)
            _unique(roles, "LAN IP pool roles")
            if "MAIN_POOL" not in roles:
                _fail("LAN automation requires a MAIN_POOL")
            for flag in ("multicast_enabled", "redistribute_isis_to_bgp", "pnp_authorization"):
                if flag in lan and not isinstance(lan[flag], bool):
                    _fail(flag + " must be a boolean")
            if "device_serial_number_authorization" in lan:
                for serial in _list(lan["device_serial_number_authorization"], "device_serial_number_authorization", nonempty=False):
                    _serial(serial)
            if "discovery_level" in lan and (not isinstance(lan["discovery_level"], int)
                                             or isinstance(lan["discovery_level"], bool)
                                             or not 1 <= lan["discovery_level"] <= 5):
                _fail("discovery_level must be an integer between 1 and 5")
            if "discovery_timeout" in lan and (not isinstance(lan["discovery_timeout"], int)
                                               or isinstance(lan["discovery_timeout"], bool)
                                               or not 20 <= lan["discovery_timeout"] <= 10080):
                _fail("discovery_timeout must be an integer between 20 and 10080 minutes")
            devices = _list(lan.get("discovery_devices"), "discovery_devices")
            if len(devices) > 50:
                _fail("a LAN automation session supports at most 50 discovery devices")
            for device in devices:
                _mapping(
                    device,
                    "discovery device",
                    {"device_serial_number", "device_host_name", "device_site_name_hierarchy",
                     "device_management_ip_address"},
                )
                ip = _ip(device.get("device_management_ip_address"))
                if ip not in ips or ip in serial_by_ip:
                    _fail("discovery devices must cover each batch management IP exactly once")
                serial = _serial(device.get("device_serial_number"))
                serial_by_ip[ip] = serial
                serials.extend(serial.split(","))
                if "device_site_name_hierarchy" in device:
                    device_site = _hierarchy(device["device_site_name_hierarchy"], "discovery device site")
                    if device_site != site and not device_site.startswith(site + "/"):
                        _fail("discovery device site must equal or descend from the fabric target")
                if "device_host_name" in device:
                    _string(device["device_host_name"], "discovery hostname")
        if set(serial_by_ip) != set(ips):
            _fail("LAN discovery devices must cover exactly the batch management IPs")
        cleanup = {"component_specific_filters": {"components_list": ["port_assignments", "port_channels"]}}
        for component in ("port_assignments", "port_channels"):
            cleanup["component_specific_filters"][component] = [{"fabric_site_name_hierarchy": site, "device_ips": ips}]
        restore = {"component_specific_filters": {}}
        for component in ("port_assignments", "port_channels"):
            restore["component_specific_filters"][component] = [
                {"fabric_site_name_hierarchy": site, "source_device_ip": item["management_ip"],
                 "destination_device_ip": item["management_ip"],
                 "only_mapped_interfaces": item["interface_migration"]["only_mapped"],
                 "interface_mappings": [
                     {"source_interface_name": pair["source"], "destination_interface_name": pair["destination"]}
                     for pair in item["interface_migration"][component]]}
                for item in mappings]
        plans.append({"name": name, "site": site, "ips": ips, "serial_by_ip": serial_by_ip,
                      "mappings": mappings, "lan_config": lan_config,
                      "allow_empty_host_port_config": allow_empty, "fingerprint": _hash(batch),
                      "generator_configs": {
                          "inventory": {"global_filters": {"devices": ips, "device_identifier": "ip_address"}},
                          "provision": {
                              "component_specific_filters": {
                                  "components_list": ["wired"],
                                  "wired": [{"management_ip_address": ips}],
                              }
                          },
                          "fabric": {
                              "component_specific_filters": {
                                  "components_list": ["fabric_devices"],
                                  "fabric_devices": [
                                      {"fabric_name": site, "device_ip": ip} for ip in ips
                                  ],
                              }
                          },
                          "cleanup": cleanup, "restore": restore}})
    _unique(names, "case-insensitive batch names")
    _unique(addresses, "management IPs across batches")
    _unique(serials, "replacement serials across batches")
    _unique(seed_ports, "seed ports across LAN sessions and batches")
    if set(addresses).intersection(seed for seed, _port in seed_ports):
        _fail("a seed device cannot be an edge being refreshed")
    return plans


def _discovery_settings(value):
    """Validate runtime discovery options without storing credential values."""
    value = deepcopy(
        _mapping(
            value,
            "discovery settings",
            {
                "protocol_order",
                "retry",
                "use_global_credentials",
                "global_credentials",
                "discovery_specific_credentials",
            },
        )
    )
    if "protocol_order" in value and value["protocol_order"] not in (
        "ssh",
        "telnet",
        "ssh, telnet",
    ):
        _fail("protocol_order must be ssh, telnet, or 'ssh, telnet'")
    if "retry" in value and (
        not isinstance(value["retry"], int)
        or isinstance(value["retry"], bool)
        or value["retry"] < 0
    ):
        _fail("discovery retry must be a non-negative integer")
    if "use_global_credentials" in value and not isinstance(value["use_global_credentials"], bool):
        _fail("use_global_credentials must be a boolean")
    specific_keys = {
        "cli_credentials_list",
        "http_read_credential",
        "http_write_credential",
        "snmp_v2_read_credential",
        "snmp_v2_write_credential",
        "snmp_v3_credential",
        "net_conf_port",
    }
    for kind in ("global_credentials", "discovery_specific_credentials"):
        if kind not in value:
            continue
        credentials = _mapping(
            value[kind],
            kind,
            (
                specific_keys
                if kind == "discovery_specific_credentials"
                else {
                    "cli_credentials_list",
                    "http_read_credential_list",
                    "http_write_credential_list",
                    "snmp_v2_read_credential_list",
                    "snmp_v2_write_credential_list",
                    "snmp_v3_credential_list",
                    "net_conf_port_list",
                }
            ),
        )
        for name, credential in credentials.items():
            if name == "net_conf_port":
                if (
                    not isinstance(credential, (str, int))
                    or isinstance(credential, bool)
                    or not str(credential).isdigit()
                    or not 1 <= int(credential) <= 65535
                ):
                    _fail("net_conf_port must be a valid port")
                credentials[name] = str(credential)
                continue
            entries = _list(credential, name) if name.endswith("_list") else [credential]
            for entry in entries:
                _mapping(entry, name)
                if kind == "global_credentials":
                    allowed = {"description", "username"}
                    required = {"description"}
                    if not name.startswith(("snmp_v2_", "net_conf_")):
                        required.add("username")
                elif name == "cli_credentials_list":
                    allowed, required = {
                        "username",
                        "password",
                        "enable_password",
                        "description",
                    }, {"username", "password"}
                elif name.startswith("http_"):
                    allowed, required = {"username", "password", "port", "secure", "description"}, {
                        "username",
                        "password",
                        "port",
                    }
                    if (
                        not isinstance(entry.get("port"), int)
                        or isinstance(entry["port"], bool)
                        or not 1 <= entry["port"] <= 65535
                    ):
                        _fail("HTTP credential port must be a valid integer port")
                    if "secure" in entry and not isinstance(entry["secure"], bool):
                        _fail("HTTP credential secure must be a boolean")
                elif name.startswith("snmp_v2_"):
                    allowed, required = {"community", "description"}, {"community"}
                else:
                    allowed = {
                        "username",
                        "snmp_mode",
                        "auth_type",
                        "auth_password",
                        "privacy_type",
                        "privacy_password",
                        "description",
                    }
                    required = {"username", "snmp_mode"}
                    mode = entry.get("snmp_mode")
                    if mode not in ("AUTHPRIV", "AUTHNOPRIV", "NOAUTHNOPRIV"):
                        _fail("invalid SNMPv3 snmp_mode")
                    if mode != "NOAUTHNOPRIV":
                        required.update(("auth_type", "auth_password"))
                        if entry.get("auth_type") not in ("SHA", "MD5"):
                            _fail("invalid SNMPv3 auth_type")
                        if (
                            not isinstance(entry.get("auth_password"), str)
                            or len(entry["auth_password"]) < 8
                        ):
                            _fail("SNMPv3 auth_password must contain at least eight characters")
                    if mode == "AUTHPRIV":
                        required.update(("privacy_type", "privacy_password"))
                        if entry.get("privacy_type") not in ("AES128", "AES192", "AES256"):
                            _fail("invalid SNMPv3 privacy_type")
                        if (
                            not isinstance(entry.get("privacy_password"), str)
                            or len(entry["privacy_password"]) < 8
                        ):
                            _fail("SNMPv3 privacy_password must contain at least eight characters")
                _mapping(entry, name, allowed)
                for key in required | (set(entry) - {"port", "secure"}):
                    if key != "port" and (not isinstance(entry.get(key), str) or not entry[key]):
                        _fail(name + "." + key + " must be a non-empty string")
    return value


def edge_same_ip_discovery_config(plan):
    """Build exact-IP discovery jobs; override whole credential types per device."""
    jobs = []
    for mapping in plan["mappings"]:
        settings = deepcopy(plan.get("discovery", {}))
        for key, value in mapping.get("discovery", {}).items():
            if key in ("global_credentials", "discovery_specific_credentials"):
                settings[key] = dict(settings.get(key, {}), **deepcopy(value))
            else:
                settings[key] = deepcopy(value)
        settings.setdefault("protocol_order", "ssh")
        settings.setdefault("retry", 2)
        settings.setdefault(
            "use_global_credentials", not bool(settings.get("discovery_specific_credentials"))
        )
        source = (
            "global_credentials"
            if settings["use_global_credentials"]
            else "discovery_specific_credentials"
        )
        settings.pop(
            (
                "discovery_specific_credentials"
                if settings["use_global_credentials"]
                else "global_credentials"
            ),
            None,
        )
        if source == "discovery_specific_credentials" and not settings.get(source):
            _fail("discovery requires device credentials when use_global_credentials is false")
        ip = mapping["management_ip"]
        jobs.append(
            dict(
                settings,
                discovery_name="same-ip-" + plan["name"] + "-" + ip.replace(".", "-"),
                discovery_type="SINGLE",
                ip_address_list=[ip],
            )
        )
    return jobs


def edge_same_ip_plan(batches, swim_enabled=False):
    """Plan generated LAN automation or discovery from one IP/serial mapping."""
    if not isinstance(swim_enabled, bool):
        _fail("SWIM enabled control must be a boolean")
    plans = []
    for batch in _list(batches, "batches"):
        _mapping(
            batch,
            "batch",
            {
                "name",
                "fabric_site_name_hierarchy",
                "onboarding_method",
                "new_devices",
                "device_mapping",
                "allow_empty_host_port_config",
            },
        )
        new = _mapping(batch.get("new_devices", {}), "new_devices")
        if "device_ips" in new:
            # Preserve the original fingerprint and schema for existing users
            # and their already-published recovery snapshots.
            legacy = deepcopy(batch)
            legacy["new_devices"].pop("golden_image", None)
            plan = _legacy_plan([legacy])[0]
            plan.update(legacy_input=True, onboarding_method="lan_automation")
            plans.append(_golden_image_plan(plan, new, swim_enabled))
            continue
        name = _string(batch.get("name"), "batch name")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name):
            _fail("batch name must be a safe filename")
        site = _hierarchy(batch.get("fabric_site_name_hierarchy"))
        method = batch.get("onboarding_method", "lan_automation")
        if method not in ("lan_automation", "discovery"):
            _fail("onboarding_method must be lan_automation or discovery")
        _mapping(
            new, "new_devices", {"isis_domain_pwd", "golden_image", "lan_automation_config"}
            if method == "lan_automation"
            else {"discovery", "golden_image"}
        )
        if "isis_domain_pwd" in new:
            _string(new["isis_domain_pwd"], "isis_domain_pwd")
        allow_empty = batch.get("allow_empty_host_port_config", False)
        if not isinstance(allow_empty, bool):
            _fail("allow_empty_host_port_config must be a boolean")
        mappings = []
        for item in _list(batch.get("device_mapping"), "device_mapping"):
            _mapping(
                item,
                "device_mapping entry",
                {"management_ip", "replacement_serial_number", "interface_migration", "discovery"},
            )
            migration = _mapping(
                item.get("interface_migration", {}),
                "interface_migration",
                {"only_mapped", "port_assignments", "port_channels"},
            )
            only_mapped = migration.get("only_mapped", False)
            if not isinstance(only_mapped, bool):
                _fail("interface_migration.only_mapped must be a boolean")
            assignments = _interface_pairs(
                migration.get("port_assignments", []), "port_assignments"
            )
            channels = _interface_pairs(migration.get("port_channels", []), "port_channels")
            _unique(
                [p["destination"].casefold() for p in assignments + channels],
                "assignment/channel destination interfaces",
            )
            if only_mapped and not assignments and not channels:
                _fail("only_mapped requires at least one interface mapping")
            mapping = {
                "management_ip": _ip(item.get("management_ip")),
                "replacement_serial_number": _serial(item.get("replacement_serial_number")),
                "interface_migration": {
                    "only_mapped": only_mapped,
                    "port_assignments": assignments,
                    "port_channels": channels,
                },
            }
            if "discovery" in item:
                if method != "discovery":
                    _fail("per-device discovery settings require discovery onboarding")
                mapping["discovery"] = _discovery_settings(item["discovery"])
            mappings.append(mapping)
        ips = [m["management_ip"] for m in mappings]
        _unique(ips, "batch management IPs")
        if len(ips) > 500:
            _fail("a batch supports at most 500 management IPs")
        serial_by_ip = {m["management_ip"]: m["replacement_serial_number"] for m in mappings}
        cleanup = {
            "component_specific_filters": {"components_list": ["port_assignments", "port_channels"]}
        }
        restore = {"component_specific_filters": {}}
        for component in ("port_assignments", "port_channels"):
            cleanup["component_specific_filters"][component] = [
                {"fabric_site_name_hierarchy": site, "device_ips": ips}
            ]
            restore["component_specific_filters"][component] = [
                {
                    "fabric_site_name_hierarchy": site,
                    "source_device_ip": m["management_ip"],
                    "destination_device_ip": m["management_ip"],
                    "only_mapped_interfaces": m["interface_migration"]["only_mapped"],
                    "interface_mappings": [
                        {
                            "source_interface_name": p["source"],
                            "destination_interface_name": p["destination"],
                        }
                        for p in m["interface_migration"][component]
                    ],
                }
                for m in mappings
            ]
        # Runtime credentials may rotate between phases; the physical identity,
        # target scope, method, and migration intent remain immutable.
        fingerprint = _hash(
            {
                "name": name,
                "site": site,
                "method": method,
                "allow_empty": allow_empty,
                "mappings": [{k: v for k, v in m.items() if k != "discovery"} for m in mappings],
            }
        )
        plan = {
            "name": name,
            "site": site,
            "ips": ips,
            "serial_by_ip": serial_by_ip,
            "mappings": mappings,
            "onboarding_method": method,
            "legacy_input": False,
            "fingerprint": fingerprint,
            "allow_empty_host_port_config": allow_empty,
            "generator_configs": {
                "inventory": {
                    "global_filters": {"devices": ips, "device_identifier": "ip_address"}
                },
                "provision": {
                    "component_specific_filters": {
                        "components_list": ["wired"],
                        "wired": [{"management_ip_address": ips}],
                    }
                },
                "fabric": {
                    "component_specific_filters": {
                        "components_list": ["fabric_devices"],
                        "fabric_devices": [{"fabric_name": site, "device_ip": ip} for ip in ips],
                    }
                },
                "cleanup": cleanup,
                "restore": restore,
            },
        }
        if method == "discovery":
            plan["discovery"] = _discovery_settings(new.get("discovery", {}))
            edge_same_ip_discovery_config(plan)
        elif "isis_domain_pwd" in new:
            plan["isis_domain_pwd"] = new["isis_domain_pwd"]
        if "lan_automation_config" in new:
            plan["lan_config"] = _explicit_lan_config(new["lan_automation_config"], plan)
            # Keep existing fingerprints unchanged when no override is supplied.
            plan["fingerprint"] = _hash(
                {"fingerprint": fingerprint, "lan_automation_config": plan["lan_config"]}
            )
        plans.append(_golden_image_plan(plan, new, swim_enabled))
    _unique([p["name"].casefold() for p in plans], "case-insensitive batch names")
    _unique([ip for p in plans for ip in p["ips"]], "management IPs across batches")
    _unique(
        [s for p in plans for serial in p["serial_by_ip"].values() for s in serial.split(",")],
        "replacement serials across batches",
    )
    claims = {}
    for plan in plans:
        if "golden_image" in plan:
            golden = plan["golden_image"]
            scope = (golden["site_name"].casefold(), golden["device_image_family_name"].casefold())
            if scope in claims and claims[scope] != golden["image_name"]:
                _fail("conflicting golden images for the same site and device image family across batches")
            claims[scope] = golden["image_name"]
    return plans


def _explicit_lan_config(config, plan):
    """Validate supplied sessions and derive targets for a single unscoped session."""
    config = deepcopy(_list(config, "new_devices.lan_automation_config"))
    for operation in config:
        _mapping(operation, "LAN automation operation", {"lan_automation"})
        lan = _mapping(operation.get("lan_automation"), "lan_automation")
        if "discovery_devices" not in lan and len(config) == 1:
            lan["discovery_devices"] = [
                {"device_management_ip_address": ip} for ip in plan["ips"]
            ]
    config = edge_same_ip_capture_lan(config, plan)
    _legacy_plan(
        [{
            "name": plan["name"],
            "fabric_site_name_hierarchy": plan["site"],
            "new_devices": {"device_ips": plan["ips"], "lan_automation_config": config},
            "device_mapping": [
                {k: m[k] for k in ("management_ip", "interface_migration")}
                for m in plan["mappings"]
            ],
        }]
    )
    return config


def edge_same_ip_capture_lan(config, plan):
    """Substitute serials by IP and validate captured LAN session settings."""
    result = deepcopy(_list(config, "LAN automation config"))
    covered = []
    for operation in result:
        _mapping(operation, "LAN automation operation", {"lan_automation"})
        lan = _mapping(operation.get("lan_automation"), "LAN session")
        if "isis_domain_pwd" in lan:
            _fail("LAN capture must not contain IS-IS secrets; use new_devices.isis_domain_pwd")
        devices = _list(lan.get("discovery_devices"), "discovery_devices")
        for device in devices:
            _mapping(device, "discovery device")
            ip = _ip(device.get("device_management_ip_address"))
            if ip not in plan["serial_by_ip"]:
                _fail("LAN config contains an unexpected management IP")
            device["device_serial_number"] = plan["serial_by_ip"][ip]
            covered.append(ip)
        subset = [m for m in plan["mappings"] if m["management_ip"] in covered[-len(devices) :]]
        _legacy_plan(
            [
                {
                    "name": plan["name"],
                    "fabric_site_name_hierarchy": lan.get("discovered_device_site_name_hierarchy"),
                    "new_devices": {
                        "device_ips": [d["device_management_ip_address"] for d in devices],
                        "lan_automation_config": [operation],
                    },
                    "device_mapping": [
                        {
                            "management_ip": m["management_ip"],
                            "interface_migration": m["interface_migration"],
                        }
                        for m in subset
                    ],
                }
            ]
        )
    if sorted(covered) != sorted(plan["ips"]):
        _fail("LAN config must cover exactly every replacement management IP once")
    return result


def edge_same_ip_onboarding_preflight(plans, manifests):
    """Validate all generated seed claims before any batch is removed."""
    addresses = {ip for p in plans for ip in p["ips"]}
    claims = {}
    old_serials = []
    new_serials = {
        s for p in plans for serial in p["serial_by_ip"].values() for s in serial.split(",")
    }
    for plan in plans:
        manifest = manifests[plan["name"]]
        old_serials.extend(
            s for d in manifest["old_devices"] for s in d["serial_number"].split(",")
        )
        if plan["onboarding_method"] != "lan_automation":
            continue
        for operation in edge_same_ip_lan_config(plan, manifest):
            lan = operation["lan_automation"]
            seed = lan["primary_device_management_ip_address"]
            if addresses.intersection({seed, lan.get("peer_device_management_ip_address")}):
                _fail("a seed device cannot be an edge being refreshed")
            for port in lan["primary_device_interface_names"]:
                key = (seed, port.casefold())
                if key in claims and claims[key] != plan["name"]:
                    _fail("seed ports across batches must be unique")
                claims[key] = plan["name"]
    _unique(old_serials, "original device serials across batches")
    if set(old_serials) & new_serials:
        _fail("replacement serials must differ from every old device across batches")
    return True


def edge_same_ip_devices(raw_module_result):
    """Unwrap the raw network_device_info result without treating errors as absence."""
    result = _mapping(raw_module_result, "inventory query result")
    if result.get("failed") or result.get("unreachable"):
        _fail("inventory query failed; device absence is unproven")
    response = _mapping(result.get("catalystcenter_response"), "inventory API response")
    records = _list(response.get("response"), "inventory API response records", nonempty=False)
    for record in records:
        _mapping(record, "inventory device")
    return deepcopy(records)


def _api_records(result, label):
    """Require a successful structured query before interpreting empty data."""
    _mapping(result, label + " result")
    if result.get("failed") or result.get("unreachable"):
        _fail(label + " failed; the requested state is unproven")
    response = _mapping(result.get("catalystcenter_response"), label + " API response")
    rows = _list(response.get("response"), label + " response records", nonempty=False)
    for row in rows:
        _mapping(row, label + " record")
    return rows


def edge_same_ip_site_id(result, plan):
    """Resolve an exact hierarchy without depending on old inventory records."""
    matches = [row for row in _api_records(result, "site lookup") if row.get("nameHierarchy") == plan["site"]]
    if len(matches) != 1:
        _fail("site lookup must resolve exactly one site for the saved fabric hierarchy")
    return _string(matches[0].get("id"), "site ID")


def edge_same_ip_fabric_id(result, site_id, allow_empty=False):
    """Resolve the fabric ID, which is distinct from the network hierarchy ID."""
    _string(site_id, "site ID")
    rows = _api_records(result, "fabric lookup")
    if not rows and allow_empty:
        return ""
    if len(rows) != 1 or rows[0].get("siteId") != site_id:
        _fail("fabric lookup must resolve exactly one fabric for the saved site ID")
    return _string(rows[0].get("id"), "fabric ID")


def _uuid_fabric_rows(result, fabric_id, device_uuid):
    """Validate an exact fabric and device query before interpreting its rows."""
    _string(fabric_id, "fabric ID")
    _string(device_uuid, "old device UUID")
    rows = _api_records(result, "old UUID fabric lookup")
    for row in rows:
        if row.get("fabricId") != fabric_id or row.get("networkDeviceId") != device_uuid:
            _fail("old UUID fabric lookup returned a different fabric or device")
    if len(rows) > 1:
        _fail("old UUID fabric lookup returned duplicate memberships")
    return rows


def edge_same_ip_old_fabric(result, fabric_id, device_uuid, expected_state="absent"):
    """Evaluate UUID membership independently of whether inventory still exists."""
    if expected_state not in ("present", "absent", "any"):
        _fail("old fabric expected state must be present, absent or any")
    rows = _uuid_fabric_rows(result, fabric_id, device_uuid)
    if expected_state == "any":
        return True
    return bool(rows) if expected_state == "present" else not rows


def edge_same_ip_source_fabric_membership(identities, results, fabric_id):
    """Classify validated source identities by their membership in the target fabric."""
    identities = _list(identities, "source device identities")
    results = _list(results, "source fabric query results", nonempty=False)
    if len(results) != len(identities):
        _fail("source fabric query results must cover every source device")
    missing_ips, unsupported_ips = [], []
    for identity, result in zip(identities, results):
        identity = _mapping(identity, "source device identity")
        ip = _ip(identity.get("management_ip"))
        if _mapping(result, "source fabric query result").get("status") != 200:
            _fail("source fabric query did not return a successful status")
        rows = _uuid_fabric_rows(result, fabric_id, identity.get("uuid"))
        if not rows:
            missing_ips.append(ip)
            continue
        roles = [
            _string(role, "source fabric device role")
            for role in _list(rows[0].get("deviceRoles"), "source fabric deviceRoles", nonempty=False)
        ]
        _unique(roles, "source fabric device roles")
        if roles != ["EDGE_NODE"]:
            unsupported_ips.append(ip)
    return {"missing_ips": sorted(missing_ips), "unsupported_ips": sorted(unsupported_ips)}


def _identity(record):
    _mapping(record, "device identity")
    return {"management_ip": _ip(record.get("managementIpAddress", record.get("management_ip"))),
            "uuid": _string(record.get("id") or record.get("instanceUuid") or record.get("uuid"), "device UUID"),
            "serial_number": _serial(record.get("serialNumber", record.get("serial_number"))),
            "hostname": _string(record.get("hostname"), "device hostname")}


def edge_same_ip_identities(records, ips, complete=True):
    """Normalize unique device identities and validate the requested IP scope."""
    identities = [_identity(record) for record in _list(records, "device records", nonempty=False)]
    found_ips = [identity["management_ip"] for identity in identities]
    _unique(found_ips, "inventory response management IPs")
    _unique([identity["uuid"] for identity in identities], "inventory response UUIDs")
    if set(found_ips) - set(ips) or (complete and set(found_ips) != set(ips)):
        _fail("inventory response does not match the requested management IP set")
    return identities


def _normalize_host_ports(config, label):
    """Combine component-specific exports without hiding duplicate interfaces."""
    grouped = {}
    for entry in _list(config, label, nonempty=False):
        _mapping(entry, label + " entry", {"ip_address", "fabric_site_name_hierarchy", "port_assignments", "port_channels"})
        ip = _ip(entry.get("ip_address"))
        site = _hierarchy(entry.get("fabric_site_name_hierarchy"), label + " fabric hierarchy")
        combined = grouped.setdefault((ip, site), {"ip_address": ip, "fabric_site_name_hierarchy": site})
        for component in ("port_assignments", "port_channels"):
            if component in entry:
                combined.setdefault(component, []).extend(
                    deepcopy(_list(entry[component], label + " " + component, nonempty=False)))
    for entry in grouped.values():
        assignment_names, channel_names = [], []
        for assignment in entry.get("port_assignments", []):
            _mapping(assignment, label + " port assignment")
            assignment_names.append(_string(assignment.get("interface_name"), "assignment interface").casefold())
        for channel in entry.get("port_channels", []):
            _mapping(channel, label + " port channel")
            channel_names.extend(_string(interface, "channel member interface").casefold() for interface in
                                 _list(channel.get("interface_names"), "channel member interfaces"))
        # An original Catalyst Center export may represent the same member in
        # both components; the migration generator decides destination validity.
        _unique(assignment_names, label + " assignment interfaces")
        _unique(channel_names, label + " channel member interfaces")
    return list(grouped.values())


def _host_payload(config, plan, label):
    entries = _normalize_host_ports(
        _list(config, label, nonempty=not plan.get("allow_empty_host_port_config", False)), label)
    for entry in entries:
        if entry["ip_address"] not in plan["ips"] or entry["fabric_site_name_hierarchy"] != plan["site"]:
            _fail(label + " includes an unexpected device or fabric hierarchy")
        if not entry.get("port_assignments") and not entry.get("port_channels") and not plan.get("allow_empty_host_port_config", False):
            _fail(label + " contains no host ports for a requested device")
    seen = {entry["ip_address"] for entry in entries}
    if not plan.get("allow_empty_host_port_config", False) and set(seen) != set(plan["ips"]):
        _fail(label + " must cover every requested device")
    return entries


def edge_same_ip_missing_host_port_ips(config, plan):
    """List source IPs without captured assignments or channels."""
    entries = _host_payload(config, dict(plan, allow_empty_host_port_config=True), "original host-port payload")
    captured_ips = {entry["ip_address"] for entry in entries if entry.get("port_assignments") or entry.get("port_channels")}
    return sorted(set(plan["ips"]) - captured_ips)


def _validate_payloads(plan, payloads):
    _mapping(payloads, "captured payloads", PAYLOAD_NAMES)
    if set(payloads) != set(PAYLOAD_NAMES):
        _fail("all five captured payloads are required")
    normalized = deepcopy(payloads)
    inventory = {}
    for entry in _list(payloads["inventory"], "inventory payload"):
        _mapping(entry, "inventory payload entry", {"ip_address_list", "role"})
        if entry.get("role") != "ACCESS":
            _fail("captured inventory role must be ACCESS")
        for ip in _list(entry.get("ip_address_list"), "inventory IP addresses"):
            if ip not in plan["ips"]:
                _fail("inventory payload contains an unexpected management IP")
            inventory[ip] = {"ip_address_list": [ip], "role": "ACCESS"}
    if set(inventory) != set(plan["ips"]):
        _fail("inventory payload must cover exactly every requested device")
    normalized["inventory"] = [inventory[ip] for ip in plan["ips"]]
    provision_ips = []
    for entry in _list(payloads["provision"], "provisioning payload"):
        _mapping(entry, "provisioning entry", {"management_ip_address", "site_name_hierarchy", "provisioning", "force_provisioning"})
        provision_ips.append(entry.get("management_ip_address"))
        provision_site = _hierarchy(entry.get("site_name_hierarchy"), "captured provisioning site")
        if ((provision_site != plan["site"] and not provision_site.startswith(plan["site"] + "/")) or entry.get("provisioning") is not True
                or entry.get("force_provisioning", False) is not False):
            _fail("captured wired provisioning must target the expected site without force provisioning")
    if sorted(provision_ips) != sorted(plan["ips"]):
        _fail("provisioning payload must cover exactly every requested device")
    fabric_ips = []
    for entry in _list(payloads["fabric"], "fabric payload"):
        _mapping(entry, "fabric payload entry", {"fabric_devices"})
        fabric = _mapping(entry.get("fabric_devices"), "fabric configuration", {"fabric_name", "device_config"})
        if fabric.get("fabric_name") != plan["site"]:
            _fail("captured fabric name does not match the requested site; zone capture may be unsupported")
        for device in _list(fabric.get("device_config"), "fabric device_config"):
            _mapping(device, "fabric device")
            if device.get("device_roles") != ["EDGE_NODE"]:
                _fail("only pure EDGE_NODE devices are supported by this role")
            for key, value in device.items():
                if key not in {"device_ip", "device_roles"} and value not in ({}, [], None, False):
                    _fail("edge device has unsupported fabric settings: " + key)
            fabric_ips.append(device.get("device_ip"))
    if sorted(fabric_ips) != sorted(plan["ips"]):
        _fail("fabric payload must cover exactly every requested edge device")
    normalized["cleanup"] = _host_payload(payloads["cleanup"], plan, "original host-port payload")
    normalized["restore"] = _host_payload(payloads["restore"], plan, "mapped host-port payload")
    expected = _remap_ports(normalized["cleanup"], plan["mappings"])
    if not edge_same_ip_ports_match(expected, normalized["restore"]) or not edge_same_ip_ports_match(normalized["restore"], expected):
        _fail("mapped restoration payload does not match the original configuration and interface mappings")
    return normalized


def _remap_ports(original, mappings):
    by_ip = {item["management_ip"]: item["interface_migration"] for item in mappings}
    captured_ips = {entry["ip_address"] for entry in original}
    for ip, mapping in by_ip.items():
        if ip not in captured_ips and (mapping["port_assignments"] or mapping["port_channels"]):
            _fail("a mapped source device was absent from the original capture")
    result = []
    for entry in original:
        copied = {"ip_address": entry["ip_address"], "fabric_site_name_hierarchy": entry["fabric_site_name_hierarchy"]}
        mapping = by_ip[entry["ip_address"]]
        for component in ("port_assignments", "port_channels"):
            remaps = {pair["source"].casefold(): pair["destination"] for pair in mapping[component]}
            items = []
            available = set()
            for source in entry.get(component, []):
                names = ([source["interface_name"]] if component == "port_assignments" else source["interface_names"])
                available.update(name.casefold() for name in names)
                names = [remaps.get(name.casefold(), name) for name in names
                         if not mapping["only_mapped"] or name.casefold() in remaps]
                if names:
                    item = deepcopy(source)
                    if component == "port_assignments":
                        item["interface_name"] = names[0]
                    else:
                        item["interface_names"] = names
                    items.append(item)
            if set(remaps) - available:
                _fail("a mapped source interface was absent from the original capture")
            if items:
                copied[component] = items
        if copied.get("port_assignments") or copied.get("port_channels"):
            result.append(copied)
    return result


def _validate_original_identities(identities, plan):
    """Bind each original physical device to a distinct replacement identity."""
    original_serials = [member for identity in identities for member in identity["serial_number"].split(",")]
    _unique(original_serials, "original device serials")
    replacement_serials = {member for serial in plan["serial_by_ip"].values() for member in serial.split(",")}
    if set(original_serials) & replacement_serials:
        _fail("the replacement must have different serial numbers from the original devices")


def _capture_checksum(manifest):
    """Checksum immutable capture fields separately from resumable progress."""
    # Keep the original checksum algorithm for snapshots created before the
    # fabric-ID fix. Their saved hierarchy can still resolve the ID on resume.
    fields = CAPTURE_FIELDS + ("fabric_id",) if manifest.get("schema_version") in (2, 3, 4) else CAPTURE_FIELDS
    if manifest.get("schema_version") in (3, 4):
        fields += ("onboarding",)
    if manifest.get("schema_version") == 4:
        fields += ("golden_image",)
    return _hash({field: manifest.get(field) for field in fields})


def edge_same_ip_snapshot(plan, records, payloads, controller, fabric_id=None, lan_config=None):
    """Freeze original identities and both original and mapped workflow payloads."""
    fabric_id = _string(fabric_id, "fabric ID")
    identities = edge_same_ip_identities(records, plan["ips"])
    _validate_original_identities(identities, plan)
    payloads = _validate_payloads(plan, payloads)
    manifest = {"schema_version": 2, "controller": _string(controller, "controller"), "fabric_id": fabric_id,
                "fingerprint": plan["fingerprint"], "name": plan["name"], "site": plan["site"],
                "ips": deepcopy(plan["ips"]), "serial_by_ip": deepcopy(plan["serial_by_ip"]),
                "old_devices": identities, "payloads": payloads,
                "hashes": {name: _hash(payloads[name]) for name in PAYLOAD_NAMES},
                "stage": "captured", "stage_index": 0, "replacement_devices": []}
    if not plan.get("legacy_input", True):
        method = plan["onboarding_method"]
        manifest["schema_version"] = 3
        manifest["onboarding"] = {
            "method": method,
            "config": edge_same_ip_capture_lan(plan.get("lan_config", lan_config), plan)
            if method == "lan_automation" else [],
        }
    if "golden_image" in plan:
        manifest["schema_version"] = 4
        manifest["golden_image"] = deepcopy(plan["golden_image"])
    # Reject conflicting explicit LAN site placement while the original devices
    # still exist, rather than discovering the conflict after teardown.
    validated_lan = edge_same_ip_lan_config(plan, manifest)
    if not plan.get("legacy_input", True) and "lan_config" in plan:
        for operation in validated_lan:
            operation["lan_automation"].pop("isis_domain_pwd", None)
        manifest["onboarding"]["config"] = validated_lan
    manifest["capture_checksum"] = _capture_checksum(manifest)
    return manifest


def edge_same_ip_manifest(manifest, plan, controller):
    """Validate a persisted manifest against the current controller and input."""
    _mapping(manifest, "snapshot manifest")
    schema = manifest.get("schema_version")
    if not isinstance(schema, int) or isinstance(schema, bool) or schema not in (1, 2, 3, 4):
        _fail("saved manifest schema version is unsupported")
    if schema in (2, 3, 4):
        _string(manifest.get("fabric_id"), "saved fabric ID")
    elif "fabric_id" in manifest:
        _fail("legacy snapshots cannot contain an unprotected fabric ID")
    if manifest.get("capture_checksum") != _capture_checksum(manifest):
        _fail("saved immutable capture checksum mismatch")
    if schema == 4:
        if not plan.get("golden_image") or manifest.get("golden_image") != plan["golden_image"]:
            _fail("saved golden image intent does not match this run")
    elif "golden_image" in manifest or "golden_image" in plan:
        _fail("golden image intent requires a new schema-4 capture; existing snapshots cannot change image intent")
    for key, expected in (("controller", controller), ("fingerprint", plan["fingerprint"]),
                          ("name", plan["name"]), ("site", plan["site"]), ("ips", plan["ips"]),
                          ("serial_by_ip", plan["serial_by_ip"])):
        if manifest.get(key) != expected:
            _fail("saved manifest " + key + " does not match this run")
    if (manifest.get("stage") not in STAGES + ("onboarded",) or not isinstance(manifest.get("stage_index"), int)
            or isinstance(manifest.get("stage_index"), bool)
            or manifest.get("stage_index") != _stage_index(manifest["stage"])):
        _fail("saved manifest stage is invalid")
    originals = edge_same_ip_identities(manifest.get("old_devices"), plan["ips"])
    _validate_original_identities(originals, plan)
    _validate_payloads(plan, manifest.get("payloads"))
    hashes = _mapping(manifest.get("hashes"), "saved payload hashes", PAYLOAD_NAMES)
    if set(hashes) != set(PAYLOAD_NAMES) or any(hashes[name] != _hash(manifest["payloads"][name]) for name in PAYLOAD_NAMES):
        _fail("saved payload checksum mismatch")
    replacements = edge_same_ip_identities(manifest.get("replacement_devices"), plan["ips"], complete=False)
    if manifest["stage_index"] >= STAGES.index("inventory_ready") and len(replacements) != len(plan["ips"]):
        _fail("saved replacement identities are incomplete")
    if replacements:
        edge_same_ip_identity_guard(replacements, manifest, "new")
    edge_same_ip_lan_config(plan, manifest)
    return deepcopy(manifest)


def _serial_correction_inputs(batches, plans, corrections):
    """Reconstruct the phase-1 inputs so the original fingerprint still proves scope."""
    plans_by_name = {plan["name"]: plan for plan in plans}
    saved_serials = {}
    for correction in _list(corrections, "serial_corrections"):
        _mapping(correction, "serial correction", {"batch", "management_ip", "expected_saved_serial"})
        name = _string(correction.get("batch"), "serial correction batch")
        ip = _ip(correction.get("management_ip"))
        saved_serial = _string(correction.get("expected_saved_serial"), "expected saved serial")
        current = plans_by_name.get(name, {}).get("serial_by_ip", {}).get(ip)
        if current is None:
            _fail(f"serial correction refers to an unknown target in batch {name} at {ip}")
        if current == _serial(saved_serial):
            _fail(f"serial correction must change the saved serial in batch {name} at {ip}")
        if any(not re.fullmatch(r"[A-Z0-9]{11}", member) for member in current.split(",")):
            _fail(f"each corrected chassis serial in batch {name} at {ip} must have 11 alphanumeric characters")
        targets = saved_serials.setdefault(name, {})
        if ip in targets:
            _fail(f"duplicate serial correction in batch {name} at {ip}")
        targets[ip] = saved_serial

    prior_batches = deepcopy(batches)
    for batch in prior_batches:
        name = batch["name"]
        targets = saved_serials.get(name, {})
        if not targets:
            continue
        if plans_by_name[name]["legacy_input"]:
            for operation in batch["new_devices"]["lan_automation_config"]:
                for device in operation["lan_automation"]["discovery_devices"]:
                    ip = device["device_management_ip_address"]
                    if ip in targets:
                        device["device_serial_number"] = targets[ip]
        else:
            for device in batch["device_mapping"]:
                ip = device["management_ip"]
                if ip in targets:
                    device["replacement_serial_number"] = targets[ip]
    return prior_batches, saved_serials


def _repair_lan_authorizations(config, saved_serials, corrected_serials):
    """Update unambiguous PnP authorization entries with the replacement identities."""
    by_serial, removed = {}, set()
    for ip, saved in saved_serials.items():
        corrected = corrected_serials[ip]
        by_serial[saved] = corrected
        old_members = set(saved.split(",")) - set(corrected.split(","))
        new_members = set(corrected.split(",")) - set(saved.split(","))
        removed.update(old_members)
        if len(old_members) == len(new_members) == 1:
            by_serial[next(iter(old_members))] = next(iter(new_members))

    for operation in config:
        lan = operation["lan_automation"]
        if "device_serial_number_authorization" in lan:
            updated = []
            for value in lan["device_serial_number_authorization"]:
                serial = _serial(value)
                if serial in by_serial:
                    updated.append(by_serial[serial])
                elif removed.intersection(serial.split(",")):
                    _fail("serial correction cannot determine the new PnP authorization for selected stack members")
                else:
                    updated.append(value)
            lan["device_serial_number_authorization"] = updated
    return config


def edge_same_ip_repair_manifests(batches, plans, corrections, manifests, controller, swim_enabled):
    """Rebind explicitly declared serials while retaining the captured data and progress."""
    prior_batches, saved_serials = _serial_correction_inputs(batches, plans, corrections)
    prior_plans = edge_same_ip_plan(prior_batches, swim_enabled)
    repaired = {}
    for prior_batch, prior, current in zip(prior_batches, prior_plans, plans):
        name = current["name"]
        targets = saved_serials.get(name, {})
        saved = _mapping(manifests[name], "snapshot manifest")
        old_serials = {}
        for ip, serial in targets.items():
            old_serials[ip] = _serial(serial)
            if _mapping(saved.get("serial_by_ip"), "saved serial mapping").get(ip) != old_serials[ip]:
                _fail(f"expected_saved_serial does not match the saved serial in batch {name} at {ip}")

        # Legacy restore reads authorization entries from the input. When the
        # operator updated those entries too, verify the inverse substitution.
        if targets and prior["legacy_input"] and saved.get("fingerprint") != prior["fingerprint"]:
            lan_config = prior_batch["new_devices"]["lan_automation_config"]
            corrected = {ip: current["serial_by_ip"][ip] for ip in targets}
            _repair_lan_authorizations(lan_config, corrected, old_serials)
            prior, = edge_same_ip_plan([prior_batch], swim_enabled)
        original = edge_same_ip_manifest(saved, prior, controller)
        if original["stage_index"] < _stage_index("awaiting_ip_release"):
            _fail(f"batch {name} has not completed phase 1")
        if targets:
            if original["stage"] not in ("awaiting_ip_release", "restore_started") or original["replacement_devices"]:
                _fail(f"batch {name} must be awaiting IP release or starting restore with no saved replacement identities")
            original["fingerprint"] = current["fingerprint"]
            original["serial_by_ip"] = current["serial_by_ip"]
            if current["onboarding_method"] == "lan_automation":
                if current["legacy_input"]:
                    expected_lan = _repair_lan_authorizations(deepcopy(prior["lan_config"]), old_serials, current["serial_by_ip"])
                    authorization_key = "device_serial_number_authorization"
                    if any(expected["lan_automation"].get(authorization_key) != supplied["lan_automation"].get(authorization_key)
                           for expected, supplied in zip(expected_lan, current["lan_config"])):
                        _fail(f"replace the old serial in the explicit legacy PnP authorization list for batch {name}")
                else:
                    lan = edge_same_ip_capture_lan(original["onboarding"]["config"], current)
                    original["onboarding"]["config"] = _repair_lan_authorizations(lan, old_serials, current["serial_by_ip"])
            original["capture_checksum"] = _capture_checksum(original)
        repaired[name] = edge_same_ip_manifest(original, current, controller)
    edge_same_ip_onboarding_preflight(plans, repaired)
    return repaired, {name: list(targets) for name, targets in saved_serials.items()}


def edge_same_ip_active_session_ids(result):
    response = _mapping(result.get("catalystcenter_response"), "active LAN Automation API response")
    body = _mapping(response.get("response"), "active LAN Automation response body")
    session_ids = _list(body.get("activeSessionIds"), "active LAN Automation session IDs", nonempty=False)
    if str(body.get("activeSessions")) != str(len(session_ids)):
        _fail("active LAN Automation session count does not match returned IDs")
    _unique([_string(session_id, "active LAN Automation session ID") for session_id in session_ids],
            "active LAN Automation session IDs")
    return session_ids


def edge_same_ip_recovery_lan_idle(status_results, plan, manifest):
    """Check active sessions for shared seeds before restarting LAN Automation."""
    seeds = {
        operation["lan_automation"].get(key)
        for operation in edge_same_ip_lan_config(plan, manifest)
        for key in ("primary_device_management_ip_address", "peer_device_management_ip_address")
    }
    seeds.discard(None)
    for result in status_results:
        response = _mapping(result.get("catalystcenter_response"), "LAN Automation session status API response")
        rows = response.get("response")
        rows = [rows] if isinstance(rows, dict) else _list(rows, "LAN Automation session status response")
        for row in rows:
            _mapping(row, "LAN Automation session status")
        matches = [row for row in rows if row.get("id") == result["edge_same_ip_active_session"]]
        if len(matches) != 1:
            _fail("could not verify the scope of an active LAN Automation session")
        session = matches[0]
        primary = _ip(session.get("primaryDeviceManagmentIPAddress"), "active LAN Automation primary seed IP")
        if seeds.intersection({primary, session.get("peerDeviceManagmentIPAddress")}):
            return False
    return True


def _stage_index(stage):
    return STAGES.index("lan_automated" if stage == "onboarded" else stage)


def edge_same_ip_checkpoint(manifest, stage, replacements=None):
    """Advance a durable checkpoint without allowing backward transitions."""
    if stage not in STAGES + ("onboarded",):
        _fail("unknown checkpoint stage")
    if manifest.get("stage") not in STAGES + ("onboarded",) or _stage_index(stage) < _stage_index(manifest["stage"]):
        _fail("a saved checkpoint cannot move backwards")
    result = deepcopy(manifest)
    if replacements is not None and replacements:
        identities = edge_same_ip_identities(replacements, manifest["ips"])
        edge_same_ip_identity_guard(identities, manifest, "new")
        result["replacement_devices"] = identities
    if _stage_index(stage) >= STAGES.index("inventory_ready") and len(result.get("replacement_devices", [])) != len(manifest["ips"]):
        _fail("replacement identities must be saved before marking inventory ready")
    result["stage"] = stage
    result["stage_index"] = _stage_index(stage)
    return result


def edge_same_ip_identity_guard(records, manifest, kind="old"):
    """Reject a reused IP belonging to the wrong physical device."""
    if kind not in ("old", "new"):
        _fail("identity kind must be old or new")
    found = edge_same_ip_identities(records, manifest["ips"], complete=False)
    originals = {item["management_ip"]: item for item in manifest["old_devices"]}
    replacements = {item["management_ip"]: item for item in manifest.get("replacement_devices", [])}
    for identity in found:
        ip = identity["management_ip"]
        old = originals[ip]
        if kind == "old":
            if identity["uuid"] != old["uuid"] or identity["serial_number"] != old["serial_number"]:
                _fail("old-device identity mismatch at " + ip + "; refusing to target the replacement")
        else:
            if identity["uuid"] == old["uuid"] or identity["serial_number"] != manifest["serial_by_ip"][ip]:
                _fail("replacement identity mismatch at " + ip)
            saved = replacements.get(ip)
            if saved and (identity["uuid"] != saved["uuid"] or identity["serial_number"] != saved["serial_number"]):
                _fail("replacement identity changed after checkpoint at " + ip)
    return [identity["management_ip"] for identity in found]


def _desired_hostnames(plan, manifest):
    captured = {item["management_ip"]: item["hostname"] for item in manifest["old_devices"]}
    desired = captured.copy()
    for operation in edge_same_ip_lan_config(plan, manifest):
        for device in operation["lan_automation"]["discovery_devices"]:
            ip = device["device_management_ip_address"]
            hostname = device["device_host_name"]
            # A short override retains the captured domain. An explicit FQDN
            # supplies the complete desired hostname, including its domain.
            domain = captured[ip].partition(".")[2]
            if "." not in hostname and domain:
                hostname += "." + domain
            desired[ip] = hostname
    return desired


def _hostname_matches(expected, observed):
    if not isinstance(observed, str) or not observed:
        return False
    expected = expected.casefold()
    return observed.casefold() in (expected, expected.partition(".")[0])


def edge_same_ip_hostname_mismatches(raw_result, plan, manifest):
    """Summarize hostname mismatches without exposing the inventory response."""
    response = raw_result.get("catalystcenter_response") if isinstance(raw_result, dict) else None
    records = response.get("response") if isinstance(response, dict) else None
    if not isinstance(records, list):
        return []
    # Ansible marks the last result failed when its until condition expires,
    # even if the inventory query returned usable records.
    desired = _desired_hostnames(plan, manifest)
    mismatches = []
    for record in records:
        if not isinstance(record, dict):
            continue
        ip = record.get("managementIpAddress")
        if not isinstance(ip, str) or ip not in desired:
            continue
        observed = record.get("hostname")
        if not _hostname_matches(desired[ip], observed):
            display = repr(observed) if isinstance(observed, str) and observed else "<unavailable>"
            mismatches.append(f"{ip} (expected hostname={desired[ip]!r}, observed hostname={display})")
    return mismatches


def edge_same_ip_ready(raw_result, plan, manifest, required_role="", check_hostname=True):
    """Check replacement readiness; temporary incomplete records can retry."""
    if not isinstance(check_hostname, bool):
        _fail("hostname verification control must be a boolean")
    records = edge_same_ip_devices(raw_result)
    seen, ready = [], True
    originals = {item["management_ip"]: item for item in manifest["old_devices"]}
    saved = {item["management_ip"]: item for item in manifest.get("replacement_devices", [])}
    desired_hostnames = _desired_hostnames(plan, manifest)
    for record in records:
        ip = record.get("managementIpAddress")
        if ip not in plan["ips"] or ip in seen:
            _fail("replacement inventory query returned unexpected or duplicate IPs")
        seen.append(ip)
        if record.get("serialNumber"):
            if _serial(record["serialNumber"]) != plan["serial_by_ip"][ip]:
                _fail("unexpected serial number at replacement address " + ip)
        uuid = record.get("id") or record.get("instanceUuid")
        if uuid and uuid == originals[ip]["uuid"]:
            _fail("the original device still owns replacement address " + ip)
        if uuid and ip in saved and uuid != saved[ip]["uuid"]:
            _fail("replacement UUID changed after checkpoint at " + ip)
        if not uuid or not record.get("hostname") or not record.get("serialNumber"):
            ready = False
        hostname = record.get("hostname")
        if check_hostname and not _hostname_matches(desired_hostnames[ip], hostname):
            ready = False
        if record.get("collectionStatus") != "Managed" or record.get("managementState") != "Managed":
            ready = False
        if record.get("reachabilityStatus") not in ("Reachable", "Ping Reachable"):
            ready = False
        if record.get("family") not in ("Switches and Hubs", "Routers"):
            ready = False
        if required_role and record.get("role", "").upper() != required_role.upper():
            ready = False
    return ready and set(seen) == set(plan["ips"])


def edge_same_ip_lan_config(plan, manifest):
    """Fill captured hostnames without persisting LAN secrets in the manifest."""
    if manifest.get("schema_version") in (3, 4) and not plan.get("legacy_input", True):
        onboarding = _mapping(manifest.get("onboarding"), "saved onboarding", {"method", "config"})
        if set(onboarding) != {"method", "config"} or onboarding["method"] != plan["onboarding_method"]:
            _fail("saved onboarding method does not match this run")
        if onboarding["method"] == "discovery":
            if onboarding["config"] != []:
                _fail("discovery snapshots must not contain stored onboarding credentials or LAN config")
            return []
        config = edge_same_ip_capture_lan(onboarding["config"], plan)
        if config != onboarding["config"]:
            _fail("saved onboarding serials do not match the replacement mapping")
    else:
        config = deepcopy(plan["lan_config"])
    originals = {item["management_ip"]: item for item in manifest["old_devices"]}
    sites = {entry["management_ip_address"]: entry["site_name_hierarchy"]
             for entry in manifest["payloads"]["provision"]}
    for operation in config:
        for device in operation["lan_automation"]["discovery_devices"]:
            ip = device["device_management_ip_address"]
            device.setdefault("device_host_name", originals[ip]["hostname"].split(".")[0])
            if "device_site_name_hierarchy" in device and device["device_site_name_hierarchy"] != sites[ip]:
                _fail("discovery device site conflicts with its captured provisioning site")
            device["device_site_name_hierarchy"] = sites[ip]
        if "isis_domain_pwd" in plan:
            operation["lan_automation"]["isis_domain_pwd"] = plan["isis_domain_pwd"]
    return config


def edge_same_ip_lan_execution_config(plan, manifest):
    """Submit short LAN hostnames while preserving captured configuration."""
    config = edge_same_ip_lan_config(plan, manifest)
    for operation in config:
        for device in operation["lan_automation"]["discovery_devices"]:
            device["device_host_name"] = _string(
                device["device_host_name"].split(".", 1)[0], "LAN automation hostname label")
    return config


def edge_same_ip_subset(config, ips, kind="host"):
    """Select only still-present devices for a batched retry operation."""
    wanted = set(ips)
    if kind == "host":
        return [deepcopy(entry) for entry in config if entry["ip_address"] in wanted
                and (entry.get("port_assignments") or entry.get("port_channels"))]
    if kind == "provision":
        return [deepcopy(entry) for entry in config if entry["management_ip_address"] in wanted]
    if kind == "inventory":
        result = []
        for entry in config:
            selected = [ip for ip in entry["ip_address_list"] if ip in wanted]
            if selected:
                copy = deepcopy(entry)
                copy["ip_address_list"] = selected
                result.append(copy)
        return result
    if kind == "fabric":
        result = []
        for entry in config:
            selected = [deepcopy(device) for device in entry["fabric_devices"]["device_config"] if device["device_ip"] in wanted]
            if selected:
                copy = deepcopy(entry)
                copy["fabric_devices"]["device_config"] = selected
                result.append(copy)
        return result
    _fail("unknown workflow payload kind")


def _ports_by_device(config):
    output = {}
    for entry in _normalize_host_ports(config, "host-port payload"):
        key = (entry["ip_address"], entry["fabric_site_name_hierarchy"])
        assignments, channels = {}, {}
        for assignment in entry.get("port_assignments", []):
            name = assignment.get("interface_name", "").casefold()
            if not name or name in assignments:
                _fail("host-port payload has missing or duplicate assignment interfaces")
            copy = deepcopy(assignment)
            copy["interface_name"] = name
            assignments[name] = copy
        for channel in entry.get("port_channels", []):
            names = tuple(sorted(name.casefold() for name in channel.get("interface_names", [])))
            if not names or names in channels or len(set(names)) != len(names):
                _fail("host-port payload has missing or duplicate channel interfaces")
            copy = deepcopy(channel)
            copy["interface_names"] = list(names)
            channels[names] = copy
        if assignments or channels:
            output[key] = {"port_assignments": assignments, "port_channels": channels}
    return output


def _contains(expected, actual):
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(key in actual and _contains(value, actual[key]) for key, value in expected.items())
    if isinstance(expected, list):
        return expected == actual
    return expected == actual


def edge_same_ip_ports_match(expected, actual):
    """Compare desired port fields while allowing controller-generated defaults."""
    desired, observed = _ports_by_device(expected), _ports_by_device(actual)
    if set(desired) != set(observed):
        return False
    for key, components in desired.items():
        for component, entries in components.items():
            if set(entries) != set(observed[key][component]):
                return False
            if any(not _contains(value, observed[key][component][name]) for name, value in entries.items()):
                return False
    return True


def edge_same_ip_fabric(result, plan, expected_ips, expected_state="present"):
    """Evaluate the fabric info manager response without trusting success alone."""
    _mapping(result, "fabric query result")
    if expected_state not in ("present", "absent"):
        _fail("fabric expected state must be present or absent")
    if result.get("failed") or result.get("unreachable"):
        _fail("fabric query failed; membership is unproven")
    if not isinstance(result.get("status", "success"), str) or result.get("status", "success").lower() != "success":
        _fail("fabric query did not report success")
    if set(expected_ips) - set(plan["ips"]) or len(set(expected_ips)) != len(expected_ips):
        _fail("fabric verification IPs must be a unique subset of this batch")
    fragments = _list(result.get("response"), "fabric query response", nonempty=False)
    if fragments == ["No fabric devices found for the given filters."]:
        return expected_state == "absent"
    entries, blocks = [], 0
    for fragment in fragments:
        if isinstance(fragment, list) and len(fragment) == 1 and isinstance(fragment[0], dict) and "fabric_info" in fragment[0]:
            blocks += 1
            entries.extend(_list(fragment[0]["fabric_info"], "fabric_info", nonempty=False))
        elif not isinstance(fragment, str) or fragment == "No fabric devices found for the given filters.":
            _fail("fabric query returned a malformed response fragment")
    if blocks != 1:
        _fail("fabric query must return exactly one structured fabric_info block")
    seen = []
    for entry in entries:
        _mapping(entry, "fabric device")
        ip = _ip(entry.get("device_ip"))
        if ip not in expected_ips or ip in seen:
            _fail("fabric query returned unexpected or duplicate management IPs")
        seen.append(ip)
        details = _list(entry.get("fabric_details"), "fabric device details")
        for detail in details:
            _mapping(detail, "fabric device detail")
            if expected_state == "present" and detail.get("deviceRoles") != ["EDGE_NODE"]:
                _fail("only pure EDGE_NODE fabric membership is supported")
    if expected_state == "absent":
        return not seen
    return set(seen) == set(expected_ips)


class FilterModule:
    """Ansible's collection filter entry point."""

    def filters(self):
        return {name: globals()[name] for name in (
            "edge_same_ip_plan", "edge_same_ip_devices", "edge_same_ip_identities", "edge_same_ip_snapshot",
            "edge_same_ip_manifest", "edge_same_ip_checkpoint", "edge_same_ip_identity_guard",
            "edge_same_ip_ready", "edge_same_ip_lan_config", "edge_same_ip_lan_execution_config",
            "edge_same_ip_hostname_mismatches",
            "edge_same_ip_subset", "edge_same_ip_ports_match", "edge_same_ip_missing_host_port_ips",
            "edge_same_ip_fabric",
            "edge_same_ip_site_id", "edge_same_ip_fabric_id", "edge_same_ip_old_fabric", "edge_same_ip_source_fabric_membership",
            "edge_same_ip_capture_lan", "edge_same_ip_discovery_config", "edge_same_ip_onboarding_preflight",
            "edge_same_ip_active_session_ids", "edge_same_ip_recovery_lan_idle",
        )}
