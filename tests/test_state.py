"""Unit tests for systeam_monitoring Salt state module."""

import importlib
import sys
import os

import pytest

# Import the state module under a distinct name to avoid collision with the
# execution module already on sys.path from test_execution.py.
_states_dir = os.path.join(os.path.dirname(__file__), "..", "_states")
_spec = importlib.util.spec_from_file_location(
    "systeam_monitoring_state",
    os.path.join(_states_dir, "systeam_monitoring.py"),
)
state_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(state_mod)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def mock_salt_dunders(monkeypatch):
    monkeypatch.setattr(state_mod, "__opts__", {"test": False}, raising=False)
    monkeypatch.setattr(state_mod, "__salt__", {}, raising=False)


# ---------------------------------------------------------------------------
# Helper tests
# ---------------------------------------------------------------------------

class TestNormalizeListOfDicts:
    def test_strips_none_values(self):
        items = [{"a": 1, "b": None, "pos": 0}]
        result = state_mod._normalize_list_of_dicts(items, "pos")
        assert result == [{"a": 1, "pos": 0}]

    def test_sorts_by_key(self):
        items = [{"pos": 2, "x": "b"}, {"pos": 1, "x": "a"}]
        result = state_mod._normalize_list_of_dicts(items, "pos")
        assert result[0]["pos"] == 1
        assert result[1]["pos"] == 2

    def test_empty_list(self):
        assert state_mod._normalize_list_of_dicts([], "pos") == []

    def test_none_input(self):
        assert state_mod._normalize_list_of_dicts(None, "pos") == []


class TestListsDiffer:
    def test_same_lists(self):
        a = [{"pos": 1, "user_id": 10}, {"pos": 2, "user_id": 20}]
        b = [{"pos": 1, "user_id": 10}, {"pos": 2, "user_id": 20}]
        assert state_mod._lists_differ(a, b, "pos") is False

    def test_different_lists(self):
        a = [{"pos": 1, "user_id": 10}]
        b = [{"pos": 1, "user_id": 99}]
        assert state_mod._lists_differ(a, b, "pos") is True

    def test_both_none(self):
        assert state_mod._lists_differ(None, None, "pos") is False

    def test_one_none(self):
        assert state_mod._lists_differ(None, [{"pos": 1}], "pos") is True
        assert state_mod._lists_differ([{"pos": 1}], None, "pos") is True


# ---------------------------------------------------------------------------
# Project
# ---------------------------------------------------------------------------

class TestProjectPresent:
    def test_creates_when_missing(self, monkeypatch):
        salt_fns = {
            "systeam_monitoring.project_list": lambda org_id: [],
            "systeam_monitoring.project_create": lambda org_id, **kw: {
                "id": 10, "name": kw["name"], "description": kw.get("description")
            },
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.project_present("MyProject", organization_id=1, description="desc")
        assert ret["result"] is True
        assert "created" in ret["comment"]
        assert ret["changes"]["new"]["id"] == 10

    def test_noop_when_up_to_date(self, monkeypatch):
        existing = [{"id": 10, "name": "MyProject", "description": "desc",
                     "access_control_enabled": False}]
        salt_fns = {
            "systeam_monitoring.project_list": lambda org_id: existing,
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.project_present("MyProject", organization_id=1, description="desc")
        assert ret["result"] is True
        assert "up to date" in ret["comment"]
        assert ret["changes"] == {}

    def test_updates_when_changed(self, monkeypatch):
        existing = [{"id": 10, "name": "MyProject", "description": "old",
                     "access_control_enabled": False}]
        salt_fns = {
            "systeam_monitoring.project_list": lambda org_id: existing,
            "systeam_monitoring.project_update": lambda org_id, pid, **kw: {
                "id": 10, "name": "MyProject", "description": "new"
            },
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.project_present("MyProject", organization_id=1, description="new")
        assert ret["result"] is True
        assert "updated" in ret["comment"]
        assert ret["changes"]["new"]["description"] == "new"

    def test_test_mode_create(self, monkeypatch):
        monkeypatch.setattr(state_mod, "__opts__", {"test": True}, raising=False)
        salt_fns = {
            "systeam_monitoring.project_list": lambda org_id: [],
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.project_present("MyProject", organization_id=1)
        assert ret["result"] is None
        assert "would be created" in ret["comment"]

    def test_test_mode_update(self, monkeypatch):
        monkeypatch.setattr(state_mod, "__opts__", {"test": True}, raising=False)
        existing = [{"id": 10, "name": "MyProject", "description": "old",
                     "access_control_enabled": False}]
        salt_fns = {
            "systeam_monitoring.project_list": lambda org_id: existing,
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.project_present("MyProject", organization_id=1, description="new")
        assert ret["result"] is None
        assert "would be updated" in ret["comment"]


class TestProjectAbsent:
    def test_deletes_when_exists(self, monkeypatch):
        existing = [{"id": 10, "name": "MyProject"}]
        deleted = []
        salt_fns = {
            "systeam_monitoring.project_list": lambda org_id: existing,
            "systeam_monitoring.project_delete": lambda org_id, pid: deleted.append(pid),
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.project_absent("MyProject", organization_id=1)
        assert ret["result"] is True
        assert "deleted" in ret["comment"]
        assert deleted == [10]

    def test_noop_when_missing(self, monkeypatch):
        salt_fns = {
            "systeam_monitoring.project_list": lambda org_id: [],
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.project_absent("MyProject", organization_id=1)
        assert ret["result"] is True
        assert "already absent" in ret["comment"]

    def test_test_mode_delete(self, monkeypatch):
        monkeypatch.setattr(state_mod, "__opts__", {"test": True}, raising=False)
        existing = [{"id": 10, "name": "MyProject"}]
        salt_fns = {
            "systeam_monitoring.project_list": lambda org_id: existing,
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.project_absent("MyProject", organization_id=1)
        assert ret["result"] is None
        assert "would be deleted" in ret["comment"]


# ---------------------------------------------------------------------------
# Check
# ---------------------------------------------------------------------------

class TestCheckPresent:
    def test_creates_when_missing(self, monkeypatch):
        salt_fns = {
            "systeam_monitoring.check_list": lambda project_id=None: [],
            "systeam_monitoring.check_create": lambda n, t, pid, **kw: {
                "id": 100, "name": n, "type": t, "project_id": pid
            },
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.check_present("Web Check", type="http", project_id=5,
                                      url="https://example.com")
        assert ret["result"] is True
        assert "created" in ret["comment"]
        assert ret["changes"]["new"]["id"] == 100

    def test_noop_when_up_to_date(self, monkeypatch):
        existing = [{"id": 100, "name": "Web Check", "type": "http", "project_id": 5,
                     "is_active": True, "interval": 60, "grace_period": 60,
                     "timeout": 10, "url": "https://example.com", "ping_count": 3,
                     "ssl_verify": True, "alert_after_failures": 1,
                     "geo_monitoring_enabled": False, "traceroute_on_timeout": True}]
        salt_fns = {
            "systeam_monitoring.check_list": lambda project_id=None: existing,
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.check_present("Web Check", type="http", project_id=5,
                                      url="https://example.com")
        assert ret["result"] is True
        assert "up to date" in ret["comment"]

    def test_passes_new_fields_through_kwargs(self, monkeypatch):
        captured = {}

        def _create(n, t, pid, **kw):
            captured.update(kw)
            return {"id": 101, "name": n, "type": t, "project_id": pid}

        salt_fns = {
            "systeam_monitoring.check_list": lambda project_id=None: [],
            "systeam_monitoring.check_create": _create,
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.check_present(
            "DB Check", type="database", project_id=5,
            db_type="postgresql", db_host="db.local", db_password="s3cret",
            runbook_url="https://wiki/db", expected_status_codes=[200],
        )
        assert ret["result"] is True
        # New fields (incl. write-only secret) reach the create call via **kwargs.
        assert captured["db_host"] == "db.local"
        assert captured["db_password"] == "s3cret"
        assert captured["runbook_url"] == "https://wiki/db"
        assert captured["expected_status_codes"] == [200]

    def test_secret_only_change_is_noop(self, monkeypatch):
        # Existing check matches all compared fields; the API never returns the
        # secret, so supplying a new password must NOT trigger an update.
        existing = [{"id": 100, "name": "Web Check", "type": "http", "project_id": 5,
                     "is_active": True, "interval": 60, "grace_period": 60,
                     "timeout": 10, "url": "https://example.com", "ping_count": 3,
                     "ssl_verify": True, "alert_after_failures": 1,
                     "geo_monitoring_enabled": False, "traceroute_on_timeout": True}]
        salt_fns = {
            "systeam_monitoring.check_list": lambda project_id=None: existing,
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.check_present("Web Check", type="http", project_id=5,
                                      url="https://example.com", auth_password="newpass")
        assert ret["result"] is True
        assert "up to date" in ret["comment"]

    def test_force_secret_update_rotates(self, monkeypatch):
        # force_secret_update must push the rotated secret even when nothing else
        # changed; the secret is injected into the update payload.
        existing = [{"id": 100, "name": "Web Check", "type": "http", "project_id": 5,
                     "is_active": True, "interval": 60, "grace_period": 60,
                     "timeout": 10, "url": "https://example.com", "ping_count": 3,
                     "ssl_verify": True, "alert_after_failures": 1,
                     "geo_monitoring_enabled": False, "traceroute_on_timeout": True}]
        captured = {}

        def _update(check_id, **kw):
            captured.update(kw)
            captured["_id"] = check_id
            return {"id": check_id}

        salt_fns = {
            "systeam_monitoring.check_list": lambda project_id=None: existing,
            "systeam_monitoring.check_update": _update,
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.check_present("Web Check", type="http", project_id=5,
                                      url="https://example.com",
                                      auth_password="rotated", force_secret_update=True)
        assert ret["result"] is True
        assert "updated" in ret["comment"]
        assert captured["_id"] == 100
        assert captured["auth_password"] == "rotated"


class TestCheckAbsent:
    def test_deletes_when_exists(self, monkeypatch):
        existing = [{"id": 100, "name": "Web Check"}]
        deleted = []
        salt_fns = {
            "systeam_monitoring.check_list": lambda project_id=None: existing,
            "systeam_monitoring.check_delete": lambda cid: deleted.append(cid),
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.check_absent("Web Check", project_id=5)
        assert ret["result"] is True
        assert "deleted" in ret["comment"]
        assert deleted == [100]


# ---------------------------------------------------------------------------
# Notification Channel
# ---------------------------------------------------------------------------

class TestNotificationChannelPresent:
    def test_creates_when_missing(self, monkeypatch):
        cfg = {"webhook_url": "https://hooks.slack.com/xxx"}
        salt_fns = {
            "systeam_monitoring.notification_channel_list": lambda: [],
            "systeam_monitoring.notification_channel_create": lambda n, ct, c, oid, **kw: {
                "id": 20, "name": n, "channel_type": ct
            },
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.notification_channel_present("Slack Ops", channel_type="slack",
                                                     config=cfg, organization_id=1)
        assert ret["result"] is True
        assert "created" in ret["comment"]
        assert ret["changes"]["new"]["id"] == 20


# ---------------------------------------------------------------------------
# Escalation Policy
# ---------------------------------------------------------------------------

class TestEscalationPolicyPresent:
    def test_creates_with_steps(self, monkeypatch):
        steps = [{"step_order": 1, "delay_minutes": 5, "target_type": "user", "target_user_id": 1}]
        salt_fns = {
            "systeam_monitoring.escalation_policy_list": lambda org_id: [],
            "systeam_monitoring.escalation_policy_create": lambda org_id, **kw: {
                "id": 5, "name": kw["name"], "steps": kw.get("steps", [])
            },
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.escalation_policy_present("Critical", organization_id=1, steps=steps)
        assert ret["result"] is True
        assert "created" in ret["comment"]
        assert ret["changes"]["new"]["steps"] == steps

    def test_detects_step_changes(self, monkeypatch):
        old_steps = [{"step_order": 1, "delay_minutes": 5, "target_type": "user", "target_user_id": 1}]
        new_steps = [{"step_order": 1, "delay_minutes": 10, "target_type": "user", "target_user_id": 1}]
        existing = [{"id": 5, "name": "Critical", "is_active": True, "steps": old_steps}]
        salt_fns = {
            "systeam_monitoring.escalation_policy_list": lambda org_id: existing,
            "systeam_monitoring.escalation_policy_update": lambda org_id, pid, **kw: {
                "id": 5, "name": "Critical", "steps": kw.get("steps", old_steps)
            },
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.escalation_policy_present("Critical", organization_id=1, steps=new_steps)
        assert ret["result"] is True
        assert "updated" in ret["comment"]

    def test_noop_when_up_to_date(self, monkeypatch):
        steps = [{"step_order": 1, "delay_minutes": 5, "target_type": "user", "target_user_id": 1}]
        existing = [{"id": 5, "name": "Critical", "is_active": True, "steps": steps}]
        salt_fns = {
            "systeam_monitoring.escalation_policy_list": lambda org_id: existing,
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.escalation_policy_present("Critical", organization_id=1, steps=steps)
        assert ret["result"] is True
        assert "up to date" in ret["comment"]


# ---------------------------------------------------------------------------
# Status Page
# ---------------------------------------------------------------------------

class TestStatusPagePresent:
    def test_creates(self, monkeypatch):
        salt_fns = {
            "systeam_monitoring.status_page_list": lambda organization_id=None: [],
            "systeam_monitoring.status_page_create": lambda n, s, **kw: {
                "id": 3, "name": n, "slug": s
            },
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.status_page_present("Public Status", slug="public",
                                            check_ids=[1, 2], organization_id=1)
        assert ret["result"] is True
        assert "created" in ret["comment"]


# ---------------------------------------------------------------------------
# Maintenance Window
# ---------------------------------------------------------------------------

class TestMaintenanceWindowPresent:
    def test_creates(self, monkeypatch):
        salt_fns = {
            "systeam_monitoring.maintenance_window_list": lambda: [],
            "systeam_monitoring.maintenance_window_create": lambda n, st, et, **kw: {
                "id": 7, "name": n, "start_time": st, "end_time": et
            },
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.maintenance_window_present(
            "Nightly Maint", start_time="2026-03-12T02:00:00",
            end_time="2026-03-12T04:00:00")
        assert ret["result"] is True
        assert "created" in ret["comment"]


# ---------------------------------------------------------------------------
# On-Call Schedule
# ---------------------------------------------------------------------------

class TestOnCallSchedulePresent:
    def test_creates_with_participants(self, monkeypatch):
        participants = [{"user_id": 1, "position": 0}, {"user_id": 2, "position": 1}]
        salt_fns = {
            "systeam_monitoring.oncall_schedule_list": lambda org_id: [],
            "systeam_monitoring.oncall_schedule_create": lambda org_id, **kw: {
                "id": 2, "name": kw["name"], "participants": kw.get("participants", [])
            },
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.oncall_schedule_present(
            "Primary", organization_id=1, participants=participants)
        assert ret["result"] is True
        assert "created" in ret["comment"]
        assert ret["changes"]["new"]["participants"] == participants

    def test_noop_when_up_to_date(self, monkeypatch):
        participants = [{"user_id": 1, "position": 0}]
        existing = [{"id": 2, "name": "Primary", "timezone": "UTC",
                     "rotation_type": "WEEKLY", "is_active": True,
                     "participants": participants}]
        salt_fns = {
            "systeam_monitoring.oncall_schedule_list": lambda org_id: existing,
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.oncall_schedule_present(
            "Primary", organization_id=1, participants=participants)
        assert ret["result"] is True
        assert "up to date" in ret["comment"]


# ---------------------------------------------------------------------------
# Check SLO
# ---------------------------------------------------------------------------

class TestCheckSLOPresent:
    def test_creates_when_missing(self, monkeypatch):
        salt_fns = {
            "systeam_monitoring.check_slo_get": lambda cid: (_ for _ in ()).throw(
                Exception("Not found")),
            "systeam_monitoring.check_slo_create": lambda cid, **kw: {
                "id": 50, "sli_type": kw["sli_type"],
                "target_percentage": kw["target_percentage"],
            },
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.check_slo_present("slo-web", check_id=100,
                                          sli_type="availability",
                                          target_percentage=99.9, window_days=30)
        assert ret["result"] is True
        assert "created" in ret["comment"]
        assert ret["changes"]["new"]["id"] == 50

    def test_noop_when_up_to_date(self, monkeypatch):
        existing_slo = {
            "id": 50, "sli_type": "availability", "target_percentage": 99.9,
            "window_days": 30, "is_active": True, "notify_on_budget_warn": False,
            "notify_on_budget_exhausted": False, "burn_rate_alert_enabled": False,
        }
        salt_fns = {
            "systeam_monitoring.check_slo_get": lambda cid: existing_slo,
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.check_slo_present("slo-web", check_id=100,
                                          sli_type="availability",
                                          target_percentage=99.9, window_days=30)
        assert ret["result"] is True
        assert "up to date" in ret["comment"]

    def test_updates_when_changed(self, monkeypatch):
        existing_slo = {
            "id": 50, "sli_type": "availability", "target_percentage": 99.9,
            "window_days": 30, "is_active": True,
        }
        salt_fns = {
            "systeam_monitoring.check_slo_get": lambda cid: existing_slo,
            "systeam_monitoring.check_slo_update": lambda cid, **kw: {
                **existing_slo, **kw
            },
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.check_slo_present("slo-web", check_id=100,
                                          target_percentage=99.95)
        assert ret["result"] is True
        assert "updated" in ret["comment"]


class TestCheckSLOAbsent:
    def test_deletes_when_exists(self, monkeypatch):
        existing_slo = {"id": 50, "sli_type": "availability"}
        deleted = []
        salt_fns = {
            "systeam_monitoring.check_slo_get": lambda cid: existing_slo,
            "systeam_monitoring.check_slo_delete": lambda cid: deleted.append(cid),
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.check_slo_absent("slo-web", check_id=100)
        assert ret["result"] is True
        assert "deleted" in ret["comment"]
        assert deleted == [100]

    def test_noop_when_missing(self, monkeypatch):
        salt_fns = {
            "systeam_monitoring.check_slo_get": lambda cid: (_ for _ in ()).throw(
                Exception("Not found")),
        }
        monkeypatch.setattr(state_mod, "__salt__", salt_fns, raising=False)

        ret = state_mod.check_slo_absent("slo-web", check_id=100)
        assert ret["result"] is True
        assert "already absent" in ret["comment"]
