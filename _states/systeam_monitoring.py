"""
SysChecks (SysTeam) Monitoring state module for SaltStack.

Provides idempotent present/absent states for all SysChecks resources.
Calls execution module functions via ``__salt__["systeam_monitoring.*"]``.
"""

import os
import sys

_UTILS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "_utils"))
if os.path.isdir(_UTILS_DIR) and _UTILS_DIR not in sys.path:
    sys.path.insert(0, _UTILS_DIR)

from systeam_monitoring_common import (  # noqa: E402
    CHECK_COMPARE_FIELDS as _CHECK_COMPARE_FIELDS,
    CHECK_SECRET_FIELDS as _CHECK_SECRET_FIELDS,
    MAINTENANCE_FIELDS as _MAINTENANCE_COMPARE_FIELDS,
    ONCALL_SCALAR_FIELDS as _ONCALL_SCALAR_FIELDS,
    SERVICE_COMPARE_FIELDS as _SERVICE_COMPARE_FIELDS,
    SLO_FIELDS as _SLO_COMPARE_FIELDS,
    STATUS_PAGE_COMPARE_FIELDS as _STATUS_PAGE_COMPARE_FIELDS,
    build_update_kwargs as _build_update_kwargs,
    config_differ as _config_differ,
    field_differs as _differs,
    find_by_name as _find_by_name,
    lists_differ as _lists_differ,
    make_result as _result,
    merge_server_masked_secrets as _merge_server_masked_secrets,
    normalize_list_of_dicts as _normalize_list_of_dicts,
    normalize_pb_step as _normalize_pb_step,
    parse_instant as _instant,
    service_channels_differ as _service_channels_differ,
    state_has_changes as _has_changes,
)

__virtualname__ = "systeam_monitoring"


def __virtual__():
    return __virtualname__


# ---------------------------------------------------------------------------
# Generic present/absent
# ---------------------------------------------------------------------------

def _generic_present(name, resource_type, list_fn, create_fn, update_fn,
                     create_kwargs, compare_fields, id_field="id",
                     force_update=False, force_fields=None):
    """Idempotent create-or-update for a named resource."""
    existing = _find_by_name(list_fn(), name)
    desired = dict(create_kwargs)
    desired["name"] = name

    if existing is None:
        if __opts__["test"]:  # noqa: F821
            return _result(name, None, f"{resource_type} '{name}' would be created")
        result = create_fn(**desired)
        return _result(name, True, f"{resource_type} '{name}' created", changes={"old": None, "new": result})

    if not _has_changes(existing, desired, compare_fields) and not force_update:
        return _result(name, True, f"{resource_type} '{name}' is up to date")

    if __opts__["test"]:  # noqa: F821
        return _result(name, None, f"{resource_type} '{name}' would be updated")

    update_kwargs = _build_update_kwargs(existing, desired, compare_fields)
    if force_fields:
        for fkey, fval in force_fields.items():
            if fval is not None:
                update_kwargs[fkey] = fval
    result = update_fn(existing[id_field], **update_kwargs)
    return _result(name, True, f"{resource_type} '{name}' updated", changes={"old": existing, "new": result})


def _generic_absent(name, resource_type, list_fn, delete_fn, id_field="id"):
    """Idempotent delete for a named resource."""
    existing = _find_by_name(list_fn(), name)
    if existing is None:
        return _result(name, True, f"{resource_type} '{name}' is already absent")
    if __opts__["test"]:  # noqa: F821
        return _result(name, None, f"{resource_type} '{name}' would be deleted")
    delete_fn(existing[id_field])
    return _result(name, True, f"{resource_type} '{name}' deleted", changes={"old": existing, "new": None})


# ---------------------------------------------------------------------------
# Project
# ---------------------------------------------------------------------------

def project_present(name, organization_id, description=None, access_control_enabled=False):
    """Ensure a project exists with the given configuration."""
    compare_fields = ("name", "description", "access_control_enabled")
    create_kwargs = {
        "organization_id": organization_id,
        "description": description,
        "access_control_enabled": access_control_enabled,
    }

    def list_fn():
        return __salt__["systeam_monitoring.project_list"](organization_id)  # noqa: F821

    def create_fn(**kwargs):
        org_id = kwargs.pop("organization_id")
        return __salt__["systeam_monitoring.project_create"](org_id, **kwargs)  # noqa: F821

    def update_fn(project_id, **kwargs):
        return __salt__["systeam_monitoring.project_update"](organization_id, project_id, **kwargs)  # noqa: F821

    return _generic_present(name, "Project", list_fn, create_fn, update_fn, create_kwargs, compare_fields)


def project_absent(name, organization_id):
    """Ensure a project does not exist."""
    return _generic_absent(
        name, "Project",
        lambda: __salt__["systeam_monitoring.project_list"](organization_id),  # noqa: F821
        lambda pid: __salt__["systeam_monitoring.project_delete"](organization_id, pid),  # noqa: F821
    )


# ---------------------------------------------------------------------------
# Check
# ---------------------------------------------------------------------------

def check_present(name, type, project_id, description=None, is_active=True,
                  interval=60, grace_period=60, timeout=10, url=None, host=None,
                  port=None, ping_count=3, ssl_verify=True, alert_after_failures=1,
                  geo_monitoring_enabled=None, assigned_agent_id=None,
                  escalation_policy_id=None, traceroute_on_timeout=True,
                  dns_server=None, dns_record_type=None, dns_expected_value=None,
                  http_method=None, auth_method=None, schedule_type=None,
                  cron_expression=None, cron_timezone=None, mail_domain=None,
                  force_secret_update=False, **kwargs):
    """Ensure a check exists with the given configuration (supports all 114 contract fields via kwargs)."""
    create_kwargs = {
        "type": type, "project_id": project_id, "description": description,
        "is_active": is_active, "interval": interval, "grace_period": grace_period,
        "timeout": timeout, "url": url, "host": host, "port": port,
        "ping_count": ping_count, "ssl_verify": ssl_verify,
        "alert_after_failures": alert_after_failures,
        "geo_monitoring_enabled": geo_monitoring_enabled,
        "assigned_agent_id": assigned_agent_id,
        "escalation_policy_id": escalation_policy_id,
        "traceroute_on_timeout": traceroute_on_timeout,
        "dns_server": dns_server, "dns_record_type": dns_record_type,
        "dns_expected_value": dns_expected_value, "http_method": http_method,
        "auth_method": auth_method, "schedule_type": schedule_type,
        "cron_expression": cron_expression, "cron_timezone": cron_timezone,
        "mail_domain": mail_domain,
    }
    create_kwargs.update(kwargs)

    def create_fn(**c_kwargs):
        n = c_kwargs.pop("name", name)
        t = c_kwargs.pop("type")
        pid = c_kwargs.pop("project_id")
        return __salt__["systeam_monitoring.check_create"](n, t, pid, **c_kwargs)  # noqa: F821

    provided_secrets = {k: create_kwargs.get(k) for k in _CHECK_SECRET_FIELDS if create_kwargs.get(k) is not None}
    force = bool(force_secret_update and provided_secrets)

    return _generic_present(
        name, "Check",
        lambda: __salt__["systeam_monitoring.check_list"](project_id=project_id),  # noqa: F821
        create_fn,
        lambda cid, **u_kwargs: __salt__["systeam_monitoring.check_update"](cid, **u_kwargs),  # noqa: F821
        create_kwargs, _CHECK_COMPARE_FIELDS,
        force_update=force,
        force_fields=(provided_secrets if force else None),
    )


def check_absent(name, project_id=None):
    """Ensure a check does not exist."""
    return _generic_absent(
        name, "Check",
        lambda: __salt__["systeam_monitoring.check_list"](project_id=project_id),  # noqa: F821
        lambda cid: __salt__["systeam_monitoring.check_delete"](cid),  # noqa: F821
    )


# ---------------------------------------------------------------------------
# Notification Channel
# ---------------------------------------------------------------------------

_CHANNEL_SCALAR_FIELDS = ("name", "channel_type", "is_active")


def notification_channel_present(name, channel_type, config, is_active=True,
                                 organization_id=None, force_secret_update=False):
    """Ensure a notification channel exists (mask-aware config diffing for '******' secrets)."""
    existing = _find_by_name(__salt__["systeam_monitoring.notification_channel_list"](), name)  # noqa: F821

    if existing is None:
        if __opts__["test"]:  # noqa: F821
            return _result(name, None, f"Notification channel '{name}' would be created")
        result = __salt__["systeam_monitoring.notification_channel_create"](  # noqa: F821
            name, channel_type, config, organization_id, is_active=is_active)
        return _result(name, True, f"Notification channel '{name}' created", changes={"old": None, "new": result})

    desired = {"name": name, "channel_type": channel_type, "is_active": is_active}
    scalar_changed = _has_changes(existing, desired, _CHANNEL_SCALAR_FIELDS)
    cfg_changed = _config_differ(existing.get("config"), config)
    if not (scalar_changed or cfg_changed or bool(force_secret_update and config)):
        return _result(name, True, f"Notification channel '{name}' is up to date")

    if __opts__["test"]:  # noqa: F821
        return _result(name, None, f"Notification channel '{name}' would be updated")

    update_kwargs = _build_update_kwargs(existing, desired, _CHANNEL_SCALAR_FIELDS)
    update_kwargs["config"] = _merge_server_masked_secrets(existing.get("config"), config)
    result = __salt__["systeam_monitoring.notification_channel_update"](existing["id"], **update_kwargs)  # noqa: F821
    return _result(name, True, f"Notification channel '{name}' updated", changes={"old": existing, "new": result})


def notification_channel_absent(name):
    """Ensure a notification channel does not exist."""
    return _generic_absent(
        name, "Notification channel",
        lambda: __salt__["systeam_monitoring.notification_channel_list"](),  # noqa: F821
        lambda cid: __salt__["systeam_monitoring.notification_channel_delete"](cid),  # noqa: F821
    )


# ---------------------------------------------------------------------------
# Escalation Policy (nested steps)
# ---------------------------------------------------------------------------

def escalation_policy_present(name, organization_id, is_active=True, steps=None,
                              reminder_interval_minutes=None):
    """Ensure an escalation policy exists with the given configuration."""
    existing = _find_by_name(__salt__["systeam_monitoring.escalation_policy_list"](organization_id), name)  # noqa: F821

    if existing is None:
        if __opts__["test"]:  # noqa: F821
            return _result(name, None, f"Escalation policy '{name}' would be created")
        kwargs = {"name": name, "is_active": is_active}
        if steps is not None:
            kwargs["steps"] = steps
        if reminder_interval_minutes is not None:
            kwargs["reminder_interval_minutes"] = reminder_interval_minutes
        result = __salt__["systeam_monitoring.escalation_policy_create"](organization_id, **kwargs)  # noqa: F821
        return _result(name, True, f"Escalation policy '{name}' created", changes={"old": None, "new": result})

    desired = {"name": name, "is_active": is_active, "reminder_interval_minutes": reminder_interval_minutes}
    compare = ("name", "is_active", "reminder_interval_minutes")
    scalar_changed = _has_changes(existing, desired, compare)
    steps_changed = steps is not None and _lists_differ(existing.get("steps"), steps, "step_order")

    if not scalar_changed and not steps_changed:
        return _result(name, True, f"Escalation policy '{name}' is up to date")
    if __opts__["test"]:  # noqa: F821
        return _result(name, None, f"Escalation policy '{name}' would be updated")

    update_kwargs = _build_update_kwargs(existing, desired, compare)
    if steps_changed and steps is not None:
        update_kwargs["steps"] = steps
    result = __salt__["systeam_monitoring.escalation_policy_update"](  # noqa: F821
        organization_id, existing["id"], **update_kwargs)
    return _result(name, True, f"Escalation policy '{name}' updated", changes={"old": existing, "new": result})


def escalation_policy_absent(name, organization_id):
    """Ensure an escalation policy does not exist."""
    return _generic_absent(
        name, "Escalation policy",
        lambda: __salt__["systeam_monitoring.escalation_policy_list"](organization_id),  # noqa: F821
        lambda pid: __salt__["systeam_monitoring.escalation_policy_delete"](organization_id, pid),  # noqa: F821
    )


# ---------------------------------------------------------------------------
# Status Page
# ---------------------------------------------------------------------------

def _is_not_found_error(exc):
    is_nf = getattr(exc, "is_not_found", None)
    if callable(is_nf):
        return bool(is_nf())
    return getattr(exc, "status_code", None) == 404


def _lookup_status_page(name, organization_id=None, page_id=None):
    """Look up a status page by authoritative page_id (404 -> None, other errors re-raised) or by name."""
    if page_id is not None:
        try:
            return __salt__["systeam_monitoring.status_page_get"](page_id)  # noqa: F821
        except Exception as exc:
            if _is_not_found_error(exc):
                return None
            raise
    if organization_id is not None:
        items = __salt__["systeam_monitoring.status_page_list"](organization_id=organization_id)  # noqa: F821
    else:
        items = __salt__["systeam_monitoring.status_page_list"]()  # noqa: F821
    return _find_by_name(items, name)


def _resolve_status_page_check_ids(check_ids, check_names, organization_id=None):
    """Validate check_ids and resolve optional check_names into an ordered, deduplicated list of IDs.

    Returns ``(resolved_ids, unresolved_names, error_msg)``.
    """
    if check_ids is not None:
        if not isinstance(check_ids, (list, tuple)) or any(
            isinstance(cid, bool) or not isinstance(cid, int) for cid in check_ids
        ):
            return None, [], "check_ids must be a list of integer check IDs"
    if check_names is not None:
        if not isinstance(check_names, (list, tuple)) or any(
            not isinstance(cname, str) or not cname.strip() for cname in check_names
        ):
            return None, [], "check_names must be a list of non-empty check name strings"
    if check_ids is None and check_names is None:
        return None, [], None

    merged = []
    seen = set()
    for cid in (check_ids or ()):
        if cid not in seen:
            seen.add(cid)
            merged.append(cid)

    unresolved = []
    if check_names:
        page_size = 500
        offset = 0
        checks = []
        while True:
            list_kwargs = {"limit": page_size, "offset": offset}
            if organization_id is not None:
                list_kwargs["org_id"] = organization_id
            page = __salt__["systeam_monitoring.check_list"](**list_kwargs) or []  # noqa: F821
            checks.extend(page)
            if len(page) < page_size:
                break
            offset += page_size

        if organization_id is not None:
            checks = [
                c for c in checks
                if c.get("organization_id") is None or c.get("organization_id") == organization_id
            ]

        for cname in check_names:
            matches = [c for c in checks if c.get("name") == cname]
            if len(matches) > 1:
                matched_ids = sorted(c["id"] for c in matches if "id" in c)
                hint = (
                    "specify organization_id or check_ids instead"
                    if organization_id is None
                    else "specify check_ids instead"
                )
                return None, [], f"Ambiguous check name '{cname}': matched check IDs {matched_ids}; {hint}"
            if not matches:
                unresolved.append(cname)
                continue
            cid = matches[0]["id"]
            if cid not in seen:
                seen.add(cid)
                merged.append(cid)

    return merged, unresolved, None


def status_page_present(name, slug, check_ids=None, organization_id=None, description=None,
                        is_public=True, custom_domain=None, logo_url=None,
                        accent_color=None, theme=None, show_inbound_incidents=None,
                        inbound_min_severity=None, is_active=True, page_id=None,
                        check_names=None):
    """Ensure a status page exists with the given configuration.

    Pass ``page_id`` to move/rename authoritatively, and ``check_ids`` and/or
    ``check_names`` to attach checks by ID or exact name.
    """
    resolved_check_ids, unresolved_names, resolve_err = _resolve_status_page_check_ids(
        check_ids, check_names, organization_id=organization_id,
    )
    if resolve_err:
        return _result(name, False, resolve_err)

    existing = _lookup_status_page(name, organization_id=organization_id, page_id=page_id)
    if unresolved_names:
        missing_str = ", ".join(unresolved_names)
        if __opts__["test"]:  # noqa: F821
            action = "created" if existing is None else "updated"
            return _result(
                name,
                None,
                f"Status page '{name}' would be {action} (unresolved check names in test mode: {missing_str})",
            )
        return _result(name, False, f"Check name(s) not found: {missing_str}")

    desired = {
        "name": name, "slug": slug, "check_ids": resolved_check_ids, "organization_id": organization_id,
        "description": description, "is_public": is_public, "custom_domain": custom_domain,
        "logo_url": logo_url, "accent_color": accent_color, "theme": theme,
        "show_inbound_incidents": show_inbound_incidents,
        "inbound_min_severity": inbound_min_severity, "is_active": is_active,
    }

    if existing is None:
        if __opts__["test"]:  # noqa: F821
            return _result(name, None, f"Status page '{name}' would be created")
        create_args = {k: v for k, v in desired.items() if k not in ("name", "slug")}
        result = __salt__["systeam_monitoring.status_page_create"](name, slug, **create_args)  # noqa: F821
        return _result(name, True, f"Status page '{name}' created", changes={"old": None, "new": result})

    if not _has_changes(existing, desired, _STATUS_PAGE_COMPARE_FIELDS):
        return _result(name, True, f"Status page '{name}' is up to date")
    if __opts__["test"]:  # noqa: F821
        return _result(name, None, f"Status page '{name}' would be updated")

    update_kwargs = _build_update_kwargs(existing, desired, _STATUS_PAGE_COMPARE_FIELDS)
    if organization_id is not None:
        update_kwargs["organization_id"] = organization_id
    result = __salt__["systeam_monitoring.status_page_update"](existing["id"], **update_kwargs)  # noqa: F821
    return _result(name, True, f"Status page '{name}' updated", changes={"old": existing, "new": result})


def status_page_absent(name, organization_id=None, page_id=None):
    """Ensure a status page does not exist (pass page_id for authoritative ID deletion)."""
    existing = _lookup_status_page(name, organization_id=organization_id, page_id=page_id)
    if existing is None:
        return _result(name, True, f"Status page '{name}' is already absent")
    if __opts__["test"]:  # noqa: F821
        return _result(name, None, f"Status page '{name}' would be deleted")
    __salt__["systeam_monitoring.status_page_delete"](existing["id"])  # noqa: F821
    return _result(name, True, f"Status page '{name}' deleted", changes={"old": existing, "new": None})


# ---------------------------------------------------------------------------
# Maintenance Window
# ---------------------------------------------------------------------------

def maintenance_window_present(name, start_time, end_time, timezone="UTC",
                               description=None, organization_id=None,
                               check_ids=None, project_ids=None,
                               is_recurring=False, recurrence_pattern=None,
                               is_active=True, show_on_status_page=None,
                               notify_before_minutes=None):
    """Ensure a maintenance window exists with the given configuration."""
    create_kwargs = {
        "start_time": start_time, "end_time": end_time, "timezone": timezone,
        "description": description, "organization_id": organization_id,
        "check_ids": check_ids, "project_ids": project_ids,
        "is_recurring": is_recurring, "recurrence_pattern": recurrence_pattern,
        "is_active": is_active, "show_on_status_page": show_on_status_page,
        "notify_before_minutes": notify_before_minutes,
    }

    def create_fn(**kwargs):
        n = kwargs.pop("name", name)
        st = kwargs.pop("start_time")
        et = kwargs.pop("end_time")
        return __salt__["systeam_monitoring.maintenance_window_create"](n, st, et, **kwargs)  # noqa: F821

    return _generic_present(
        name, "Maintenance window",
        lambda: __salt__["systeam_monitoring.maintenance_window_list"](),  # noqa: F821
        create_fn,
        lambda wid, **kwargs: __salt__["systeam_monitoring.maintenance_window_update"](wid, **kwargs),  # noqa: F821
        create_kwargs, _MAINTENANCE_COMPARE_FIELDS,
    )


def maintenance_window_absent(name):
    """Ensure a maintenance window does not exist."""
    return _generic_absent(
        name, "Maintenance window",
        lambda: __salt__["systeam_monitoring.maintenance_window_list"](),  # noqa: F821
        lambda wid: __salt__["systeam_monitoring.maintenance_window_delete"](wid),  # noqa: F821
    )


# ---------------------------------------------------------------------------
# On-Call Schedule
# ---------------------------------------------------------------------------

def oncall_schedule_present(name, organization_id, timezone="UTC", rotation_type="WEEKLY",
                            is_active=True, participants=None, rotation_start=None,
                            rotation_end=None, rotation_length=None, rotation_unit=None):
    """Ensure an on-call schedule exists with the given configuration."""
    existing = _find_by_name(__salt__["systeam_monitoring.oncall_schedule_list"](organization_id), name)  # noqa: F821

    if existing is None:
        if __opts__["test"]:  # noqa: F821
            return _result(name, None, f"On-call schedule '{name}' would be created")
        kwargs = {"name": name, "rotation_type": rotation_type, "timezone": timezone, "is_active": is_active}
        for k, v in (
            ("participants", participants), ("rotation_start", rotation_start),
            ("rotation_end", rotation_end), ("rotation_length", rotation_length),
            ("rotation_unit", rotation_unit),
        ):
            if v is not None:
                kwargs[k] = v
        result = __salt__["systeam_monitoring.oncall_schedule_create"](organization_id, **kwargs)  # noqa: F821
        return _result(name, True, f"On-call schedule '{name}' created", changes={"old": None, "new": result})

    desired = {
        "name": name, "timezone": timezone, "rotation_type": rotation_type,
        "rotation_start": rotation_start, "rotation_end": rotation_end,
        "rotation_length": rotation_length, "rotation_unit": rotation_unit,
        "is_active": is_active,
    }
    scalar_changed = _has_changes(existing, desired, _ONCALL_SCALAR_FIELDS)
    participants_changed = participants is not None and _lists_differ(existing.get("participants"), participants, "position")

    if not scalar_changed and not participants_changed:
        return _result(name, True, f"On-call schedule '{name}' is up to date")
    if __opts__["test"]:  # noqa: F821
        return _result(name, None, f"On-call schedule '{name}' would be updated")

    update_kwargs = _build_update_kwargs(existing, desired, _ONCALL_SCALAR_FIELDS)
    if participants_changed and participants is not None:
        update_kwargs["participants"] = participants
    result = __salt__["systeam_monitoring.oncall_schedule_update"](  # noqa: F821
        organization_id, existing["id"], **update_kwargs)
    return _result(name, True, f"On-call schedule '{name}' updated", changes={"old": existing, "new": result})


def oncall_schedule_absent(name, organization_id):
    """Ensure an on-call schedule does not exist."""
    return _generic_absent(
        name, "On-call schedule",
        lambda: __salt__["systeam_monitoring.oncall_schedule_list"](organization_id),  # noqa: F821
        lambda sid: __salt__["systeam_monitoring.oncall_schedule_delete"](organization_id, sid),  # noqa: F821
    )


# ---------------------------------------------------------------------------
# Check SLO (singleton per check)
# ---------------------------------------------------------------------------

def check_slo_present(name, check_id, sli_type="availability", target_percentage=99.9,
                      window_days=30, latency_threshold_ms=None, is_active=True,
                      notify_on_budget_warn=False, budget_warn_pct=None,
                      notify_on_budget_exhausted=False, burn_rate_alert_enabled=False,
                      burn_rate_threshold=None, burn_rate_window_minutes=None):
    """Ensure an SLO exists for the given check."""
    existing = None
    try:
        existing = __salt__["systeam_monitoring.check_slo_get"](check_id)  # noqa: F821
    except Exception:
        pass

    desired = {
        "sli_type": sli_type, "target_percentage": target_percentage, "window_days": window_days,
        "latency_threshold_ms": latency_threshold_ms, "is_active": is_active,
        "notify_on_budget_warn": notify_on_budget_warn, "budget_warn_pct": budget_warn_pct,
        "notify_on_budget_exhausted": notify_on_budget_exhausted,
        "burn_rate_alert_enabled": burn_rate_alert_enabled,
        "burn_rate_threshold": burn_rate_threshold,
        "burn_rate_window_minutes": burn_rate_window_minutes,
    }

    if existing is None:
        if __opts__["test"]:  # noqa: F821
            return _result(name, None, f"Check SLO for check {check_id} would be created")
        result = __salt__["systeam_monitoring.check_slo_create"](  # noqa: F821
            check_id, **{k: v for k, v in desired.items() if v is not None})
        return _result(name, True, f"Check SLO for check {check_id} created", changes={"old": None, "new": result})

    if not _has_changes(existing, desired, _SLO_COMPARE_FIELDS):
        return _result(name, True, f"Check SLO for check {check_id} is up to date")
    if __opts__["test"]:  # noqa: F821
        return _result(name, None, f"Check SLO for check {check_id} would be updated")

    result = __salt__["systeam_monitoring.check_slo_update"](  # noqa: F821
        check_id, **_build_update_kwargs(existing, desired, _SLO_COMPARE_FIELDS))
    return _result(name, True, f"Check SLO for check {check_id} updated", changes={"old": existing, "new": result})


def check_slo_absent(name, check_id):
    """Ensure the SLO for a check does not exist."""
    existing = None
    try:
        existing = __salt__["systeam_monitoring.check_slo_get"](check_id)  # noqa: F821
    except Exception:
        pass
    if existing is None:
        return _result(name, True, f"Check SLO for check {check_id} is already absent")
    if __opts__["test"]:  # noqa: F821
        return _result(name, None, f"Check SLO for check {check_id} would be deleted")
    __salt__["systeam_monitoring.check_slo_delete"](check_id)  # noqa: F821
    return _result(name, True, f"Check SLO for check {check_id} deleted", changes={"old": existing, "new": None})


# ---------------------------------------------------------------------------
# Team
# ---------------------------------------------------------------------------

def team_present(name, organization_id, slug=None, description=None):
    """Ensure a team exists (name/description updatable; slug immutable)."""
    def create_fn(**kwargs):
        org_id = kwargs.pop("organization_id")
        return __salt__["systeam_monitoring.team_create"](org_id, **kwargs)  # noqa: F821

    return _generic_present(
        name, "Team",
        lambda: __salt__["systeam_monitoring.team_list"](organization_id),  # noqa: F821
        create_fn,
        lambda tid, **kwargs: __salt__["systeam_monitoring.team_update"](organization_id, tid, **kwargs),  # noqa: F821
        {"organization_id": organization_id, "slug": slug, "description": description},
        ("name", "description"),
    )


def team_absent(name, organization_id):
    """Ensure a team does not exist."""
    return _generic_absent(
        name, "Team",
        lambda: __salt__["systeam_monitoring.team_list"](organization_id),  # noqa: F821
        lambda tid: __salt__["systeam_monitoring.team_delete"](organization_id, tid),  # noqa: F821
    )


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------

def service_present(name, organization_id, description=None, repo_url=None, docs_url=None,
                    owner_team_id=None, escalation_policy_id=None, tier="P3",
                    notification_channel_ids=None, slack_channel=None,
                    metadata_json=None, is_active=None):
    """Ensure a service exists with the given configuration."""
    existing = _find_by_name(__salt__["systeam_monitoring.service_list"](organization_id), name)  # noqa: F821
    desired = {
        "name": name, "description": description, "repo_url": repo_url, "docs_url": docs_url,
        "owner_team_id": owner_team_id, "escalation_policy_id": escalation_policy_id,
        "tier": tier, "notification_channel_ids": notification_channel_ids,
        "slack_channel": slack_channel, "metadata_json": metadata_json, "is_active": is_active,
    }

    if existing is None:
        if __opts__["test"]:  # noqa: F821
            return _result(name, None, f"Service '{name}' would be created")
        create_args = {k: v for k, v in desired.items() if k != "name" and v is not None}
        result = __salt__["systeam_monitoring.service_create"](organization_id, name, **create_args)  # noqa: F821
        return _result(name, True, f"Service '{name}' created", changes={"old": None, "new": result})

    scalar_changed = _has_changes(existing, desired, _SERVICE_COMPARE_FIELDS)
    channels_changed = _service_channels_differ(existing, notification_channel_ids)
    if not scalar_changed and not channels_changed:
        return _result(name, True, f"Service '{name}' is up to date")
    if __opts__["test"]:  # noqa: F821
        return _result(name, None, f"Service '{name}' would be updated")

    update_kwargs = _build_update_kwargs(existing, desired, _SERVICE_COMPARE_FIELDS)
    if notification_channel_ids is not None:
        update_kwargs["notification_channel_ids"] = notification_channel_ids
    result = __salt__["systeam_monitoring.service_update"](organization_id, existing["id"], **update_kwargs)  # noqa: F821
    return _result(name, True, f"Service '{name}' updated", changes={"old": existing, "new": result})


def service_absent(name, organization_id):
    """Ensure a service does not exist."""
    return _generic_absent(
        name, "Service",
        lambda: __salt__["systeam_monitoring.service_list"](organization_id),  # noqa: F821
        lambda sid: __salt__["systeam_monitoring.service_delete"](organization_id, sid),  # noqa: F821
    )


# ---------------------------------------------------------------------------
# Integration key (alert_timeout_seconds updatable in place via PATCH)
# ---------------------------------------------------------------------------

def _active_keys(org_id):
    keys = __salt__["systeam_monitoring.integration_key_list"](org_id)  # noqa: F821
    return [k for k in (keys or []) if k.get("is_active", True)]


def integration_key_present(name, organization_id, escalation_policy_id=None,
                            grouping_type=None, grouping_window_seconds=None,
                            alert_timeout_seconds=None):
    """Ensure an active integration key exists; updates alert_timeout_seconds in place via PATCH."""
    existing = _find_by_name(_active_keys(organization_id), name)
    if existing is not None:
        if alert_timeout_seconds is not None and existing.get("alert_timeout_seconds") != alert_timeout_seconds:
            if __opts__["test"]:  # noqa: F821
                return _result(name, None, f"Integration key '{name}' would be updated")
            result = __salt__["systeam_monitoring.integration_key_update"](  # noqa: F821
                organization_id, existing["id"], alert_timeout_seconds)
            return _result(name, True, f"Integration key '{name}' updated", changes={"old": existing, "new": result})
        return _result(name, True, f"Integration key '{name}' is up to date")

    if escalation_policy_id is None:
        return _result(name, False, "escalation_policy_id is required when creating a new integration key")
    if __opts__["test"]:  # noqa: F821
        return _result(name, None, f"Integration key '{name}' would be created")
    create_kwargs = {"grouping_type": grouping_type, "grouping_window_seconds": grouping_window_seconds}
    if alert_timeout_seconds is not None:
        create_kwargs["alert_timeout_seconds"] = alert_timeout_seconds
    result = __salt__["systeam_monitoring.integration_key_create"](  # noqa: F821
        organization_id, name, escalation_policy_id, **create_kwargs)
    return _result(name, True, f"Integration key '{name}' created", changes={"old": None, "new": result})


def integration_key_absent(name, organization_id):
    """Revoke the active integration key with this name."""
    existing = _find_by_name(_active_keys(organization_id), name)
    if existing is None:
        return _result(name, True, f"Integration key '{name}' is already absent")
    if __opts__["test"]:  # noqa: F821
        return _result(name, None, f"Integration key '{name}' would be revoked")
    __salt__["systeam_monitoring.integration_key_delete"](organization_id, existing["id"])  # noqa: F821
    return _result(name, True, f"Integration key '{name}' revoked", changes={"old": existing, "new": None})


# ---------------------------------------------------------------------------
# Lifecycle watch (upsert by natural key)
# ---------------------------------------------------------------------------

def lifecycle_watch_present(name, organization_id, vendor=None, resource_type="ai_model",
                            platform=None, resource_id=None, notify_on_new=True, notify_90d=True,
                            notify_30d=True, notify_7d=True, channel_ids=None):
    """Ensure a lifecycle watch exists (upsert by vendor+resource_type+platform+resource_id)."""
    vendor = vendor or name
    watches = __salt__["systeam_monitoring.lifecycle_watch_list"](organization_id)  # noqa: F821
    dkey = (vendor, resource_type, platform, resource_id)
    existing = next(
        (w for w in (watches or [])
         if (w.get("vendor"), w.get("resource_type"), w.get("platform"), w.get("resource_id")) == dkey),
        None,
    )
    desired = {"notify_on_new": notify_on_new, "notify_90d": notify_90d,
               "notify_30d": notify_30d, "notify_7d": notify_7d}
    compare = ("notify_on_new", "notify_90d", "notify_30d", "notify_7d")

    if existing is not None and not _has_changes(existing, desired, compare):
        return _result(name, True, f"Lifecycle watch '{name}' is up to date")
    if __opts__["test"]:  # noqa: F821
        return _result(name, None, f"Lifecycle watch '{name}' would be upserted")
    result = __salt__["systeam_monitoring.lifecycle_watch_upsert"](  # noqa: F821
        organization_id, vendor, resource_type=resource_type, platform=platform, resource_id=resource_id,
        notify_on_new=notify_on_new, notify_90d=notify_90d, notify_30d=notify_30d, notify_7d=notify_7d,
        channel_ids=channel_ids)
    return _result(name, True, f"Lifecycle watch '{name}' upserted", changes={"old": existing, "new": result})


def lifecycle_watch_absent(name, organization_id, vendor=None, resource_type="ai_model",
                           platform=None, resource_id=None):
    """Ensure a lifecycle watch does not exist."""
    vendor = vendor or name
    watches = __salt__["systeam_monitoring.lifecycle_watch_list"](organization_id)  # noqa: F821
    dkey = (vendor, resource_type, platform, resource_id)
    existing = next(
        (w for w in (watches or [])
         if (w.get("vendor"), w.get("resource_type"), w.get("platform"), w.get("resource_id")) == dkey),
        None,
    )
    if existing is None:
        return _result(name, True, f"Lifecycle watch '{name}' is already absent")
    if __opts__["test"]:  # noqa: F821
        return _result(name, None, f"Lifecycle watch '{name}' would be deleted")
    __salt__["systeam_monitoring.lifecycle_watch_delete"](organization_id, existing["id"])  # noqa: F821
    return _result(name, True, f"Lifecycle watch '{name}' deleted", changes={"old": existing, "new": None})


# ---------------------------------------------------------------------------
# Contact method (user-scoped; value masked in listings)
# ---------------------------------------------------------------------------

def _find_contact_method(kind, value, label):
    methods = __salt__["systeam_monitoring.contact_method_list"]()  # noqa: F821
    for m in (methods or []):
        if m.get("kind") != kind:
            continue
        if label and m.get("label") == label:
            return m
        stored = m.get("value") or ""
        if value and kind == "email" and "@" in stored and "@" in value \
                and stored[0] == value[0] and stored.split("@", 1)[1] == value.split("@", 1)[1]:
            return m
        if value and stored == value:
            return m
    return None


def contact_method_present(name, kind, value=None, label=None, enabled=True):
    """Ensure a contact method exists (label/enabled updatable). 'name' is display only."""
    label = label if label is not None else name
    existing = _find_contact_method(kind, value, label)
    desired = {"label": label, "enabled": enabled}

    if existing is not None:
        if not _has_changes(existing, desired, ("label", "enabled")):
            return _result(name, True, f"Contact method '{name}' is up to date")
        if __opts__["test"]:  # noqa: F821
            return _result(name, None, f"Contact method '{name}' would be updated")
        result = __salt__["systeam_monitoring.contact_method_update"](existing["id"], label=label, enabled=enabled)  # noqa: F821
        return _result(name, True, f"Contact method '{name}' updated", changes={"old": existing, "new": result})

    if __opts__["test"]:  # noqa: F821
        return _result(name, None, f"Contact method '{name}' would be created")
    try:
        result = __salt__["systeam_monitoring.contact_method_create"](kind, value=value, label=label)  # noqa: F821
    except Exception as exc:
        if "409" in str(exc) or "already exists" in str(exc):
            return _result(name, True, f"Contact method '{name}' already exists")
        raise
    return _result(name, True, f"Contact method '{name}' created", changes={"old": None, "new": result})


def contact_method_absent(name, kind, value=None, label=None):
    """Ensure a contact method does not exist."""
    label = label if label is not None else name
    existing = _find_contact_method(kind, value, label)
    if existing is None:
        return _result(name, True, f"Contact method '{name}' is already absent")
    if __opts__["test"]:  # noqa: F821
        return _result(name, None, f"Contact method '{name}' would be deleted")
    __salt__["systeam_monitoring.contact_method_delete"](existing["id"])  # noqa: F821
    return _result(name, True, f"Contact method '{name}' deleted", changes={"old": existing, "new": None})


# ---------------------------------------------------------------------------
# Playbook (multi-stage)
# ---------------------------------------------------------------------------

def playbook_present(name, organization_id, trigger_type, description=None, trigger_conditions=None,
                     service_id=None, suppress_default_notifications=False, is_active=None, steps=None):
    """Ensure a multi-stage playbook exists with the given trigger and steps."""
    existing = _find_by_name(__salt__["systeam_monitoring.playbook_list"](organization_id), name)  # noqa: F821
    desired = {
        "name": name, "description": description, "trigger_type": trigger_type,
        "service_id": service_id, "suppress_default_notifications": suppress_default_notifications,
        "is_active": is_active,
    }
    scalar = ("name", "description", "trigger_type", "service_id", "suppress_default_notifications", "is_active")

    def steps_differ(cur):
        if steps is None:
            return False
        return [_normalize_pb_step(s) for s in (cur or [])] != [_normalize_pb_step(s) for s in steps]

    def conds_differ(cur):
        if trigger_conditions is None:
            return False
        return (cur or {}) != (trigger_conditions or {})

    create_args = {
        "description": description, "trigger_conditions": trigger_conditions,
        "service_id": service_id, "suppress_default_notifications": suppress_default_notifications,
        "steps": steps,
    }
    if is_active is not None:
        create_args["is_active"] = is_active

    if existing is None:
        if __opts__["test"]:  # noqa: F821
            return _result(name, None, f"Playbook '{name}' would be created")
        result = __salt__["systeam_monitoring.playbook_create"](organization_id, name, trigger_type, **create_args)  # noqa: F821
        return _result(name, True, f"Playbook '{name}' created", changes={"old": None, "new": result})

    drift = (_has_changes(existing, desired, scalar)
             or steps_differ(existing.get("steps"))
             or conds_differ(existing.get("trigger_conditions")))
    if not drift:
        return _result(name, True, f"Playbook '{name}' is up to date")
    if __opts__["test"]:  # noqa: F821
        return _result(name, None, f"Playbook '{name}' would be updated")
    result = __salt__["systeam_monitoring.playbook_update"](  # noqa: F821
        organization_id, existing["id"], trigger_type=trigger_type, **create_args)
    return _result(name, True, f"Playbook '{name}' updated", changes={"old": existing, "new": result})


def playbook_absent(name, organization_id):
    """Ensure a playbook does not exist."""
    return _generic_absent(
        name, "Playbook",
        lambda: __salt__["systeam_monitoring.playbook_list"](organization_id),  # noqa: F821
        lambda pid: __salt__["systeam_monitoring.playbook_delete"](organization_id, pid),  # noqa: F821
    )
