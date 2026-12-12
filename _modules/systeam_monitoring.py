"""
SysChecks (SysTeam) Monitoring execution module for SaltStack.

Provides CRUD operations for all SysChecks monitoring, on-call, playbook,
and status page resources.

:configuration: Credentials are read from pillar ``systeam`` or environment
    variables ``SYSTEAM_API_URL`` and ``SYSTEAM_API_TOKEN``.

.. code-block:: yaml

    systeam:
      api_url: https://syschecks.com
      api_token: pat_xxxxx
"""

import json
import os
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener

_UTILS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "_utils"))
if os.path.isdir(_UTILS_DIR) and _UTILS_DIR not in sys.path:
    sys.path.insert(0, _UTILS_DIR)

from systeam_monitoring_common import (  # noqa: E402
    APIError as _APIError,
    CHANNEL_FIELDS as _CHANNEL_FIELDS,
    CHECK_CREATE_FIELDS as _CHECK_CREATE_FIELDS,
    CHECK_FIELDS as _CHECK_FIELDS,
    CHECK_SECRET_FIELDS as _CHECK_SECRET_FIELDS,
    CHECK_UPDATE_ONLY_FIELDS as _CHECK_UPDATE_ONLY_FIELDS,
    CONTACT_METHOD_CREATE_FIELDS as _CONTACT_METHOD_CREATE_FIELDS,
    CONTACT_METHOD_UPDATE_FIELDS as _CONTACT_METHOD_UPDATE_FIELDS,
    ESCALATION_FIELDS as _ESCALATION_FIELDS,
    INTEGRATION_KEY_FIELDS as _INTEGRATION_KEY_FIELDS,
    LIFECYCLE_FIELDS as _LIFECYCLE_FIELDS,
    MAINTENANCE_FIELDS as _MAINTENANCE_FIELDS,
    MethodPreservingRedirectHandler as _MethodPreservingRedirectHandler,
    ONCALL_FIELDS as _ONCALL_FIELDS,
    PLAYBOOK_FIELDS as _PLAYBOOK_FIELDS,
    PROJECT_FIELDS as _PROJECT_FIELDS,
    SERVICE_CREATE_FIELDS as _SERVICE_CREATE_FIELDS,
    SERVICE_FIELDS as _SERVICE_FIELDS,
    SLO_FIELDS as _SLO_FIELDS,
    STATUS_PAGE_FIELDS as _STATUS_PAGE_FIELDS,
    TEAM_FIELDS as _TEAM_FIELDS,
    TEAM_UPDATE_FIELDS as _TEAM_UPDATE_FIELDS,
    build_payload as _build_payload,
    has_differences as _has_differences,
)

__virtualname__ = "systeam_monitoring"

_OPENER = build_opener(_MethodPreservingRedirectHandler())
urlopen = _OPENER.open


def __virtual__():
    return __virtualname__


# ---------------------------------------------------------------------------
# HTTP client
# ---------------------------------------------------------------------------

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

    def patch(self, path, data):
        return self.request("PATCH", path, data)

    def delete(self, path):
        return self.request("DELETE", path)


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


def _get_by_name(client, list_path, name, key="name"):
    """List resources at *list_path* and return the first whose *key* matches *name*."""
    _status, data = client.get(list_path)
    if isinstance(data, list):
        for item in data:
            if item.get(key) == name:
                return item
    return None


# ---------------------------------------------------------------------------
# Organization (lookup only)
# ---------------------------------------------------------------------------

def organization_get_by_slug(slug):
    """Get an organization by its slug."""
    _status, data = _get_client().get(f"/api/organizations/by-slug/{slug}")
    return data


# ---------------------------------------------------------------------------
# Project (org-scoped)
# ---------------------------------------------------------------------------

def project_get(org_id, project_id):
    """Get a project by ID within an organization."""
    _status, data = _get_client().get(f"/api/organizations/{org_id}/projects/{project_id}")
    return data


def project_list(org_id):
    """List all projects in an organization."""
    _status, data = _get_client().get(f"/api/organizations/{org_id}/projects")
    return data


def project_create(org_id, name, description=None, access_control_enabled=None):
    """Create a project in an organization."""
    payload = _build_payload(
        {"name": name, "description": description, "access_control_enabled": access_control_enabled},
        _PROJECT_FIELDS,
    )
    _status, data = _get_client().post(f"/api/organizations/{org_id}/projects", payload)
    return data


def project_update(org_id, project_id, **kwargs):
    """Update an existing project."""
    payload = _build_payload(kwargs, _PROJECT_FIELDS)
    _status, data = _get_client().put(f"/api/organizations/{org_id}/projects/{project_id}", payload)
    return data


def project_delete(org_id, project_id):
    """Delete a project from an organization."""
    _status, data = _get_client().delete(f"/api/organizations/{org_id}/projects/{project_id}")
    return data


# ---------------------------------------------------------------------------
# Check (project-scoped)
# ---------------------------------------------------------------------------

def check_get(check_id):
    """Get a check by ID."""
    _status, data = _get_client().get(f"/api/checks/{check_id}")
    return data


def check_list(project_id=None, org_id=None, limit=None, offset=None):
    """List checks, optionally filtered by project_id/org_id and paginated."""
    path = "/api/checks/"
    params = []
    if project_id is not None:
        params.append(("project_id", project_id))
    if org_id is not None:
        params.append(("org_id", org_id))
    if limit is not None:
        params.append(("limit", limit))
    if offset is not None:
        params.append(("offset", offset))
    if params:
        path += "?" + urlencode(params)
    _status, data = _get_client().get(path)
    return data


def check_create(name, type, project_id, **kwargs):
    """Create a new check; reconciles update-only DNS fields via follow-up PUT with rollback."""
    client = _get_client()
    params = {"name": name, "type": type, "project_id": project_id}
    params.update(kwargs)
    create_payload = _build_payload(params, _CHECK_CREATE_FIELDS)
    post_create_patch = _build_payload(params, _CHECK_UPDATE_ONLY_FIELDS)
    _status, created = client.post("/api/checks/", create_payload)
    if post_create_patch and _has_differences(created, post_create_patch, _CHECK_UPDATE_ONLY_FIELDS):
        try:
            _status, created = client.put(f"/api/checks/{created['id']}", post_create_patch)
        except _APIError as put_err:
            try:
                client.delete(f"/api/checks/{created['id']}")
            except _APIError as del_err:
                raise _APIError(
                    put_err.status_code,
                    (
                        f"Check {created['id']} was created, failed to apply DNS update-only fields "
                        f"({put_err}), and rollback delete also failed ({del_err}). "
                        f"Reconcile or delete check id={created['id']} manually."
                    ),
                    put_err.detail,
                )
            raise _APIError(
                put_err.status_code,
                f"Failed to apply DNS update-only fields after create ({put_err}); created check {created['id']} was rolled back.",
                put_err.detail,
            )
    return created


def check_update(check_id, **kwargs):
    """Update a check."""
    payload = _build_payload(kwargs, _CHECK_FIELDS)
    _status, data = _get_client().put(f"/api/checks/{check_id}", payload)
    return data


def check_delete(check_id):
    """Delete a check."""
    _status, data = _get_client().delete(f"/api/checks/{check_id}")
    return data


# ---------------------------------------------------------------------------
# Notification Channel (global / org-scoped)
# ---------------------------------------------------------------------------

def notification_channel_get(channel_id):
    """Get a notification channel by ID."""
    _status, data = _get_client().get(f"/api/notification-channels/{channel_id}")
    return data


def notification_channel_list(organization_id=None):
    """List notification channels, optionally filtered by organization_id."""
    path = "/api/notification-channels/"
    if organization_id is not None:
        path += f"?organization_id={organization_id}"
    _status, data = _get_client().get(path)
    return data


def notification_channel_create(name, channel_type, config, organization_id, is_active=None):
    """Create a notification channel."""
    payload = _build_payload(
        {
            "name": name,
            "channel_type": channel_type,
            "config": config,
            "organization_id": organization_id,
            "is_active": is_active,
        },
        _CHANNEL_FIELDS,
    )
    _status, data = _get_client().post("/api/notification-channels/", payload)
    return data


def notification_channel_update(channel_id, **kwargs):
    """Update a notification channel."""
    payload = _build_payload(kwargs, _CHANNEL_FIELDS)
    _status, data = _get_client().put(f"/api/notification-channels/{channel_id}", payload)
    return data


def notification_channel_delete(channel_id):
    """Delete a notification channel."""
    _status, data = _get_client().delete(f"/api/notification-channels/{channel_id}")
    return data


# ---------------------------------------------------------------------------
# Escalation Policy (org-scoped)
# ---------------------------------------------------------------------------

def escalation_policy_get(org_id, policy_id):
    """Get an escalation policy by ID."""
    _status, data = _get_client().get(f"/api/organizations/{org_id}/escalation-policies/{policy_id}")
    return data


def escalation_policy_list(org_id):
    """List escalation policies in an organization."""
    _status, data = _get_client().get(f"/api/organizations/{org_id}/escalation-policies")
    return data


def escalation_policy_create(org_id, name, steps=None, is_active=None, reminder_interval_minutes=None):
    """Create an escalation policy."""
    payload = _build_payload(
        {
            "name": name,
            "steps": steps,
            "is_active": is_active,
            "reminder_interval_minutes": reminder_interval_minutes,
        },
        _ESCALATION_FIELDS,
    )
    _status, data = _get_client().post(f"/api/organizations/{org_id}/escalation-policies", payload)
    return data


def escalation_policy_update(org_id, policy_id, **kwargs):
    """Update an escalation policy."""
    payload = _build_payload(kwargs, _ESCALATION_FIELDS)
    _status, data = _get_client().put(f"/api/organizations/{org_id}/escalation-policies/{policy_id}", payload)
    return data


def escalation_policy_delete(org_id, policy_id):
    """Delete an escalation policy."""
    _status, data = _get_client().delete(f"/api/organizations/{org_id}/escalation-policies/{policy_id}")
    return data


# ---------------------------------------------------------------------------
# Status Page (org-scoped)
# ---------------------------------------------------------------------------

def status_page_get(page_id):
    """Get a status page by ID."""
    _status, data = _get_client().get(f"/api/status-pages/{page_id}")
    return data


def status_page_list(organization_id=None):
    """List status pages, optionally filtered by organization_id."""
    path = "/api/status-pages/"
    if organization_id is not None:
        path += f"?organization_id={organization_id}"
    _status, data = _get_client().get(path)
    return data


def status_page_create(name, slug, **kwargs):
    """Create a status page."""
    params = {"name": name, "slug": slug}
    params.update(kwargs)
    payload = _build_payload(params, _STATUS_PAGE_FIELDS)
    _status, data = _get_client().post("/api/status-pages/", payload)
    return data


def status_page_update(page_id, **kwargs):
    """Update a status page."""
    payload = _build_payload(kwargs, _STATUS_PAGE_FIELDS)
    _status, data = _get_client().put(f"/api/status-pages/{page_id}", payload)
    return data


def status_page_delete(page_id):
    """Delete a status page."""
    _status, data = _get_client().delete(f"/api/status-pages/{page_id}")
    return data


# ---------------------------------------------------------------------------
# Maintenance Window (global / org-scoped)
# ---------------------------------------------------------------------------

def maintenance_window_get(window_id):
    """Get a maintenance window by ID."""
    _status, data = _get_client().get(f"/api/maintenance/{window_id}")
    return data


def maintenance_window_list():
    """List all maintenance windows."""
    _status, data = _get_client().get("/api/maintenance/")
    return data


def maintenance_window_create(name, start_time, end_time, **kwargs):
    """Create a maintenance window."""
    params = {"name": name, "start_time": start_time, "end_time": end_time}
    params.update(kwargs)
    payload = _build_payload(params, _MAINTENANCE_FIELDS)
    _status, data = _get_client().post("/api/maintenance/", payload)
    return data


def maintenance_window_update(window_id, **kwargs):
    """Update a maintenance window."""
    payload = _build_payload(kwargs, _MAINTENANCE_FIELDS)
    _status, data = _get_client().put(f"/api/maintenance/{window_id}", payload)
    return data


def maintenance_window_delete(window_id):
    """Delete a maintenance window."""
    _status, data = _get_client().delete(f"/api/maintenance/{window_id}")
    return data


# ---------------------------------------------------------------------------
# On-Call Schedule (org-scoped)
# ---------------------------------------------------------------------------

def oncall_schedule_get(org_id, schedule_id):
    """Get an on-call schedule by ID."""
    _status, data = _get_client().get(f"/api/organizations/{org_id}/oncall-schedules/{schedule_id}")
    return data


def oncall_schedule_list(org_id):
    """List on-call schedules in an organization."""
    _status, data = _get_client().get(f"/api/organizations/{org_id}/oncall-schedules")
    return data


def oncall_schedule_create(
    org_id,
    name,
    rotation_type,
    timezone=None,
    is_active=None,
    participants=None,
    rotation_start=None,
    rotation_end=None,
    rotation_length=None,
    rotation_unit=None,
):
    """Create an on-call schedule."""
    payload = _build_payload(
        {
            "name": name,
            "timezone": timezone,
            "rotation_type": rotation_type,
            "rotation_start": rotation_start,
            "rotation_end": rotation_end,
            "rotation_length": rotation_length,
            "rotation_unit": rotation_unit,
            "is_active": is_active,
            "participants": participants,
        },
        _ONCALL_FIELDS,
    )
    _status, data = _get_client().post(f"/api/organizations/{org_id}/oncall-schedules", payload)
    return data


def oncall_schedule_update(org_id, schedule_id, **kwargs):
    """Update an on-call schedule."""
    payload = _build_payload(kwargs, _ONCALL_FIELDS)
    _status, data = _get_client().put(f"/api/organizations/{org_id}/oncall-schedules/{schedule_id}", payload)
    return data


def oncall_schedule_delete(org_id, schedule_id):
    """Delete an on-call schedule."""
    _status, data = _get_client().delete(f"/api/organizations/{org_id}/oncall-schedules/{schedule_id}")
    return data


# ---------------------------------------------------------------------------
# Check SLO (check-scoped, no list)
# ---------------------------------------------------------------------------

def check_slo_get(check_id):
    """Get the SLO for a check."""
    _status, data = _get_client().get(f"/api/checks/{check_id}/slo")
    return data


def check_slo_create(check_id, sli_type, target_percentage, window_days, **kwargs):
    """Create an SLO for a check."""
    params = {"sli_type": sli_type, "target_percentage": target_percentage, "window_days": window_days}
    params.update(kwargs)
    payload = _build_payload(params, _SLO_FIELDS)
    _status, data = _get_client().post(f"/api/checks/{check_id}/slo", payload)
    return data


def check_slo_update(check_id, **kwargs):
    """Update the SLO for a check."""
    payload = _build_payload(kwargs, _SLO_FIELDS)
    _status, data = _get_client().put(f"/api/checks/{check_id}/slo", payload)
    return data


def check_slo_delete(check_id):
    """Delete the SLO for a check."""
    _status, data = _get_client().delete(f"/api/checks/{check_id}/slo")
    return data


# ---------------------------------------------------------------------------
# Team (org-scoped)
# ---------------------------------------------------------------------------

def team_list(org_id):
    """List teams."""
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

def service_list(org_id):
    """List services."""
    _status, data = _get_client().get(f"/api/organizations/{org_id}/services")
    return data


def service_get(org_id, service_id):
    """Get a service by ID."""
    _status, data = _get_client().get(f"/api/organizations/{org_id}/services/{service_id}")
    return data


def service_create(org_id, name, **kwargs):
    """Create a service; reconciles is_active=False via follow-up PUT with rollback."""
    client = _get_client()
    desired_active = kwargs.get("is_active")
    params = dict(kwargs)
    params["name"] = name
    payload = _build_payload(params, _SERVICE_CREATE_FIELDS)
    _status, created = client.post(f"/api/organizations/{org_id}/services", payload)
    if desired_active is not None and created.get("is_active") != desired_active:
        try:
            _status, created = client.put(
                f"/api/organizations/{org_id}/services/{created['id']}",
                {"is_active": desired_active},
            )
        except _APIError as put_err:
            try:
                client.delete(f"/api/organizations/{org_id}/services/{created['id']}")
            except _APIError as del_err:
                raise _APIError(
                    put_err.status_code,
                    (
                        f"Service {created['id']} was created, failed to apply is_active={desired_active} "
                        f"({put_err}), and rollback delete also failed ({del_err}). "
                        f"Reconcile or delete service id={created['id']} manually."
                    ),
                    put_err.detail,
                )
            raise _APIError(
                put_err.status_code,
                f"Failed to apply is_active={desired_active} after create ({put_err}); created service {created['id']} was rolled back.",
                put_err.detail,
            )
    return created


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
# Integration key (org-scoped; alert_timeout_seconds updatable via PATCH)
# ---------------------------------------------------------------------------

def integration_key_list(org_id):
    """List integration keys (includes revoked)."""
    _status, data = _get_client().get(f"/api/organizations/{org_id}/integration-keys")
    return data


def integration_key_create(
    org_id,
    name,
    escalation_policy_id,
    grouping_type=None,
    grouping_window_seconds=None,
    alert_timeout_seconds=None,
):
    """Create an integration key. The raw token is in the response under 'key' (shown once)."""
    payload = _build_payload(
        {
            "name": name,
            "escalation_policy_id": escalation_policy_id,
            "grouping_type": grouping_type,
            "grouping_window_seconds": grouping_window_seconds,
            "alert_timeout_seconds": alert_timeout_seconds,
        },
        _INTEGRATION_KEY_FIELDS,
    )
    _status, data = _get_client().post(f"/api/organizations/{org_id}/integration-keys", payload)
    return data


def integration_key_update(org_id, key_id, alert_timeout_seconds):
    """Update alert_timeout_seconds in place via PATCH without rotating the key token."""
    _status, data = _get_client().patch(
        f"/api/organizations/{org_id}/integration-keys/{key_id}",
        {"alert_timeout_seconds": alert_timeout_seconds},
    )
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

def lifecycle_watch_list(org_id):
    """List lifecycle watches."""
    _status, data = _get_client().get(f"/api/organizations/{org_id}/lifecycle-watches")
    return data


def lifecycle_watch_upsert(org_id, vendor, **kwargs):
    """Create or update a lifecycle watch (upsert by vendor+resource_type+platform+resource_id)."""
    params = dict(kwargs)
    params["vendor"] = vendor
    payload = _build_payload(params, _LIFECYCLE_FIELDS)
    _status, data = _get_client().post(f"/api/organizations/{org_id}/lifecycle-watches", payload)
    return data


def lifecycle_watch_delete(org_id, watch_id):
    """Delete a lifecycle watch."""
    _status, data = _get_client().delete(f"/api/organizations/{org_id}/lifecycle-watches/{watch_id}")
    return data


# ---------------------------------------------------------------------------
# Contact method (user-scoped)
# ---------------------------------------------------------------------------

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
    _status, data = _get_client().patch(f"/api/profile/contact-methods/{method_id}", payload)
    return data


def contact_method_delete(method_id):
    """Delete a contact method."""
    _status, data = _get_client().delete(f"/api/profile/contact-methods/{method_id}")
    return data


# ---------------------------------------------------------------------------
# Playbook (org-scoped, multi-stage)
# ---------------------------------------------------------------------------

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
    params = dict(kwargs)
    params["name"] = name
    params["trigger_type"] = trigger_type
    payload = _build_payload(params, _PLAYBOOK_FIELDS)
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
