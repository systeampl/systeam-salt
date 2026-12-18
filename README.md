# SysChecks (SysTeam) - Salt Modules

SaltStack execution and state modules for managing SysChecks monitoring, on-call, playbook, and status page resources.

> **Parity note (v0.5.0):** All 14 CRUD resources (plus `agent_registration_token`
> and `organization_get_by_slug`) have 100% write-field parity with the pinned curated
> SysChecks OpenAPI contract (`.syschecks-contract.json`), verified by
> `tests/test_v050_parity_and_contracts.py`. Module names remain `systeam_monitoring`
> for backwards compatibility.

## Installation

### Manual

Copy the shared helper, execution module, and state module to your Salt file roots:

```bash
cp _utils/systeam_monitoring_common.py /srv/salt/_utils/
cp _modules/systeam_monitoring.py /srv/salt/_modules/
cp _states/systeam_monitoring.py /srv/salt/_states/
salt '*' saltutil.sync_all
```

### GitFS

Add the repository as a GitFS remote in your Salt master config (GitFS syncs `_utils/`, `_modules/`, and `_states/` automatically):

```yaml
gitfs_remotes:
  - https://github.com/systeampl/systeam-salt.git:
    - mountpoint: salt://
```

## Configuration

Set credentials in pillar:

```yaml
systeam:
  api_url: https://syschecks.com
  api_token: pat_xxxxx
```

Or via environment variables `SYSTEAM_API_URL` and `SYSTEAM_API_TOKEN`.

## Resources

| Resource | State functions | Execution functions |
|---|---|---|
| Organization | - | `organization_get_by_slug` |
| Project | `project_present`, `project_absent` | `project_get`, `project_list`, `project_create`, `project_update`, `project_delete` |
| Check | `check_present`, `check_absent` | `check_get`, `check_list`, `check_create`, `check_update`, `check_delete` |
| Notification Channel | `notification_channel_present`, `notification_channel_absent` | `notification_channel_get`, `notification_channel_list`, `notification_channel_create`, `notification_channel_update`, `notification_channel_delete` |
| Escalation Policy | `escalation_policy_present`, `escalation_policy_absent` | `escalation_policy_get`, `escalation_policy_list`, `escalation_policy_create`, `escalation_policy_update`, `escalation_policy_delete` |
| Status Page | `status_page_present`, `status_page_absent` | `status_page_get`, `status_page_list`, `status_page_create`, `status_page_update`, `status_page_delete` |
| Maintenance Window | `maintenance_window_present`, `maintenance_window_absent` | `maintenance_window_get`, `maintenance_window_list`, `maintenance_window_create`, `maintenance_window_update`, `maintenance_window_delete` |
| On-Call Schedule | `oncall_schedule_present`, `oncall_schedule_absent` | `oncall_schedule_get`, `oncall_schedule_list`, `oncall_schedule_create`, `oncall_schedule_update`, `oncall_schedule_delete` |
| Check SLO | `check_slo_present`, `check_slo_absent` | `check_slo_get`, `check_slo_create`, `check_slo_update`, `check_slo_delete` |
| Team | `team_present`, `team_absent` | `team_get`, `team_list`, `team_create`, `team_update`, `team_delete` |
| Service | `service_present`, `service_absent` | `service_get`, `service_list`, `service_create`, `service_update`, `service_delete` |
| Integration Key | `integration_key_present`, `integration_key_absent` | `integration_key_list`, `integration_key_create`, `integration_key_update`, `integration_key_delete` |
| Playbook | `playbook_present`, `playbook_absent` | `playbook_get`, `playbook_list`, `playbook_create`, `playbook_update`, `playbook_delete` |
| Lifecycle Watch | `lifecycle_watch_present`, `lifecycle_watch_absent` | `lifecycle_watch_list`, `lifecycle_watch_upsert`, `lifecycle_watch_delete` |
| Contact Method | `contact_method_present`, `contact_method_absent` | `contact_method_list`, `contact_method_create`, `contact_method_update`, `contact_method_delete` |
| Agent Registration Token | - | `agent_registration_token_create` |

## Security Notes

- State `changes` dicts (`old`/`new`) automatically redact sensitive keys (`key`, `token`, `config`, `auth_password`, `auth_bearer_token`, `ftp_password`, `db_password`, `api_scenario_secrets`, `http_headers`, `http_form_login_data`) to `<redacted>`.
- `notification_channel_present` handles backend-masked (`******`) secret values and server-generated webhook `signing_secret` without causing perpetual drift; pass `force_secret_update: true` to rotate secrets.

## Status Page Check Names

`status_page_present` accepts `check_names` (resolved to IDs within `organization_id`), `check_ids`, or both (merged and deduplicated in order):

```yaml
public_status:
  systeam_monitoring.status_page_present:
    - name: Public Status
    - slug: public-status
    - organization_id: 1
    - check_names:
        - API Health
        - Web Frontend
```

Ambiguous names (matching more than one check) always fail closed; missing names fail closed in normal runs and return `result: None` in `test=True` dry-run mode.

## Learn more

[SysChecks](https://syschecks.com) is uptime monitoring, status pages and on-call in one platform.

- [Infrastructure as code with SysChecks: Terraform/OpenTofu, Pulumi, Salt](https://syschecks.com/docs/iac)
- [API reference](https://syschecks.com/docs/api)
- [Uptime and API monitoring from 17 locations](https://syschecks.com/features/multi-location-monitoring)
- [Status pages](https://syschecks.com/features/status-pages)
- [On-call, escalations and incident management](https://syschecks.com/features/incident-management)
- [SLA / SLO reporting](https://syschecks.com/docs/sla-slo)
- [AI model deprecation and shutdown dates](https://syschecks.com/ai-model-shutdowns)
- [Pricing](https://syschecks.com/pricing)

## Testing

```bash
pip install pytest
python -m pytest tests/ -v
```
