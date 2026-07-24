# Demo state: the resources added for parity. Apply with:
#   salt-call --local --file-root=<repo>/salt-modules state.apply demo
# Run twice — the second run reports 0 changes (idempotent).
# Creds come from pillar `systeam:{api_url,api_token}` or env SYSTEAM_API_*.

sre-team:
  systeam_monitoring.team_present:
    - organization_id: 1
    - description: Site reliability

billing-service:
  systeam_monitoring.service_present:
    - organization_id: 1
    - tier: P1
    - escalation_policy_id: 131

openai-lifecycle:
  systeam_monitoring.lifecycle_watch_present:
    - organization_id: 1
    - vendor: openai
    - resource_type: ai_model

grafana-key:
  systeam_monitoring.integration_key_present:
    - organization_id: 1
    - escalation_policy_id: 131

sev1-playbook:
  systeam_monitoring.playbook_present:
    - organization_id: 1
    - trigger_type: inbound_incident_created
    - trigger_conditions: {severity: critical}
    - steps:
        - {step_order: 1, name: Set P1, action_type: set_priority, config: {priority: P1}}
        - {step_order: 2, name: War room, action_type: setup_war_room, config: {auto_invite: true}}
