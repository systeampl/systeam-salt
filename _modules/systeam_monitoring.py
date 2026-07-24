"""
SysTeam Monitoring execution module for SaltStack.

Provides CRUD operations for all SysTeam Healthchecks resources.

:configuration: Credentials are read from pillar ``systeam`` or environment
    variables ``SYSTEAM_API_URL`` and ``SYSTEAM_API_TOKEN``.

.. code-block:: yaml

    systeam:
      api_url: https://healthchecks.example.com
      api_token: pat_xxxxx
"""

import json
import os
from urllib.request import Request, urlopen
from urllib.error import HTTPError


__virtualname__ = "systeam_monitoring"


def __virtual__():
    return __virtualname__


# ---------------------------------------------------------------------------
# HTTP client
# ---------------------------------------------------------------------------

class _APIError(Exception):
    def __init__(self, status_code, message, detail=None):
        self.status_code = status_code
        self.message = message
        self.detail = detail
        super().__init__(f"API error {status_code}: {message}")

    def is_not_found(self):
        return self.status_code == 404


class _Client:
    def __init__(self, api_url, api_token):
        if not api_url:
            raise ValueError("api_url is required (set pillar systeam:api_url or SYSTEAM_API_URL env var)")
        if not api_token:
            raise ValueError("api_token is required (set pillar systeam:api_token or SYSTEAM_API_TOKEN env var)")
        self.api_url = api_url.rstrip("/")
        self.token = api_token

    def request(self, method, path, data=None):
        url = self.api_url + path
        headers = {
            "Authorization": "Bearer " + self.token,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        body = json.dumps(data).encode("utf-8") if data is not None else None
        req = Request(url, data=body, headers=headers, method=method)

        try:
            resp = urlopen(req, timeout=30)
            resp_body = resp.read().decode("utf-8")
            if resp_body:
                return resp.status, json.loads(resp_body)
            return resp.status, None
        except HTTPError as e:
            resp_body = e.read().decode("utf-8")
            message = ""
            detail = None
            try:
                err_data = json.loads(resp_body)
                raw_detail = err_data.get("detail", "")
                if isinstance(raw_detail, str):
                    message = raw_detail
                else:
                    detail = raw_detail
                    message = json.dumps(raw_detail)
            except (json.JSONDecodeError, AttributeError):
                message = resp_body or str(e)
            raise _APIError(e.code, message, detail)

    def get(self, path):
        return self.request("GET", path)

    def post(self, path, data):
        return self.request("POST", path, data)

    def put(self, path, data):
        return self.request("PUT", path, data)

    def delete(self, path):
        return self.request("DELETE", path)


# ---------------------------------------------------------------------------
# Credential helper
# ---------------------------------------------------------------------------

def _get_client():
    """Build a ``_Client`` from pillar data or environment variables."""
    pillar = {}
    try:
        pillar = __pillar__.get("systeam", {})  # noqa: F821
    except NameError:
        pass

    api_url = pillar.get("api_url") or os.environ.get("SYSTEAM_API_URL")
    api_token = pillar.get("api_token") or os.environ.get("SYSTEAM_API_TOKEN")
    return _Client(api_url, api_token)


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def _get_by_name(client, list_path, name, key="name"):
    """List resources at *list_path* and return the first whose *key* matches *name*."""
    _status, data = client.get(list_path)
    if isinstance(data, list):
        for item in data:
            if item.get(key) == name:
                return item
    return None


def _build_payload(params, fields):
    """Build a JSON-safe dict from *params*, keeping only *fields* that are not ``None``."""
    payload = {}
    for field in fields:
        if field in params and params[field] is not None:
            payload[field] = params[field]
    return payload


def _has_differences(current, desired, fields):
    """Return ``True`` when *current* and *desired* differ on any of *fields*."""
    for field in fields:
        if field in desired and desired[field] is not None:
            if current.get(field) != desired[field]:
                return True
    return False


# ---------------------------------------------------------------------------
# Organization (lookup only)
# ---------------------------------------------------------------------------

def organization_get_by_slug(slug):
    """
    Get an organization by its slug.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.organization_get_by_slug my-org
    """
    client = _get_client()
    _status, data = client.get(f"/api/organizations/by-slug/{slug}")
    return data


# ---------------------------------------------------------------------------
# Project (org-scoped)
# ---------------------------------------------------------------------------

_PROJECT_FIELDS = ("name", "description", "organization_id", "access_control_enabled")


def project_get(org_id, project_id):
    """
    Get a project by ID.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.project_get 1 42
    """
    client = _get_client()
    _status, data = client.get(f"/api/organizations/{org_id}/projects/{project_id}")
    return data


def project_list(org_id):
    """
    List all projects in an organization.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.project_list 1
    """
    client = _get_client()
    _status, data = client.get(f"/api/organizations/{org_id}/projects")
    return data


def project_create(org_id, name, description=None, access_control_enabled=None):
    """
    Create a new project.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.project_create 1 'My Project'
    """
    client = _get_client()
    payload = _build_payload(
        {"name": name, "description": description, "access_control_enabled": access_control_enabled},
        _PROJECT_FIELDS,
    )
    _status, data = client.post(f"/api/organizations/{org_id}/projects", payload)
    return data


def project_update(org_id, project_id, **kwargs):
    """
    Update a project.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.project_update 1 42 name='New Name'
    """
    client = _get_client()
    payload = _build_payload(kwargs, _PROJECT_FIELDS)
    _status, data = client.put(f"/api/organizations/{org_id}/projects/{project_id}", payload)
    return data


def project_delete(org_id, project_id):
    """
    Delete a project.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.project_delete 1 42
    """
    client = _get_client()
    _status, data = client.delete(f"/api/organizations/{org_id}/projects/{project_id}")
    return data


# ---------------------------------------------------------------------------
# Check (global, query by project_id)
# ---------------------------------------------------------------------------

# Write-only secrets — sent to the API but never returned by it.
_CHECK_SECRET_FIELDS = (
    "auth_password", "auth_bearer_token", "ftp_password", "db_password",
    "api_scenario_secrets",
)

_CHECK_FIELDS = (
    # owner_user_id is create-only (superadmin); accepted on create, ignored on
    # update, not returned by the API.
    "name", "type", "project_id", "owner_user_id",
    "description", "is_active", "interval",
    "grace_period", "timeout", "url", "host", "port", "ping_count",
    "ssl_verify", "alert_after_failures", "geo_monitoring_enabled",
    "assigned_agent_id", "assigned_agent_ids", "check_source_critical",
    "escalation_policy_id", "traceroute_on_timeout", "runbook_url",
    "dns_server", "dns_record_type", "dns_expected_value",
    # Heartbeat schedule
    "schedule_type", "cron_expression", "cron_timezone",
    # HTTP / uptime
    "http_method", "expected_status_codes", "auth_method", "auth_username",
    "auth_password", "auth_bearer_token", "http_headers", "http_body",
    "http_body_type", "http_follow_redirects", "content_match_enabled",
    "content_match_text", "content_match_type", "content_match_case_sensitive",
    "http_form_login_enabled", "http_form_login_url", "http_form_login_data",
    "http_form_login_success_text", "http_form_check_after_login_url",
    "response_assertions",
    # DNS advanced
    "dns_soa_alert_on_change", "dns_expected_ips", "dns_hijack_alert_enabled",
    "dns_hijack_alert_channel_ids", "dns_txt_monitoring_enabled",
    "dns_dkim_selector", "dns_multi_record_enabled", "dns_records_config",
    # FTP/SFTP
    "ftp_username", "ftp_password", "ftp_protocol", "ftp_path", "ftp_passive",
    # Database
    "db_type", "db_host", "db_port", "db_name", "db_username", "db_password",
    "db_ssl_enabled", "db_query", "db_expected_result",
    # Mail
    "mail_domain", "mail_smtp_enabled", "mail_smtp_port", "mail_smtp_starttls",
    "mail_smtp_open_relay", "mail_imap_enabled", "mail_imap_port",
    "mail_imap_ssl", "mail_pop3_enabled", "mail_pop3_port", "mail_pop3_ssl",
    "mail_check_spf", "mail_check_dkim", "mail_dkim_selectors",
    "mail_check_dmarc", "mail_check_ptr", "mail_check_blacklist",
    "mail_blacklist_servers",
    # API scenario / OIDC
    "api_scenario_steps", "api_scenario_secrets", "oidc_config",
)


def check_get(check_id):
    """
    Get a check by ID.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.check_get 100
    """
    client = _get_client()
    _status, data = client.get(f"/api/checks/{check_id}")
    return data


def check_list(project_id=None):
    """
    List checks, optionally filtered by project_id.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.check_list project_id=5
    """
    client = _get_client()
    path = "/api/checks"
    if project_id is not None:
        path += f"?project_id={project_id}"
    _status, data = client.get(path)
    return data


def check_create(name, type, project_id, **kwargs):
    """
    Create a new check.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.check_create 'My Check' http 5 url=https://example.com
    """
    client = _get_client()
    params = {"name": name, "type": type, "project_id": project_id}
    params.update(kwargs)
    payload = _build_payload(params, _CHECK_FIELDS)
    _status, data = client.post("/api/checks", payload)
    return data


def check_update(check_id, **kwargs):
    """
    Update a check.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.check_update 100 interval=30
    """
    client = _get_client()
    payload = _build_payload(kwargs, _CHECK_FIELDS)
    _status, data = client.put(f"/api/checks/{check_id}", payload)
    return data


def check_delete(check_id):
    """
    Delete a check.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.check_delete 100
    """
    client = _get_client()
    _status, data = client.delete(f"/api/checks/{check_id}")
    return data


# ---------------------------------------------------------------------------
# Notification Channel (global)
# ---------------------------------------------------------------------------

_CHANNEL_FIELDS = ("name", "channel_type", "config", "is_active", "organization_id")


def notification_channel_get(channel_id):
    """
    Get a notification channel by ID.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.notification_channel_get 10
    """
    client = _get_client()
    _status, data = client.get(f"/api/notification-channels/{channel_id}")
    return data


def notification_channel_list():
    """
    List all notification channels.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.notification_channel_list
    """
    client = _get_client()
    _status, data = client.get("/api/notification-channels")
    return data


def notification_channel_create(name, channel_type, config, organization_id, is_active=None):
    """
    Create a notification channel.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.notification_channel_create 'Slack Ops' slack '{"webhook_url": "https://..."}' 1
    """
    client = _get_client()
    payload = _build_payload(
        {"name": name, "channel_type": channel_type, "config": config,
         "organization_id": organization_id, "is_active": is_active},
        _CHANNEL_FIELDS,
    )
    _status, data = client.post("/api/notification-channels", payload)
    return data


def notification_channel_update(channel_id, **kwargs):
    """
    Update a notification channel.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.notification_channel_update 10 is_active=False
    """
    client = _get_client()
    payload = _build_payload(kwargs, _CHANNEL_FIELDS)
    _status, data = client.put(f"/api/notification-channels/{channel_id}", payload)
    return data


def notification_channel_delete(channel_id):
    """
    Delete a notification channel.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.notification_channel_delete 10
    """
    client = _get_client()
    _status, data = client.delete(f"/api/notification-channels/{channel_id}")
    return data


# ---------------------------------------------------------------------------
# Escalation Policy (org-scoped)
# ---------------------------------------------------------------------------

_ESCALATION_FIELDS = ("name", "is_active", "steps")


def escalation_policy_get(org_id, policy_id):
    """
    Get an escalation policy by ID.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.escalation_policy_get 1 5
    """
    client = _get_client()
    _status, data = client.get(f"/api/organizations/{org_id}/escalation-policies/{policy_id}")
    return data


def escalation_policy_list(org_id):
    """
    List escalation policies in an organization.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.escalation_policy_list 1
    """
    client = _get_client()
    _status, data = client.get(f"/api/organizations/{org_id}/escalation-policies")
    return data


def escalation_policy_create(org_id, name, steps=None, is_active=None):
    """
    Create an escalation policy.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.escalation_policy_create 1 'Critical Escalation'
    """
    client = _get_client()
    payload = _build_payload(
        {"name": name, "steps": steps, "is_active": is_active},
        _ESCALATION_FIELDS,
    )
    _status, data = client.post(f"/api/organizations/{org_id}/escalation-policies", payload)
    return data


def escalation_policy_update(org_id, policy_id, **kwargs):
    """
    Update an escalation policy.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.escalation_policy_update 1 5 name='Updated Policy'
    """
    client = _get_client()
    payload = _build_payload(kwargs, _ESCALATION_FIELDS)
    _status, data = client.put(f"/api/organizations/{org_id}/escalation-policies/{policy_id}", payload)
    return data


def escalation_policy_delete(org_id, policy_id):
    """
    Delete an escalation policy.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.escalation_policy_delete 1 5
    """
    client = _get_client()
    _status, data = client.delete(f"/api/organizations/{org_id}/escalation-policies/{policy_id}")
    return data


# ---------------------------------------------------------------------------
# Status Page (global)
# ---------------------------------------------------------------------------

_STATUS_PAGE_FIELDS = (
    "name", "slug", "description", "is_public", "custom_domain",
    "logo_url", "check_ids", "is_active",
)


def status_page_get(page_id):
    """
    Get a status page by ID.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.status_page_get 3
    """
    client = _get_client()
    _status, data = client.get(f"/api/status-pages/{page_id}")
    return data


def status_page_list():
    """
    List all status pages.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.status_page_list
    """
    client = _get_client()
    _status, data = client.get("/api/status-pages")
    return data


def status_page_create(name, slug, **kwargs):
    """
    Create a status page.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.status_page_create 'Public Status' public-status
    """
    client = _get_client()
    params = {"name": name, "slug": slug}
    params.update(kwargs)
    payload = _build_payload(params, _STATUS_PAGE_FIELDS)
    _status, data = client.post("/api/status-pages", payload)
    return data


def status_page_update(page_id, **kwargs):
    """
    Update a status page.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.status_page_update 3 is_public=True
    """
    client = _get_client()
    payload = _build_payload(kwargs, _STATUS_PAGE_FIELDS)
    _status, data = client.put(f"/api/status-pages/{page_id}", payload)
    return data


def status_page_delete(page_id):
    """
    Delete a status page.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.status_page_delete 3
    """
    client = _get_client()
    _status, data = client.delete(f"/api/status-pages/{page_id}")
    return data


# ---------------------------------------------------------------------------
# Maintenance Window (global)
# ---------------------------------------------------------------------------

_MAINTENANCE_FIELDS = (
    "name", "description", "start_time", "end_time", "timezone",
    "organization_id", "check_ids", "project_ids", "is_recurring",
    "recurrence_pattern", "is_active",
)


def maintenance_window_get(window_id):
    """
    Get a maintenance window by ID.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.maintenance_window_get 7
    """
    client = _get_client()
    _status, data = client.get(f"/api/maintenance/{window_id}")
    return data


def maintenance_window_list():
    """
    List all maintenance windows.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.maintenance_window_list
    """
    client = _get_client()
    _status, data = client.get("/api/maintenance")
    return data


def maintenance_window_create(name, start_time, end_time, **kwargs):
    """
    Create a maintenance window.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.maintenance_window_create 'Nightly Maint' '2026-03-12T02:00:00' '2026-03-12T04:00:00'
    """
    client = _get_client()
    params = {"name": name, "start_time": start_time, "end_time": end_time}
    params.update(kwargs)
    payload = _build_payload(params, _MAINTENANCE_FIELDS)
    _status, data = client.post("/api/maintenance", payload)
    return data


def maintenance_window_update(window_id, **kwargs):
    """
    Update a maintenance window.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.maintenance_window_update 7 is_active=False
    """
    client = _get_client()
    payload = _build_payload(kwargs, _MAINTENANCE_FIELDS)
    _status, data = client.put(f"/api/maintenance/{window_id}", payload)
    return data


def maintenance_window_delete(window_id):
    """
    Delete a maintenance window.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.maintenance_window_delete 7
    """
    client = _get_client()
    _status, data = client.delete(f"/api/maintenance/{window_id}")
    return data


# ---------------------------------------------------------------------------
# On-Call Schedule (org-scoped)
# ---------------------------------------------------------------------------

_ONCALL_FIELDS = ("name", "timezone", "rotation_type", "is_active", "participants")


def oncall_schedule_get(org_id, schedule_id):
    """
    Get an on-call schedule by ID.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.oncall_schedule_get 1 2
    """
    client = _get_client()
    _status, data = client.get(f"/api/organizations/{org_id}/oncall-schedules/{schedule_id}")
    return data


def oncall_schedule_list(org_id):
    """
    List on-call schedules in an organization.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.oncall_schedule_list 1
    """
    client = _get_client()
    _status, data = client.get(f"/api/organizations/{org_id}/oncall-schedules")
    return data


def oncall_schedule_create(org_id, name, rotation_type, timezone=None, is_active=None, participants=None):
    """
    Create an on-call schedule.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.oncall_schedule_create 1 'Primary On-Call' WEEKLY timezone=UTC
    """
    client = _get_client()
    payload = _build_payload(
        {"name": name, "timezone": timezone, "rotation_type": rotation_type,
         "is_active": is_active, "participants": participants},
        _ONCALL_FIELDS,
    )
    _status, data = client.post(f"/api/organizations/{org_id}/oncall-schedules", payload)
    return data


def oncall_schedule_update(org_id, schedule_id, **kwargs):
    """
    Update an on-call schedule.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.oncall_schedule_update 1 2 rotation_type=DAILY
    """
    client = _get_client()
    payload = _build_payload(kwargs, _ONCALL_FIELDS)
    _status, data = client.put(f"/api/organizations/{org_id}/oncall-schedules/{schedule_id}", payload)
    return data


def oncall_schedule_delete(org_id, schedule_id):
    """
    Delete an on-call schedule.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.oncall_schedule_delete 1 2
    """
    client = _get_client()
    _status, data = client.delete(f"/api/organizations/{org_id}/oncall-schedules/{schedule_id}")
    return data


# ---------------------------------------------------------------------------
# Check SLO (check-scoped, no list)
# ---------------------------------------------------------------------------

_SLO_FIELDS = (
    "sli_type", "target_percentage", "window_days", "latency_threshold_ms",
    "is_active", "notify_on_budget_warn", "budget_warn_pct",
    "notify_on_budget_exhausted", "burn_rate_alert_enabled",
    "burn_rate_threshold", "burn_rate_window_minutes",
)


def check_slo_get(check_id):
    """
    Get the SLO for a check.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.check_slo_get 100
    """
    client = _get_client()
    _status, data = client.get(f"/api/checks/{check_id}/slo")
    return data


def check_slo_create(check_id, sli_type, target_percentage, window_days, **kwargs):
    """
    Create an SLO for a check.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.check_slo_create 100 availability 99.9 30
    """
    client = _get_client()
    params = {"sli_type": sli_type, "target_percentage": target_percentage, "window_days": window_days}
    params.update(kwargs)
    payload = _build_payload(params, _SLO_FIELDS)
    _status, data = client.post(f"/api/checks/{check_id}/slo", payload)
    return data


def check_slo_update(check_id, **kwargs):
    """
    Update the SLO for a check.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.check_slo_update 100 target_percentage=99.95
    """
    client = _get_client()
    payload = _build_payload(kwargs, _SLO_FIELDS)
    _status, data = client.put(f"/api/checks/{check_id}/slo", payload)
    return data


def check_slo_delete(check_id):
    """
    Delete the SLO for a check.

    CLI Example:

    .. code-block:: bash

        salt '*' systeam_monitoring.check_slo_delete 100
    """
    client = _get_client()
    _status, data = client.delete(f"/api/checks/{check_id}/slo")
    return data


# ---------------------------------------------------------------------------
# Team (org-scoped)
# ---------------------------------------------------------------------------
_TEAM_FIELDS = ("name", "slug", "description")
_TEAM_UPDATE_FIELDS = ("name", "description")  # slug is immutable


def team_list(org_id):
    """List teams. CLI: salt '*' systeam_monitoring.team_list 1"""
    _status, data = _get_client().get(f"/api/organizations/{org_id}/teams")
    return data


def team_get(org_id, team_id):
    """Get a team by ID."""
    _status, data = _get_client().get(f"/api/organizations/{org_id}/teams/{team_id}")
    return data


def team_create(org_id, name, slug=None, description=None):
    """Create a team."""
    payload = _build_payload({"name": name, "slug": slug, "description": description}, _TEAM_FIELDS)
    _status, data = _get_client().post(f"/api/organizations/{org_id}/teams", payload)
    return data


def team_update(org_id, team_id, **kwargs):
    """Update a team (name/description; slug immutable)."""
    payload = _build_payload(kwargs, _TEAM_UPDATE_FIELDS)
    _status, data = _get_client().put(f"/api/organizations/{org_id}/teams/{team_id}", payload)
    return data


def team_delete(org_id, team_id):
    """Delete a team."""
    _status, data = _get_client().delete(f"/api/organizations/{org_id}/teams/{team_id}")
    return data


# ---------------------------------------------------------------------------
# Service (org-scoped)
# ---------------------------------------------------------------------------
_SERVICE_FIELDS = (
    "name", "description", "repo_url", "docs_url", "owner_team_id",
    "escalation_policy_id", "tier", "notification_channel_ids",
)


def service_list(org_id):
    """List services."""
    _status, data = _get_client().get(f"/api/organizations/{org_id}/services")
    return data


def service_get(org_id, service_id):
    """Get a service by ID."""
    _status, data = _get_client().get(f"/api/organizations/{org_id}/services/{service_id}")
    return data


def service_create(org_id, name, **kwargs):
    """Create a service."""
    kwargs["name"] = name
    payload = _build_payload(kwargs, _SERVICE_FIELDS)
    _status, data = _get_client().post(f"/api/organizations/{org_id}/services", payload)
    return data


def service_update(org_id, service_id, **kwargs):
    """Update a service."""
    payload = _build_payload(kwargs, _SERVICE_FIELDS)
    _status, data = _get_client().put(f"/api/organizations/{org_id}/services/{service_id}", payload)
    return data


def service_delete(org_id, service_id):
    """Delete a service."""
    _status, data = _get_client().delete(f"/api/organizations/{org_id}/services/{service_id}")
    return data


# ---------------------------------------------------------------------------
# Integration key (org-scoped, create/delete only; immutable)
# ---------------------------------------------------------------------------
_INTEGRATION_KEY_FIELDS = ("name", "escalation_policy_id", "grouping_type", "grouping_window_seconds")


def integration_key_list(org_id):
    """List integration keys (includes revoked)."""
    _status, data = _get_client().get(f"/api/organizations/{org_id}/integration-keys")
    return data


def integration_key_create(org_id, name, escalation_policy_id, grouping_type=None, grouping_window_seconds=None):
    """Create an integration key. The raw token is in the response under 'key' (shown once)."""
    payload = _build_payload(
        {"name": name, "escalation_policy_id": escalation_policy_id,
         "grouping_type": grouping_type, "grouping_window_seconds": grouping_window_seconds},
        _INTEGRATION_KEY_FIELDS,
    )
    _status, data = _get_client().post(f"/api/organizations/{org_id}/integration-keys", payload)
    return data


def integration_key_delete(org_id, key_id):
    """Revoke an integration key."""
    _status, data = _get_client().delete(f"/api/organizations/{org_id}/integration-keys/{key_id}")
    return data


# ---------------------------------------------------------------------------
# Agent registration token (create-only, ephemeral)
# ---------------------------------------------------------------------------
def agent_registration_token_create(name, mode="private", organization_id=None):
    """Mint a one-time agent enrollment token (valid one hour)."""
    payload = {"name": name, "mode": mode}
    if organization_id is not None:
        payload["organization_id"] = organization_id
    _status, data = _get_client().post("/api/agents/registration-token", payload)
    return data


# ---------------------------------------------------------------------------
# Lifecycle watch (org-scoped, upsert by natural key)
# ---------------------------------------------------------------------------
_LIFECYCLE_FIELDS = (
    "vendor", "platform", "resource_id", "resource_type",
    "notify_on_new", "notify_90d", "notify_30d", "notify_7d", "channel_ids",
)


def lifecycle_watch_list(org_id):
    """List lifecycle watches."""
    _status, data = _get_client().get(f"/api/organizations/{org_id}/lifecycle-watches")
    return data


def lifecycle_watch_upsert(org_id, vendor, **kwargs):
    """Create or update a lifecycle watch (upsert by vendor+resource_type+platform+resource_id)."""
    kwargs["vendor"] = vendor
    payload = _build_payload(kwargs, _LIFECYCLE_FIELDS)
    _status, data = _get_client().post(f"/api/organizations/{org_id}/lifecycle-watches", payload)
    return data


def lifecycle_watch_delete(org_id, watch_id):
    """Delete a lifecycle watch."""
    _status, data = _get_client().delete(f"/api/organizations/{org_id}/lifecycle-watches/{watch_id}")
    return data


# ---------------------------------------------------------------------------
# Contact method (user-scoped)
# ---------------------------------------------------------------------------
_CONTACT_METHOD_CREATE_FIELDS = ("kind", "value", "label")
_CONTACT_METHOD_UPDATE_FIELDS = ("label", "enabled")


def contact_method_list():
    """List the token user's contact methods (value is masked)."""
    _status, data = _get_client().get("/api/profile/contact-methods")
    return data


def contact_method_create(kind, value=None, label=None):
    """Create a contact method."""
    payload = _build_payload({"kind": kind, "value": value, "label": label}, _CONTACT_METHOD_CREATE_FIELDS)
    _status, data = _get_client().post("/api/profile/contact-methods", payload)
    return data


def contact_method_update(method_id, **kwargs):
    """Update a contact method (label/enabled)."""
    payload = _build_payload(kwargs, _CONTACT_METHOD_UPDATE_FIELDS)
    _status, data = _get_client().request("PATCH", f"/api/profile/contact-methods/{method_id}", payload)
    return data


def contact_method_delete(method_id):
    """Delete a contact method."""
    _status, data = _get_client().delete(f"/api/profile/contact-methods/{method_id}")
    return data


# ---------------------------------------------------------------------------
# Playbook (org-scoped, multi-stage)
# ---------------------------------------------------------------------------
_PLAYBOOK_FIELDS = (
    "name", "description", "trigger_type", "trigger_conditions",
    "service_id", "suppress_default_notifications", "steps",
)


def playbook_list(org_id):
    """List playbooks."""
    _status, data = _get_client().get(f"/api/organizations/{org_id}/playbooks")
    return data


def playbook_get(org_id, playbook_id):
    """Get a playbook by ID."""
    _status, data = _get_client().get(f"/api/organizations/{org_id}/playbooks/{playbook_id}")
    return data


def playbook_create(org_id, name, trigger_type, **kwargs):
    """Create a playbook."""
    kwargs["name"] = name
    kwargs["trigger_type"] = trigger_type
    payload = _build_payload(kwargs, _PLAYBOOK_FIELDS)
    _status, data = _get_client().post(f"/api/organizations/{org_id}/playbooks", payload)
    return data


def playbook_update(org_id, playbook_id, **kwargs):
    """Update a playbook."""
    payload = _build_payload(kwargs, _PLAYBOOK_FIELDS)
    _status, data = _get_client().put(f"/api/organizations/{org_id}/playbooks/{playbook_id}", payload)
    return data


def playbook_delete(org_id, playbook_id):
    """Delete a playbook."""
    _status, data = _get_client().delete(f"/api/organizations/{org_id}/playbooks/{playbook_id}")
    return data
