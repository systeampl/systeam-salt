"""Shared HTTP redirect handling, field contracts, and diff/redaction helpers for systeam_monitoring."""

from datetime import datetime, timezone
from urllib.request import HTTPRedirectHandler, Request

MASKED_SECRET_VALUE = "******"

TIME_FIELDS = ("start_time", "end_time", "rotation_start", "rotation_end")

REDACTED_CHANGE_KEYS = frozenset({
    "key",
    "token",
    "config",
    "auth_password",
    "auth_bearer_token",
    "ftp_password",
    "db_password",
    "api_scenario_secrets",
    "http_headers",
    "http_form_login_data",
})

# ---------------------------------------------------------------------------
# Field contracts (pinned to .syschecks-contract.json)
# ---------------------------------------------------------------------------

PROJECT_FIELDS = ("name", "description", "access_control_enabled")

CHECK_SECRET_FIELDS = (
    "auth_password",
    "auth_bearer_token",
    "ftp_password",
    "db_password",
    "api_scenario_secrets",
)

CHECK_UPDATE_ONLY_FIELDS = (
    "dns_change_detection_enabled",
    "dns_change_alert_channel_ids",
    "dns_dnssec_enabled",
)

CHECK_FIELDS = (
    # owner_user_id is create-only (superadmin); accepted on create, ignored on update.
    "name", "type", "project_id", "owner_user_id",
    "description", "is_active", "interval",
    "grace_period", "timeout", "url", "host", "port", "ping_count",
    "ssl_verify", "alert_after_failures", "geo_monitoring_enabled",
    "geo_excluded_locations", "flap_detection_enabled", "flap_threshold",
    "flap_window_minutes", "pagespeed_enabled", "pagespeed_interval",
    "pagespeed_budget_score", "pagespeed_budget_load_ms",
    "pagespeed_budget_size_kb", "pagespeed_excluded_locations",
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
    "content_match_selector", "content_match_extract", "content_match_attribute",
    "content_change_enabled", "content_change_severity", "content_ignore_patterns",
    "geo_content_consistency_enabled", "bot_ua_comparison_enabled", "bot_ua_interval",
    "http_form_login_enabled", "http_form_login_url", "http_form_login_data",
    "http_form_login_success_text", "http_form_check_after_login_url",
    "response_assertions",
    # DNS advanced
    "dns_soa_alert_on_change", "dns_expected_ips", "dns_hijack_alert_enabled",
    "dns_hijack_alert_channel_ids", "dns_txt_monitoring_enabled",
    "dns_dkim_selector", "dns_multi_record_enabled", "dns_records_config",
    "dns_change_detection_enabled", "dns_change_alert_channel_ids", "dns_dnssec_enabled",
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

CHECK_CREATE_FIELDS = tuple(f for f in CHECK_FIELDS if f not in CHECK_UPDATE_ONLY_FIELDS)
CHECK_COMPARE_FIELDS = tuple(
    f for f in CHECK_FIELDS if f != "owner_user_id" and f not in CHECK_SECRET_FIELDS
)

CHANNEL_FIELDS = ("name", "channel_type", "config", "is_active", "organization_id")
ESCALATION_FIELDS = ("name", "is_active", "reminder_interval_minutes", "steps")
STATUS_PAGE_FIELDS = (
    "name", "slug", "description", "is_public", "custom_domain",
    "logo_url", "accent_color", "theme", "show_inbound_incidents",
    "inbound_min_severity", "check_ids", "organization_id", "is_active",
)
STATUS_PAGE_COMPARE_FIELDS = tuple(f for f in STATUS_PAGE_FIELDS if f != "organization_id")

MAINTENANCE_FIELDS = (
    "name", "description", "start_time", "end_time", "timezone",
    "organization_id", "check_ids", "project_ids", "is_recurring",
    "recurrence_pattern", "is_active", "show_on_status_page",
    "notify_before_minutes",
)
ONCALL_FIELDS = (
    "name", "timezone", "rotation_type", "rotation_start", "rotation_end",
    "rotation_length", "rotation_unit", "is_active", "participants",
)
ONCALL_SCALAR_FIELDS = (
    "name", "timezone", "rotation_type", "rotation_start", "rotation_end",
    "rotation_length", "rotation_unit", "is_active",
)
SLO_FIELDS = (
    "sli_type", "target_percentage", "window_days", "latency_threshold_ms",
    "is_active", "notify_on_budget_warn", "budget_warn_pct",
    "notify_on_budget_exhausted", "burn_rate_alert_enabled",
    "burn_rate_threshold", "burn_rate_window_minutes",
)
TEAM_FIELDS = ("name", "slug", "description")
TEAM_UPDATE_FIELDS = ("name", "description")
SERVICE_CREATE_FIELDS = (
    "name", "description", "repo_url", "docs_url", "owner_team_id",
    "escalation_policy_id", "tier", "notification_channel_ids",
    "slack_channel", "metadata_json",
)
SERVICE_FIELDS = SERVICE_CREATE_FIELDS + ("is_active",)
SERVICE_COMPARE_FIELDS = (
    "name", "description", "repo_url", "docs_url", "owner_team_id",
    "escalation_policy_id", "tier", "slack_channel", "metadata_json", "is_active",
)
INTEGRATION_KEY_FIELDS = (
    "name", "escalation_policy_id", "grouping_type",
    "grouping_window_seconds", "alert_timeout_seconds",
)
LIFECYCLE_FIELDS = (
    "vendor", "platform", "resource_id", "resource_type",
    "notify_on_new", "notify_90d", "notify_30d", "notify_7d", "channel_ids",
)
CONTACT_METHOD_CREATE_FIELDS = ("kind", "value", "label")
CONTACT_METHOD_UPDATE_FIELDS = ("label", "enabled")
PLAYBOOK_FIELDS = (
    "name", "description", "trigger_type", "trigger_conditions",
    "service_id", "suppress_default_notifications", "is_active", "steps",
)


# ---------------------------------------------------------------------------
# HTTP helpers
# ---------------------------------------------------------------------------

class MethodPreservingRedirectHandler(HTTPRedirectHandler):
    """Preserve HTTP method and body across FastAPI 307/308 trailing-slash redirects."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if code in (307, 308):
            return Request(
                newurl,
                data=req.data,
                headers=dict(req.header_items()),
                method=req.get_method(),
            )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class APIError(Exception):
    def __init__(self, status_code, message, detail=None):
        self.status_code = status_code
        self.message = message
        self.detail = detail
        super().__init__(f"API error {status_code}: {message}")

    def is_not_found(self):
        return self.status_code == 404


# ---------------------------------------------------------------------------
# Payload, UTC instant, masked-config, and secret-redaction helpers
# ---------------------------------------------------------------------------

def build_payload(params, fields):
    """Build a JSON-safe dict from *params*, keeping only *fields* that are not None."""
    payload = {}
    for field in fields:
        if field in params and params[field] is not None:
            payload[field] = params[field]
    return payload


def has_differences(current, desired, fields):
    """Return True when *current* and *desired* differ on any of *fields*."""
    for field in fields:
        if field in desired and desired[field] is not None:
            if current.get(field) != desired[field]:
                return True
    return False


def parse_instant(value):
    if value is None:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return value
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def field_differs(field, current_val, desired_val):
    if field in TIME_FIELDS:
        return parse_instant(current_val) != parse_instant(desired_val)
    return current_val != desired_val


def config_differ(existing_cfg, desired_cfg):
    """Compare notification channel config dicts while ignoring backend-masked '******' values."""
    if desired_cfg is None:
        return False
    cur = existing_cfg if isinstance(existing_cfg, dict) else {}
    for k, desired_val in desired_cfg.items():
        if k not in cur:
            return True
        cur_val = cur.get(k)
        if cur_val == MASKED_SECRET_VALUE:
            continue
        if cur_val != desired_val:
            return True
    for k, cur_val in cur.items():
        if k not in desired_cfg and cur_val != MASKED_SECRET_VALUE:
            return True
    return False


def merge_server_masked_secrets(existing_cfg, desired_cfg):
    """Preserve server-generated masked secrets (e.g. webhook signing_secret) on PUT."""
    if not isinstance(desired_cfg, dict):
        return desired_cfg
    merged = dict(desired_cfg)
    if isinstance(existing_cfg, dict):
        for k, v in existing_cfg.items():
            if k not in merged and v == MASKED_SECRET_VALUE:
                merged[k] = MASKED_SECRET_VALUE
    return merged


def redact_record(record):
    """Return a shallow copy of *record* with sensitive fields replaced by '<redacted>'."""
    if not isinstance(record, dict):
        return record
    redacted = {}
    for k, v in record.items():
        if k in REDACTED_CHANGE_KEYS and v is not None:
            redacted[k] = "<redacted>"
        else:
            redacted[k] = v
    return redacted


def redact_changes(changes):
    """Redact sensitive fields inside Salt state changes={'old': ..., 'new': ...}."""
    if not isinstance(changes, dict):
        return changes
    out = {}
    for k, v in changes.items():
        if k in ("old", "new") and isinstance(v, dict):
            out[k] = redact_record(v)
        else:
            out[k] = v
    return out


def make_result(name, result, comment, changes=None):
    return {
        "name": name,
        "result": result,
        "comment": comment,
        "changes": redact_changes(changes) if changes else {},
    }


def normalize_list_of_dicts(items, sort_key):
    cleaned = [{k: v for k, v in item.items() if v is not None} for item in (items or [])]
    return sorted(cleaned, key=lambda x: x.get(sort_key, 0))


def lists_differ(current, desired, sort_key):
    """Compare lists of dicts on desired keys only (ignoring server-assigned extra keys)."""
    if current is None and desired is None:
        return False
    if current is None or desired is None:
        return True
    cur = normalize_list_of_dicts(current, sort_key)
    des = normalize_list_of_dicts(desired, sort_key)
    if len(cur) != len(des):
        return True
    for c, d in zip(cur, des):
        for key, val in d.items():
            if c.get(key) != val:
                return True
    return False


def find_by_name(items, name):
    for item in (items or []):
        if item.get("name") == name:
            return item
    return None


def state_has_changes(current, desired, fields):
    for field in fields:
        if field not in desired or desired[field] is None:
            continue
        if field_differs(field, current.get(field), desired[field]):
            return True
    return False


def build_update_kwargs(current, desired, fields):
    kwargs = {}
    for field in fields:
        if field not in desired or desired[field] is None:
            continue
        if field_differs(field, current.get(field), desired[field]):
            kwargs[field] = desired[field]
    return kwargs


def normalize_pb_step(s):
    return {
        "step_order": s.get("step_order"),
        "name": s.get("name"),
        "action_type": s.get("action_type"),
        "config": s.get("config") or {},
        "conditions": s.get("conditions"),
        "parallel_group": s.get("parallel_group"),
        "is_manual": bool(s.get("is_manual", False)),
        "timeout_seconds": s.get("timeout_seconds", 30),
    }


def service_channels_differ(existing, desired_ids):
    if desired_ids is None:
        return False
    current_ids = sorted(ch.get("id") for ch in (existing.get("notification_channels") or []))
    return current_ids != sorted(desired_ids)
