# Changelog

All notable changes to `systeampl/systeam-salt` are documented in this file.

## [0.5.2] - 2026-12-12

### Added
- `status_page_present` now accepts `check_names` (in addition to `check_ids`, or merged and deduplicated with `check_ids` in order). Names are resolved via paginated `check_list(org_id=organization_id, limit=500, offset=...)`; ambiguous names always fail closed, and missing names fail closed in normal runs (returning `result=None` in `test=True` dry-run mode).
- `check_list` execution function now supports optional `org_id`, `limit`, and `offset` query parameters (backwards-compatible with `project_id`).

## [0.5.1] - 2026-12-12

### Fixed
- Create and list calls for checks, notification channels, status pages and maintenance windows use the canonical trailing-slash collection paths (`/api/<name>/`), avoiding unnecessary 307 redirects on create/list calls.

## [0.5.0] - 2026-12-11

### Added
- 100% write-field parity with the pinned curated SysChecks OpenAPI contract (`.syschecks-spec.json` and `.syschecks-contract.json`, backend SHA `092977b31a4501727e6a0468b4`):
  - Ported all monorepo `salt-modules` commits from Sep-Dec 2026 (content-change detection, DOM selector assertions, `geo_content_consistency_enabled`, `bot_ua_comparison_enabled`, `bot_ua_interval`, server-default `geo_monitoring_enabled=None`, UTC instant comparison for maintenance windows).
  - `check`: `geo_excluded_locations`, `flap_detection_enabled`, `flap_threshold`, `flap_window_minutes`, `pagespeed_enabled`, `pagespeed_interval` (no client default), `pagespeed_budget_score`, `pagespeed_budget_load_ms`, `pagespeed_budget_size_kb`, `pagespeed_excluded_locations`, `dns_change_detection_enabled`, `dns_change_alert_channel_ids`, `dns_dnssec_enabled`.
  - `escalation_policy`: `reminder_interval_minutes`.
  - `integration_key`: `alert_timeout_seconds` plus new `integration_key_update` execution function (`PATCH`) and in-place update support in `integration_key_present` without rotating the one-time token.
  - `maintenance_window`: `show_on_status_page`, `notify_before_minutes`.
  - `oncall_schedule`: `rotation_start`, `rotation_end` (UTC-instant idempotent comparison), `rotation_length`, `rotation_unit`, nullable `participants[].user_id` + `pending_membership_id`.
  - `playbook`: `is_active`.
  - `service`: `is_active` (with post-create PUT + rollback when `is_active=False`), `metadata_json`, `slack_channel`, plus idempotent `notification_channel_ids` comparison.
  - `status_page`: `accent_color`, `theme`, `show_inbound_incidents`, `inbound_min_severity`.
  - `notification_channel`: `force_secret_update` and mask-aware diffing ignoring backend-redacted (`******`) secret values including server-generated webhook `signing_secret` (preserved on PUT).
- Extracted shared helper module `_utils/systeam_monitoring_common.py` (keeps all Python files under 800 lines). **Manual install note:** copy `_utils/systeam_monitoring_common.py` into `/srv/salt/_utils/` alongside `_modules/` and `_states/` (GitFS syncs `_utils/` automatically via `saltutil.sync_all`).
- Added `.github/workflows/ci.yml` and offline schema-parity, redaction, rollback, and hygiene contract tests (`tests/test_v050_parity_and_contracts.py`).

### Fixed
- HTTP client now preserves POST/PUT/PATCH methods and request bodies across FastAPI `307`/`308` trailing-slash redirects via `MethodPreservingRedirectHandler`.
- `status_page`: pass `organization_id` in create/update payloads and scope `status_page_list(organization_id=...)` queries (previously created personal status pages with `organization_id=NULL`).
- `check_create`: reconcile update-only DNS fields (`dns_change_detection_enabled`, `dns_change_alert_channel_ids`, `dns_dnssec_enabled`) via follow-up `PUT` after `POST` with automatic `DELETE` rollback on failure.

### Security
- State `changes` dicts (`old`/`new`) now automatically redact sensitive fields (`key`, `token`, `config`, `auth_password`, `auth_bearer_token`, `ftp_password`, `db_password`, `api_scenario_secrets`, `http_headers`, `http_form_login_data`) to `<redacted>` so Salt stdout and job caches never leak credentials or one-time tokens.
