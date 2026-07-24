"""
SysTeam Monitoring state module for SaltStack.

Provides idempotent present/absent states for all SysTeam Healthchecks resources.
Calls execution module functions via ``__salt__["systeam_monitoring.*"]``.
"""


__virtualname__ = "systeam_monitoring"


def __virtual__():
    return __virtualname__


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _result(name, result, comment, changes=None):
    return {"name": name, "result": result, "comment": comment, "changes": changes or {}}


def _normalize_list_of_dicts(items, sort_key):
    """Strip None values from each dict and sort by *sort_key*."""
    cleaned = []
    for item in (items or []):
        cleaned.append({k: v for k, v in item.items() if v is not None})
    return sorted(cleaned, key=lambda x: x.get(sort_key, 0))


def _lists_differ(current, desired, sort_key):
    """Return True if two lists of dicts differ after normalization."""
    if current is None and desired is None:
        return False
    if current is None or desired is None:
        return True
    return _normalize_list_of_dicts(current, sort_key) != _normalize_list_of_dicts(desired, sort_key)


def _find_by_name(items, name):
    """Find first item with matching name in a list."""
    if not items:
        return None
    for item in items:
        if item.get("name") == name:
            return item
    return None


def _has_changes(current, desired, fields):
    """Return True if current resource differs from desired on any field."""
    for field in fields:
        if field not in desired:
            continue
        desired_val = desired[field]
        if desired_val is None:
            continue
        if current.get(field) != desired_val:
            return True
    return False


def _build_update_kwargs(current, desired, fields):
    """Build kwargs dict with only changed fields."""
    kwargs = {}
    for field in fields:
        if field not in desired:
            continue
        desired_val = desired[field]
        if desired_val is None:
            continue
        if current.get(field) != desired_val:
            kwargs[field] = desired_val
    return kwargs


# ---------------------------------------------------------------------------
# Generic present/absent
# ---------------------------------------------------------------------------

def _generic_present(name, resource_type, list_fn, create_fn, update_fn,
                     create_kwargs, compare_fields, id_field="id",
                     force_update=False, force_fields=None):
    """
    Idempotent create-or-update for a named resource.

    :param name: Resource name (used for lookup and display).
    :param resource_type: Human-readable type name for comments.
    :param list_fn: Callable returning list of existing resources.
    :param create_fn: Callable(name=, **kwargs) to create resource.
    :param update_fn: Callable(resource_id, **kwargs) to update resource.
    :param create_kwargs: Dict of all desired field values (excluding name).
    :param compare_fields: Tuple of field names to compare for drift.
    :param id_field: Key to extract resource ID from existing item.
    :param force_update: Run an update even when no compared field drifted.
        Used to push write-only fields the API never returns (e.g. rotated
        secrets), which are therefore invisible to drift detection.
    :param force_fields: Dict of field->value to always include in the update
        payload when forcing (e.g. the rotated secrets). None values skipped.
    """
    existing_items = list_fn()
    existing = _find_by_name(existing_items, name)

    desired = dict(create_kwargs)
    desired["name"] = name

    if existing is None:
        # Create
        if __opts__["test"]:  # noqa: F821
            return _result(name, None, f"{resource_type} '{name}' would be created")
        result = create_fn(**desired)
        return _result(name, True, f"{resource_type} '{name}' created",
                       changes={"old": None, "new": result})

    # Check for drift
    if not _has_changes(existing, desired, compare_fields) and not force_update:
        return _result(name, True, f"{resource_type} '{name}' is up to date")

    # Update
    if __opts__["test"]:  # noqa: F821
        return _result(name, None, f"{resource_type} '{name}' would be updated")

    update_kwargs = _build_update_kwargs(existing, desired, compare_fields)
    if force_fields:
        for fkey, fval in force_fields.items():
            if fval is not None:
                update_kwargs[fkey] = fval
    resource_id = existing[id_field]
    result = update_fn(resource_id, **update_kwargs)
    return _result(name, True, f"{resource_type} '{name}' updated",
                   changes={"old": existing, "new": result})


def _generic_absent(name, resource_type, list_fn, delete_fn, id_field="id"):
    """
    Idempotent delete for a named resource.

    :param name: Resource name to look up.
    :param resource_type: Human-readable type name for comments.
    :param list_fn: Callable returning list of existing resources.
    :param delete_fn: Callable(resource_id) to delete resource.
    :param id_field: Key to extract resource ID.
    """
    existing_items = list_fn()
    existing = _find_by_name(existing_items, name)

    if existing is None:
        return _result(name, True, f"{resource_type} '{name}' is already absent")

    if __opts__["test"]:  # noqa: F821
        return _result(name, None, f"{resource_type} '{name}' would be deleted")

    resource_id = existing[id_field]
    delete_fn(resource_id)
    return _result(name, True, f"{resource_type} '{name}' deleted",
                   changes={"old": existing, "new": None})


# ---------------------------------------------------------------------------
# Project
# ---------------------------------------------------------------------------

def project_present(name, organization_id, description=None, access_control_enabled=False):
    """
    Ensure a project exists with the given configuration.

    :param name: Project name.
    :param organization_id: ID of the organization that owns the project.
    :param description: Optional project description.
    :param access_control_enabled: Whether access control is enabled.
    """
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

    return _generic_present(name, "Project", list_fn, create_fn, update_fn,
                            create_kwargs, compare_fields)


def project_absent(name, organization_id):
    """
    Ensure a project does not exist.

    :param name: Project name.
    :param organization_id: ID of the organization.
    """
    def list_fn():
        return __salt__["systeam_monitoring.project_list"](organization_id)  # noqa: F821

    def delete_fn(project_id):
        return __salt__["systeam_monitoring.project_delete"](organization_id, project_id)  # noqa: F821

    return _generic_absent(name, "Project", list_fn, delete_fn)


# ---------------------------------------------------------------------------
# Check
# ---------------------------------------------------------------------------

# Write-only secrets (auth_password/auth_bearer_token/ftp_password/db_password/
# api_scenario_secrets) are intentionally NOT compared — the API never returns
# them, so comparing would force perpetual drift. They are still sent on create.
_CHECK_SECRET_FIELDS = (
    "auth_password", "auth_bearer_token", "ftp_password", "db_password",
    "api_scenario_secrets",
)
_CHECK_COMPARE_FIELDS = (
    "name", "type", "project_id", "description", "is_active", "interval",
    "grace_period", "timeout", "url", "host", "port", "ping_count",
    "ssl_verify", "alert_after_failures", "geo_monitoring_enabled",
    "assigned_agent_id", "assigned_agent_ids", "check_source_critical",
    "escalation_policy_id", "traceroute_on_timeout", "runbook_url",
    "dns_server", "dns_record_type", "dns_expected_value",
    "schedule_type", "cron_expression", "cron_timezone",
    "http_method", "expected_status_codes", "auth_method", "auth_username",
    "http_headers", "http_body", "http_body_type", "http_follow_redirects",
    "content_match_enabled", "content_match_text", "content_match_type",
    "content_match_case_sensitive", "http_form_login_enabled",
    "http_form_login_url", "http_form_login_data",
    "http_form_login_success_text", "http_form_check_after_login_url",
    "response_assertions",
    "dns_soa_alert_on_change", "dns_expected_ips", "dns_hijack_alert_enabled",
    "dns_hijack_alert_channel_ids", "dns_txt_monitoring_enabled",
    "dns_dkim_selector", "dns_multi_record_enabled", "dns_records_config",
    "ftp_username", "ftp_protocol", "ftp_path", "ftp_passive",
    "db_type", "db_host", "db_port", "db_name", "db_username",
    "db_ssl_enabled", "db_query", "db_expected_result",
    "mail_domain", "mail_smtp_enabled", "mail_smtp_port", "mail_smtp_starttls",
    "mail_smtp_open_relay", "mail_imap_enabled", "mail_imap_port",
    "mail_imap_ssl", "mail_pop3_enabled", "mail_pop3_port", "mail_pop3_ssl",
    "mail_check_spf", "mail_check_dkim", "mail_dkim_selectors",
    "mail_check_dmarc", "mail_check_ptr", "mail_check_blacklist",
    "mail_blacklist_servers",
    "api_scenario_steps", "oidc_config",
)


def check_present(name, type, project_id, description=None, is_active=True,
                  interval=60, grace_period=60, timeout=10, url=None, host=None,
                  port=None, ping_count=3, ssl_verify=True, alert_after_failures=1,
                  geo_monitoring_enabled=False, assigned_agent_id=None,
                  escalation_policy_id=None, traceroute_on_timeout=True,
                  dns_server=None, dns_record_type=None, dns_expected_value=None,
                  http_method=None, auth_method=None, schedule_type=None,
                  cron_expression=None, cron_timezone=None, mail_domain=None,
                  force_secret_update=False, **kwargs):
    """
    Ensure a check exists with the given configuration.

    :param name: Check name.
    :param type: Check type (http, ping, dns, tcp, heartbeat, mail).
    :param project_id: ID of the project the check belongs to.
    :param description: Optional check description.
    :param is_active: Whether the check is active.
    :param interval: Check interval in seconds.
    :param grace_period: Grace period in seconds.
    :param timeout: Timeout in seconds.
    :param url: URL to check (for http checks).
    :param host: Hostname to check (for ping/dns/tcp checks).
    :param port: Port number (for tcp checks).
    :param ping_count: Number of pings (for ping checks).
    :param ssl_verify: Whether to verify SSL certificates.
    :param alert_after_failures: Number of failures before alerting.
    :param geo_monitoring_enabled: Whether geo monitoring is enabled.
    :param assigned_agent_id: ID of the assigned agent.
    :param escalation_policy_id: ID of the escalation policy.
    :param traceroute_on_timeout: Whether to run traceroute on timeout.
    :param dns_server: DNS server to use (for dns checks).
    :param dns_record_type: DNS record type (for dns checks).
    :param dns_expected_value: Expected DNS value (for dns checks).
    :param http_method: HTTP method (for http checks).
    :param auth_method: Authentication method.
    :param schedule_type: Schedule type (interval or cron).
    :param cron_expression: Cron expression (for cron schedule).
    :param cron_timezone: Timezone for cron schedule.
    :param mail_domain: Mail domain (for mail checks).
    :param force_secret_update: Re-send write-only secrets (passwords, tokens,
        api_scenario_secrets) on update even when no compared field changed.
        The API never returns secrets, so secret-only rotation is otherwise a
        no-op; with this enabled and a secret set, the state always reports a
        change.
    :param kwargs: Any other check field from the API contract (database,
        api_scenario, oidc, full mail/DNS/HTTP/FTP fields, write-only secrets,
        list/JSON fields). See ``docs/integrations/CHECK_CONTRACT.md``.
    """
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

    def list_fn():
        return __salt__["systeam_monitoring.check_list"](project_id=project_id)  # noqa: F821

    def create_fn(**kwargs):
        n = kwargs.pop("name", name)
        t = kwargs.pop("type")
        pid = kwargs.pop("project_id")
        return __salt__["systeam_monitoring.check_create"](n, t, pid, **kwargs)  # noqa: F821

    def update_fn(check_id, **kwargs):
        return __salt__["systeam_monitoring.check_update"](check_id, **kwargs)  # noqa: F821

    # Secrets are never returned by the API and so are invisible to drift
    # detection — force_secret_update lets a rotated credential be pushed.
    provided_secrets = {
        k: create_kwargs.get(k) for k in _CHECK_SECRET_FIELDS
        if create_kwargs.get(k) is not None
    }
    force = bool(force_secret_update and provided_secrets)

    return _generic_present(name, "Check", list_fn, create_fn, update_fn,
                            create_kwargs, _CHECK_COMPARE_FIELDS,
                            force_update=force,
                            force_fields=(provided_secrets if force else None))


def check_absent(name, project_id=None):
    """
    Ensure a check does not exist.

    :param name: Check name.
    :param project_id: Optional project ID to scope the search.
    """
    def list_fn():
        return __salt__["systeam_monitoring.check_list"](project_id=project_id)  # noqa: F821

    def delete_fn(check_id):
        return __salt__["systeam_monitoring.check_delete"](check_id)  # noqa: F821

    return _generic_absent(name, "Check", list_fn, delete_fn)


# ---------------------------------------------------------------------------
# Notification Channel
# ---------------------------------------------------------------------------

_CHANNEL_COMPARE_FIELDS = ("name", "channel_type", "config", "is_active")


def notification_channel_present(name, channel_type, config, is_active=True,
                                 organization_id=None):
    """
    Ensure a notification channel exists with the given configuration.

    :param name: Channel name.
    :param channel_type: Type of channel (email, slack, discord, etc.).
    :param config: Channel configuration dict.
    :param is_active: Whether the channel is active.
    :param organization_id: ID of the organization.
    """
    create_kwargs = {
        "channel_type": channel_type,
        "config": config,
        "is_active": is_active,
        "organization_id": organization_id,
    }

    def list_fn():
        return __salt__["systeam_monitoring.notification_channel_list"]()  # noqa: F821

    def create_fn(**kwargs):
        n = kwargs.pop("name", name)
        ct = kwargs.pop("channel_type")
        cfg = kwargs.pop("config")
        org_id = kwargs.pop("organization_id")
        return __salt__["systeam_monitoring.notification_channel_create"](  # noqa: F821
            n, ct, cfg, org_id, **kwargs)

    def update_fn(channel_id, **kwargs):
        return __salt__["systeam_monitoring.notification_channel_update"](channel_id, **kwargs)  # noqa: F821

    return _generic_present(name, "Notification channel", list_fn, create_fn, update_fn,
                            create_kwargs, _CHANNEL_COMPARE_FIELDS)


def notification_channel_absent(name):
    """
    Ensure a notification channel does not exist.

    :param name: Channel name.
    """
    def list_fn():
        return __salt__["systeam_monitoring.notification_channel_list"]()  # noqa: F821

    def delete_fn(channel_id):
        return __salt__["systeam_monitoring.notification_channel_delete"](channel_id)  # noqa: F821

    return _generic_absent(name, "Notification channel", list_fn, delete_fn)


# ---------------------------------------------------------------------------
# Escalation Policy (custom - has nested steps)
# ---------------------------------------------------------------------------

def escalation_policy_present(name, organization_id, is_active=True, steps=None):
    """
    Ensure an escalation policy exists with the given configuration.

    :param name: Policy name.
    :param organization_id: ID of the organization.
    :param is_active: Whether the policy is active.
    :param steps: List of escalation step dicts with step_order, delay_minutes,
                  target_type, target_user_id, target_schedule_id, target_channel_id.
    """
    existing_items = __salt__["systeam_monitoring.escalation_policy_list"](organization_id)  # noqa: F821
    existing = _find_by_name(existing_items, name)

    if existing is None:
        if __opts__["test"]:  # noqa: F821
            return _result(name, None, f"Escalation policy '{name}' would be created")
        kwargs = {"name": name, "is_active": is_active}
        if steps is not None:
            kwargs["steps"] = steps
        result = __salt__["systeam_monitoring.escalation_policy_create"](  # noqa: F821
            organization_id, **kwargs)
        return _result(name, True, f"Escalation policy '{name}' created",
                       changes={"old": None, "new": result})

    # Check scalar fields
    desired = {"name": name, "is_active": is_active}
    scalar_changed = _has_changes(existing, desired, ("name", "is_active"))
    steps_changed = _lists_differ(existing.get("steps"), steps, "step_order")

    if not scalar_changed and not steps_changed:
        return _result(name, True, f"Escalation policy '{name}' is up to date")

    if __opts__["test"]:  # noqa: F821
        return _result(name, None, f"Escalation policy '{name}' would be updated")

    update_kwargs = _build_update_kwargs(existing, desired, ("name", "is_active"))
    if steps_changed and steps is not None:
        update_kwargs["steps"] = steps
    result = __salt__["systeam_monitoring.escalation_policy_update"](  # noqa: F821
        organization_id, existing["id"], **update_kwargs)
    return _result(name, True, f"Escalation policy '{name}' updated",
                   changes={"old": existing, "new": result})


def escalation_policy_absent(name, organization_id):
    """
    Ensure an escalation policy does not exist.

    :param name: Policy name.
    :param organization_id: ID of the organization.
    """
    def list_fn():
        return __salt__["systeam_monitoring.escalation_policy_list"](organization_id)  # noqa: F821

    def delete_fn(policy_id):
        return __salt__["systeam_monitoring.escalation_policy_delete"](organization_id, policy_id)  # noqa: F821

    return _generic_absent(name, "Escalation policy", list_fn, delete_fn)


# ---------------------------------------------------------------------------
# Status Page
# ---------------------------------------------------------------------------

_STATUS_PAGE_COMPARE_FIELDS = (
    "name", "slug", "description", "is_public", "custom_domain",
    "logo_url", "check_ids", "is_active",
)


def status_page_present(name, slug, check_ids, organization_id, description=None,
                        is_public=True, custom_domain=None, logo_url=None,
                        is_active=True):
    """
    Ensure a status page exists with the given configuration.

    :param name: Status page name.
    :param slug: URL slug for the status page.
    :param check_ids: List of check IDs to display.
    :param organization_id: ID of the organization.
    :param description: Optional description.
    :param is_public: Whether the page is public.
    :param custom_domain: Optional custom domain.
    :param logo_url: Optional logo URL.
    :param is_active: Whether the page is active.
    """
    create_kwargs = {
        "slug": slug, "check_ids": check_ids, "organization_id": organization_id,
        "description": description, "is_public": is_public,
        "custom_domain": custom_domain, "logo_url": logo_url, "is_active": is_active,
    }

    def list_fn():
        return __salt__["systeam_monitoring.status_page_list"]()  # noqa: F821

    def create_fn(**kwargs):
        n = kwargs.pop("name", name)
        s = kwargs.pop("slug")
        return __salt__["systeam_monitoring.status_page_create"](n, s, **kwargs)  # noqa: F821

    def update_fn(page_id, **kwargs):
        return __salt__["systeam_monitoring.status_page_update"](page_id, **kwargs)  # noqa: F821

    return _generic_present(name, "Status page", list_fn, create_fn, update_fn,
                            create_kwargs, _STATUS_PAGE_COMPARE_FIELDS)


def status_page_absent(name):
    """
    Ensure a status page does not exist.

    :param name: Status page name.
    """
    def list_fn():
        return __salt__["systeam_monitoring.status_page_list"]()  # noqa: F821

    def delete_fn(page_id):
        return __salt__["systeam_monitoring.status_page_delete"](page_id)  # noqa: F821

    return _generic_absent(name, "Status page", list_fn, delete_fn)


# ---------------------------------------------------------------------------
# Maintenance Window
# ---------------------------------------------------------------------------

_MAINTENANCE_COMPARE_FIELDS = (
    "name", "description", "start_time", "end_time", "timezone",
    "organization_id", "check_ids", "project_ids", "is_recurring",
    "recurrence_pattern", "is_active",
)


def maintenance_window_present(name, start_time, end_time, timezone="UTC",
                               description=None, organization_id=None,
                               check_ids=None, project_ids=None,
                               is_recurring=False, recurrence_pattern=None,
                               is_active=True):
    """
    Ensure a maintenance window exists with the given configuration.

    :param name: Maintenance window name.
    :param start_time: Start time (ISO 8601 string).
    :param end_time: End time (ISO 8601 string).
    :param timezone: Timezone (default UTC).
    :param description: Optional description.
    :param organization_id: Owning organization. Required for non-superadmin;
        NULL = platform-global (superadmin only).
    :param check_ids: List of check IDs affected.
    :param project_ids: List of project IDs affected.
    :param is_recurring: Whether the window is recurring.
    :param recurrence_pattern: Recurrence dict (required when is_recurring);
        {type: daily|weekly, days: [0-6 Mon=0], time: "HH:MM", duration_minutes}.
    :param is_active: Whether the window is active.
    """
    create_kwargs = {
        "start_time": start_time, "end_time": end_time, "timezone": timezone,
        "description": description, "organization_id": organization_id,
        "check_ids": check_ids, "project_ids": project_ids,
        "is_recurring": is_recurring, "recurrence_pattern": recurrence_pattern,
        "is_active": is_active,
    }

    def list_fn():
        return __salt__["systeam_monitoring.maintenance_window_list"]()  # noqa: F821

    def create_fn(**kwargs):
        n = kwargs.pop("name", name)
        st = kwargs.pop("start_time")
        et = kwargs.pop("end_time")
        return __salt__["systeam_monitoring.maintenance_window_create"](n, st, et, **kwargs)  # noqa: F821

    def update_fn(window_id, **kwargs):
        return __salt__["systeam_monitoring.maintenance_window_update"](window_id, **kwargs)  # noqa: F821

    return _generic_present(name, "Maintenance window", list_fn, create_fn, update_fn,
                            create_kwargs, _MAINTENANCE_COMPARE_FIELDS)


def maintenance_window_absent(name):
    """
    Ensure a maintenance window does not exist.

    :param name: Maintenance window name.
    """
    def list_fn():
        return __salt__["systeam_monitoring.maintenance_window_list"]()  # noqa: F821

    def delete_fn(window_id):
        return __salt__["systeam_monitoring.maintenance_window_delete"](window_id)  # noqa: F821

    return _generic_absent(name, "Maintenance window", list_fn, delete_fn)


# ---------------------------------------------------------------------------
# On-Call Schedule (custom - has nested participants)
# ---------------------------------------------------------------------------

def oncall_schedule_present(name, organization_id, timezone="UTC",
                            rotation_type="WEEKLY", is_active=True,
                            participants=None):
    """
    Ensure an on-call schedule exists with the given configuration.

    :param name: Schedule name.
    :param organization_id: ID of the organization.
    :param timezone: Schedule timezone.
    :param rotation_type: Rotation type (DAILY or WEEKLY).
    :param is_active: Whether the schedule is active.
    :param participants: List of participant dicts with user_id and position.
    """
    existing_items = __salt__["systeam_monitoring.oncall_schedule_list"](organization_id)  # noqa: F821
    existing = _find_by_name(existing_items, name)

    if existing is None:
        if __opts__["test"]:  # noqa: F821
            return _result(name, None, f"On-call schedule '{name}' would be created")
        kwargs = {
            "name": name, "rotation_type": rotation_type,
            "timezone": timezone, "is_active": is_active,
        }
        if participants is not None:
            kwargs["participants"] = participants
        result = __salt__["systeam_monitoring.oncall_schedule_create"](  # noqa: F821
            organization_id, **kwargs)
        return _result(name, True, f"On-call schedule '{name}' created",
                       changes={"old": None, "new": result})

    desired = {"name": name, "timezone": timezone, "rotation_type": rotation_type,
               "is_active": is_active}
    scalar_changed = _has_changes(existing, desired, ("name", "timezone", "rotation_type", "is_active"))
    participants_changed = _lists_differ(existing.get("participants"), participants, "position")

    if not scalar_changed and not participants_changed:
        return _result(name, True, f"On-call schedule '{name}' is up to date")

    if __opts__["test"]:  # noqa: F821
        return _result(name, None, f"On-call schedule '{name}' would be updated")

    update_kwargs = _build_update_kwargs(
        existing, desired, ("name", "timezone", "rotation_type", "is_active"))
    if participants_changed and participants is not None:
        update_kwargs["participants"] = participants
    result = __salt__["systeam_monitoring.oncall_schedule_update"](  # noqa: F821
        organization_id, existing["id"], **update_kwargs)
    return _result(name, True, f"On-call schedule '{name}' updated",
                   changes={"old": existing, "new": result})


def oncall_schedule_absent(name, organization_id):
    """
    Ensure an on-call schedule does not exist.

    :param name: Schedule name.
    :param organization_id: ID of the organization.
    """
    def list_fn():
        return __salt__["systeam_monitoring.oncall_schedule_list"](organization_id)  # noqa: F821

    def delete_fn(schedule_id):
        return __salt__["systeam_monitoring.oncall_schedule_delete"](organization_id, schedule_id)  # noqa: F821

    return _generic_absent(name, "On-call schedule", list_fn, delete_fn)


# ---------------------------------------------------------------------------
# Check SLO (custom - singleton per check, no list endpoint)
# ---------------------------------------------------------------------------

_SLO_COMPARE_FIELDS = (
    "sli_type", "target_percentage", "window_days", "latency_threshold_ms",
    "is_active", "notify_on_budget_warn", "budget_warn_pct",
    "notify_on_budget_exhausted", "burn_rate_alert_enabled",
    "burn_rate_threshold", "burn_rate_window_minutes",
)


def check_slo_present(name, check_id, sli_type="availability", target_percentage=99.9,
                      window_days=30, latency_threshold_ms=None, is_active=True,
                      notify_on_budget_warn=False, budget_warn_pct=None,
                      notify_on_budget_exhausted=False, burn_rate_alert_enabled=False,
                      burn_rate_threshold=None, burn_rate_window_minutes=None):
    """
    Ensure an SLO exists for the given check.

    :param name: State ID (used for Salt, not sent to API).
    :param check_id: ID of the check.
    :param sli_type: SLI type (availability or latency).
    :param target_percentage: Target SLO percentage.
    :param window_days: SLO window in days.
    :param latency_threshold_ms: Latency threshold in ms (for latency SLI).
    :param is_active: Whether the SLO is active.
    :param notify_on_budget_warn: Notify when error budget warning reached.
    :param budget_warn_pct: Error budget warning percentage.
    :param notify_on_budget_exhausted: Notify when error budget exhausted.
    :param burn_rate_alert_enabled: Enable burn rate alerting.
    :param burn_rate_threshold: Burn rate threshold.
    :param burn_rate_window_minutes: Burn rate window in minutes.
    """
    # Try to get existing SLO
    existing = None
    try:
        existing = __salt__["systeam_monitoring.check_slo_get"](check_id)  # noqa: F821
    except Exception:
        pass

    desired = {
        "sli_type": sli_type, "target_percentage": target_percentage,
        "window_days": window_days, "latency_threshold_ms": latency_threshold_ms,
        "is_active": is_active, "notify_on_budget_warn": notify_on_budget_warn,
        "budget_warn_pct": budget_warn_pct,
        "notify_on_budget_exhausted": notify_on_budget_exhausted,
        "burn_rate_alert_enabled": burn_rate_alert_enabled,
        "burn_rate_threshold": burn_rate_threshold,
        "burn_rate_window_minutes": burn_rate_window_minutes,
    }

    if existing is None:
        if __opts__["test"]:  # noqa: F821
            return _result(name, None, f"Check SLO for check {check_id} would be created")
        # Filter out None values for create
        create_kwargs = {k: v for k, v in desired.items() if v is not None}
        result = __salt__["systeam_monitoring.check_slo_create"](  # noqa: F821
            check_id, **create_kwargs)
        return _result(name, True, f"Check SLO for check {check_id} created",
                       changes={"old": None, "new": result})

    if not _has_changes(existing, desired, _SLO_COMPARE_FIELDS):
        return _result(name, True, f"Check SLO for check {check_id} is up to date")

    if __opts__["test"]:  # noqa: F821
        return _result(name, None, f"Check SLO for check {check_id} would be updated")

    update_kwargs = _build_update_kwargs(existing, desired, _SLO_COMPARE_FIELDS)
    result = __salt__["systeam_monitoring.check_slo_update"](check_id, **update_kwargs)  # noqa: F821
    return _result(name, True, f"Check SLO for check {check_id} updated",
                   changes={"old": existing, "new": result})


def check_slo_absent(name, check_id):
    """
    Ensure the SLO for a check does not exist.

    :param name: State ID.
    :param check_id: ID of the check.
    """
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
    return _result(name, True, f"Check SLO for check {check_id} deleted",
                   changes={"old": existing, "new": None})


# ---------------------------------------------------------------------------
# Team
# ---------------------------------------------------------------------------

def team_present(name, organization_id, slug=None, description=None):
    """Ensure a team exists (name/description updatable; slug immutable)."""
    compare_fields = ("name", "description")
    create_kwargs = {"organization_id": organization_id, "slug": slug, "description": description}

    def list_fn():
        return __salt__["systeam_monitoring.team_list"](organization_id)  # noqa: F821

    def create_fn(**kwargs):
        org_id = kwargs.pop("organization_id")
        return __salt__["systeam_monitoring.team_create"](org_id, **kwargs)  # noqa: F821

    def update_fn(team_id, **kwargs):
        return __salt__["systeam_monitoring.team_update"](organization_id, team_id, **kwargs)  # noqa: F821

    return _generic_present(name, "Team", list_fn, create_fn, update_fn, create_kwargs, compare_fields)


def team_absent(name, organization_id):
    """Ensure a team does not exist."""
    def list_fn():
        return __salt__["systeam_monitoring.team_list"](organization_id)  # noqa: F821

    def delete_fn(team_id):
        return __salt__["systeam_monitoring.team_delete"](organization_id, team_id)  # noqa: F821

    return _generic_absent(name, "Team", list_fn, delete_fn)


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------

def service_present(name, organization_id, description=None, repo_url=None, docs_url=None,
                    owner_team_id=None, escalation_policy_id=None, tier="P3", notification_channel_ids=None):
    """Ensure a service exists with the given configuration."""
    compare_fields = ("name", "description", "repo_url", "docs_url", "owner_team_id",
                      "escalation_policy_id", "tier")
    create_kwargs = {
        "organization_id": organization_id, "description": description, "repo_url": repo_url,
        "docs_url": docs_url, "owner_team_id": owner_team_id, "escalation_policy_id": escalation_policy_id,
        "tier": tier, "notification_channel_ids": notification_channel_ids,
    }

    def list_fn():
        return __salt__["systeam_monitoring.service_list"](organization_id)  # noqa: F821

    def create_fn(**kwargs):
        org_id = kwargs.pop("organization_id")
        return __salt__["systeam_monitoring.service_create"](org_id, **kwargs)  # noqa: F821

    def update_fn(service_id, **kwargs):
        # Always resend channel ids (masked/objects in the read make drift detection unreliable).
        if notification_channel_ids is not None:
            kwargs["notification_channel_ids"] = notification_channel_ids
        return __salt__["systeam_monitoring.service_update"](organization_id, service_id, **kwargs)  # noqa: F821

    # Channels aren't in compare_fields; force an update when they are specified so they converge.
    force = notification_channel_ids is not None
    return _generic_present(name, "Service", list_fn, create_fn, update_fn, create_kwargs,
                            compare_fields, force_update=force,
                            force_fields={"notification_channel_ids": notification_channel_ids} if force else None)


def service_absent(name, organization_id):
    """Ensure a service does not exist."""
    def list_fn():
        return __salt__["systeam_monitoring.service_list"](organization_id)  # noqa: F821

    def delete_fn(service_id):
        return __salt__["systeam_monitoring.service_delete"](organization_id, service_id)  # noqa: F821

    return _generic_absent(name, "Service", list_fn, delete_fn)


# ---------------------------------------------------------------------------
# Integration key (immutable — create-if-absent; revoked keys ignored)
# ---------------------------------------------------------------------------

def _active_keys(org_id):
    keys = __salt__["systeam_monitoring.integration_key_list"](org_id)  # noqa: F821
    return [k for k in (keys or []) if k.get("is_active", True)]


def integration_key_present(name, organization_id, escalation_policy_id,
                            grouping_type=None, grouping_window_seconds=None):
    """Ensure an active integration key with this name exists. Keys are immutable."""
    existing = _find_by_name(_active_keys(organization_id), name)
    if existing is not None:
        return _result(name, True, f"Integration key '{name}' is up to date")
    if __opts__["test"]:  # noqa: F821
        return _result(name, None, f"Integration key '{name}' would be created")
    result = __salt__["systeam_monitoring.integration_key_create"](  # noqa: F821
        organization_id, name, escalation_policy_id,
        grouping_type=grouping_type, grouping_window_seconds=grouping_window_seconds)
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

    def wkey(w):
        return (w.get("vendor"), w.get("resource_type"), w.get("platform"), w.get("resource_id"))

    existing = next((w for w in (watches or []) if wkey(w) == dkey), None)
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
    return _result(name, True, f"Lifecycle watch '{name}' upserted",
                   changes={"old": existing, "new": result})


def lifecycle_watch_absent(name, organization_id, vendor=None, resource_type="ai_model",
                           platform=None, resource_id=None):
    """Ensure a lifecycle watch does not exist."""
    vendor = vendor or name
    watches = __salt__["systeam_monitoring.lifecycle_watch_list"](organization_id)  # noqa: F821
    dkey = (vendor, resource_type, platform, resource_id)
    existing = next((w for w in (watches or [])
                     if (w.get("vendor"), w.get("resource_type"), w.get("platform"), w.get("resource_id")) == dkey), None)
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
    compare = ("label", "enabled")

    if existing is not None:
        if not _has_changes(existing, desired, compare):
            return _result(name, True, f"Contact method '{name}' is up to date")
        if __opts__["test"]:  # noqa: F821
            return _result(name, None, f"Contact method '{name}' would be updated")
        result = __salt__["systeam_monitoring.contact_method_update"](existing["id"], label=label, enabled=enabled)  # noqa: F821
        return _result(name, True, f"Contact method '{name}' updated", changes={"old": existing, "new": result})

    if __opts__["test"]:  # noqa: F821
        return _result(name, None, f"Contact method '{name}' would be created")
    try:
        result = __salt__["systeam_monitoring.contact_method_create"](kind, value=value, label=label)  # noqa: F821
    except Exception as exc:  # value is masked so a dup can slip past the lookup; API 409 is the backstop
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

def _normalize_pb_step(s):
    return {
        "step_order": s.get("step_order"), "name": s.get("name"), "action_type": s.get("action_type"),
        "config": s.get("config") or {}, "conditions": s.get("conditions"),
        "parallel_group": s.get("parallel_group"), "is_manual": bool(s.get("is_manual", False)),
        "timeout_seconds": s.get("timeout_seconds", 30),
    }


def playbook_present(name, organization_id, trigger_type, description=None, trigger_conditions=None,
                     service_id=None, suppress_default_notifications=False, steps=None):
    """Ensure a multi-stage playbook exists with the given trigger and steps."""
    playbooks = __salt__["systeam_monitoring.playbook_list"](organization_id)  # noqa: F821
    existing = _find_by_name(playbooks, name)
    desired = {"name": name, "description": description, "trigger_type": trigger_type,
               "service_id": service_id, "suppress_default_notifications": suppress_default_notifications}
    scalar = ("name", "description", "trigger_type", "service_id", "suppress_default_notifications")

    def steps_differ(cur):
        if steps is None:
            return False
        return [_normalize_pb_step(s) for s in (cur or [])] != [_normalize_pb_step(s) for s in steps]

    def conds_differ(cur):
        if trigger_conditions is None:
            return False
        return (cur or {}) != (trigger_conditions or {})

    create_args = {"description": description, "trigger_conditions": trigger_conditions,
                   "service_id": service_id, "suppress_default_notifications": suppress_default_notifications,
                   "steps": steps}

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
    def list_fn():
        return __salt__["systeam_monitoring.playbook_list"](organization_id)  # noqa: F821

    def delete_fn(playbook_id):
        return __salt__["systeam_monitoring.playbook_delete"](organization_id, playbook_id)  # noqa: F821

    return _generic_absent(name, "Playbook", list_fn, delete_fn)
