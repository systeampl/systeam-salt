# Syschecks (SysTeam) — Salt Modules

SaltStack execution and state modules for managing Syschecks (SysTeam) monitoring resources.

> **Parity note:** the check module now mirrors the full `CheckCreate` contract —
> all 11 check types (`heartbeat`, `uptime`, `icmp`, `tcp`, `udp`, `dns`, `ftp`,
> `database`, `mail`, `api_scenario`, `oidc`) plus HTTP
> auth/headers/body/content-match/form-login, DNS-advanced, FTP creds, database,
> full mail SMTP/IMAP/POP3, `runbook_url`, list/JSON fields, and write-only
> secrets (kept out of drift detection). `maintenance_window` carries
> `organization_id` + `recurrence_pattern`.

## Installation

### Manual

Copy modules to your Salt file roots:

```bash
cp _modules/systeam_monitoring.py /srv/salt/_modules/
cp _states/systeam_monitoring.py /srv/salt/_states/
salt '*' saltutil.sync_all
```

### GitFS

Add the repository as a GitFS remote in your Salt master config:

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
| Integration Key | `integration_key_present`, `integration_key_absent` | `integration_key_list`, `integration_key_create`, `integration_key_delete` |
| Playbook | `playbook_present`, `playbook_absent` | `playbook_get`, `playbook_list`, `playbook_create`, `playbook_update`, `playbook_delete` |
| Lifecycle Watch | `lifecycle_watch_present`, `lifecycle_watch_absent` | `lifecycle_watch_list`, `lifecycle_watch_upsert`, `lifecycle_watch_delete` |
| Contact Method | `contact_method_present`, `contact_method_absent` | `contact_method_list`, `contact_method_create`, `contact_method_update`, `contact_method_delete` |
| Agent Registration Token | - | `agent_registration_token_create` |

## Usage

### State Module

```yaml
# Project
production-project:
  systeam_monitoring.project_present:
    - name: Production
    - organization_id: 1
    - description: Production services

# HTTP check
api-health:
  systeam_monitoring.check_present:
    - name: API Health
    - type: http
    - project_id: 1
    - url: https://api.example.com/health
    - interval: 60
    - is_active: true

# Database check (write-only password — sent on create, not diffed)
primary-postgres:
  systeam_monitoring.check_present:
    - name: Primary Postgres
    - type: database
    - project_id: 1
    - db_type: postgresql
    - db_host: db.internal
    - db_port: 5432
    - db_username: monitor
    - db_password: {{ pillar['db_password'] }}
    - db_ssl_enabled: true
    - runbook_url: https://wiki.example.com/runbooks/postgres

# Recurring maintenance window (org-scoped)
weekly-maint:
  systeam_monitoring.maintenance_window_present:
    - name: Weekly DB Maintenance
    - start_time: "2026-03-01T02:00:00"
    - end_time: "2026-06-01T02:00:00"
    - organization_id: 1
    - is_recurring: true
    - recurrence_pattern:
        type: weekly
        days: [0, 6]
        time: "02:00"
        duration_minutes: 120

# Notification channel
slack-alerts:
  systeam_monitoring.notification_channel_present:
    - name: Slack Alerts
    - channel_type: slack
    - config:
        webhook_url: https://hooks.slack.com/services/xxx
    - is_active: true

# SLO
api-availability-slo:
  systeam_monitoring.check_slo_present:
    - name: API Availability
    - check_id: 1
    - sli_type: availability
    - target_percentage: 99.9
    - window_days: 30
```

### Execution Module

```bash
# List projects
salt '*' systeam_monitoring.project_list 1

# Get organization by slug
salt '*' systeam_monitoring.organization_get_by_slug my-org

# Create a check
salt '*' systeam_monitoring.check_create name="Ping Google" type=ping project_id=1 host=google.com

# Delete a check
salt '*' systeam_monitoring.check_delete 42
```

## Testing

```bash
pip install pytest
python -m pytest tests/ -v
```
