"""Unit tests for systeam_monitoring Salt execution module."""

import json
import sys
import os
import unittest
from io import BytesIO
from unittest.mock import MagicMock, patch

# Add _modules to path so we can import directly
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "_modules"))

import systeam_monitoring as mod  # noqa: E402


# ---------------------------------------------------------------------------
# Helpers for mocking urlopen
# ---------------------------------------------------------------------------

def _mock_response(status, body):
    """Create a mock HTTP response."""
    resp = MagicMock()
    resp.status = status
    resp.read.return_value = json.dumps(body).encode("utf-8") if body is not None else b""
    return resp


def _mock_http_error(code, body):
    """Create a mock HTTPError."""
    from urllib.error import HTTPError
    err = HTTPError(
        url="http://test",
        code=code,
        msg="error",
        hdrs=None,
        fp=BytesIO(json.dumps(body).encode("utf-8")),
    )
    return err


def _fake_client():
    return mod._Client("http://test.local", "pat_test123")


# ---------------------------------------------------------------------------
# _Client tests
# ---------------------------------------------------------------------------

class TestClient(unittest.TestCase):

    def test_missing_url(self):
        with self.assertRaises(ValueError):
            mod._Client("", "tok")

    def test_missing_token(self):
        with self.assertRaises(ValueError):
            mod._Client("http://x", "")

    @patch("systeam_monitoring.urlopen")
    def test_get(self, mock_urlopen):
        mock_urlopen.return_value = _mock_response(200, {"id": 1})
        client = _fake_client()
        status, data = client.get("/api/test")
        self.assertEqual(status, 200)
        self.assertEqual(data, {"id": 1})
        req = mock_urlopen.call_args[0][0]
        self.assertEqual(req.method, "GET")
        self.assertIn("Bearer pat_test123", req.get_header("Authorization"))

    @patch("systeam_monitoring.urlopen")
    def test_post(self, mock_urlopen):
        mock_urlopen.return_value = _mock_response(201, {"id": 2, "name": "x"})
        client = _fake_client()
        status, data = client.post("/api/test", {"name": "x"})
        self.assertEqual(status, 201)
        self.assertEqual(data["name"], "x")
        req = mock_urlopen.call_args[0][0]
        self.assertEqual(req.method, "POST")
        self.assertEqual(json.loads(req.data), {"name": "x"})

    @patch("systeam_monitoring.urlopen")
    def test_put(self, mock_urlopen):
        mock_urlopen.return_value = _mock_response(200, {"id": 2, "name": "y"})
        client = _fake_client()
        status, data = client.put("/api/test/2", {"name": "y"})
        self.assertEqual(status, 200)
        req = mock_urlopen.call_args[0][0]
        self.assertEqual(req.method, "PUT")

    @patch("systeam_monitoring.urlopen")
    def test_delete(self, mock_urlopen):
        mock_urlopen.return_value = _mock_response(200, None)
        client = _fake_client()
        status, data = client.delete("/api/test/2")
        self.assertEqual(status, 200)
        req = mock_urlopen.call_args[0][0]
        self.assertEqual(req.method, "DELETE")

    @patch("systeam_monitoring.urlopen")
    def test_404_error(self, mock_urlopen):
        mock_urlopen.side_effect = _mock_http_error(404, {"detail": "Not found"})
        client = _fake_client()
        with self.assertRaises(mod._APIError) as ctx:
            client.get("/api/test/999")
        self.assertTrue(ctx.exception.is_not_found())
        self.assertEqual(ctx.exception.status_code, 404)

    @patch("systeam_monitoring.urlopen")
    def test_422_error(self, mock_urlopen):
        detail = [{"loc": ["body", "name"], "msg": "required", "type": "value_error"}]
        mock_urlopen.side_effect = _mock_http_error(422, {"detail": detail})
        client = _fake_client()
        with self.assertRaises(mod._APIError) as ctx:
            client.post("/api/test", {})
        self.assertEqual(ctx.exception.status_code, 422)
        self.assertEqual(ctx.exception.detail, detail)


# ---------------------------------------------------------------------------
# Helper tests
# ---------------------------------------------------------------------------

class TestHelpers(unittest.TestCase):

    def test_get_by_name_found(self):
        client = MagicMock()
        client.get.return_value = (200, [{"name": "a", "id": 1}, {"name": "b", "id": 2}])
        result = mod._get_by_name(client, "/api/items", "b")
        self.assertEqual(result["id"], 2)

    def test_get_by_name_not_found(self):
        client = MagicMock()
        client.get.return_value = (200, [{"name": "a", "id": 1}])
        result = mod._get_by_name(client, "/api/items", "z")
        self.assertIsNone(result)

    def test_build_payload(self):
        result = mod._build_payload(
            {"name": "x", "desc": None, "active": True, "extra": "y"},
            ("name", "desc", "active"),
        )
        self.assertEqual(result, {"name": "x", "active": True})

    def test_has_differences_true(self):
        current = {"name": "old", "desc": "d"}
        desired = {"name": "new"}
        self.assertTrue(mod._has_differences(current, desired, ("name", "desc")))

    def test_has_differences_false(self):
        current = {"name": "same", "desc": "d"}
        desired = {"name": "same"}
        self.assertFalse(mod._has_differences(current, desired, ("name", "desc")))


# ---------------------------------------------------------------------------
# Organization
# ---------------------------------------------------------------------------

class TestOrganization(unittest.TestCase):

    @patch.object(mod, "_get_client")
    def test_get_by_slug(self, mock_gc):
        client = MagicMock()
        client.get.return_value = (200, {"id": 1, "slug": "my-org", "name": "My Org"})
        mock_gc.return_value = client
        result = mod.organization_get_by_slug("my-org")
        client.get.assert_called_once_with("/api/organizations/by-slug/my-org")
        self.assertEqual(result["slug"], "my-org")


# ---------------------------------------------------------------------------
# Project CRUD
# ---------------------------------------------------------------------------

class TestProject(unittest.TestCase):

    @patch.object(mod, "_get_client")
    def test_create(self, mock_gc):
        client = MagicMock()
        client.post.return_value = (201, {"id": 10, "name": "P1"})
        mock_gc.return_value = client
        result = mod.project_create(1, "P1", description="desc")
        client.post.assert_called_once_with(
            "/api/organizations/1/projects",
            {"name": "P1", "description": "desc"},
        )
        self.assertEqual(result["id"], 10)

    @patch.object(mod, "_get_client")
    def test_get(self, mock_gc):
        client = MagicMock()
        client.get.return_value = (200, {"id": 10, "name": "P1"})
        mock_gc.return_value = client
        result = mod.project_get(1, 10)
        client.get.assert_called_once_with("/api/organizations/1/projects/10")
        self.assertEqual(result["name"], "P1")

    @patch.object(mod, "_get_client")
    def test_list(self, mock_gc):
        client = MagicMock()
        client.get.return_value = (200, [{"id": 10}, {"id": 11}])
        mock_gc.return_value = client
        result = mod.project_list(1)
        client.get.assert_called_once_with("/api/organizations/1/projects")
        self.assertEqual(len(result), 2)

    @patch.object(mod, "_get_client")
    def test_update(self, mock_gc):
        client = MagicMock()
        client.put.return_value = (200, {"id": 10, "name": "P2"})
        mock_gc.return_value = client
        result = mod.project_update(1, 10, name="P2")
        client.put.assert_called_once_with(
            "/api/organizations/1/projects/10",
            {"name": "P2"},
        )
        self.assertEqual(result["name"], "P2")

    @patch.object(mod, "_get_client")
    def test_delete(self, mock_gc):
        client = MagicMock()
        client.delete.return_value = (200, None)
        mock_gc.return_value = client
        mod.project_delete(1, 10)
        client.delete.assert_called_once_with("/api/organizations/1/projects/10")


# ---------------------------------------------------------------------------
# Check CRUD
# ---------------------------------------------------------------------------

class TestCheck(unittest.TestCase):

    @patch.object(mod, "_get_client")
    def test_create(self, mock_gc):
        client = MagicMock()
        client.post.return_value = (201, {"id": 100, "name": "C1", "type": "http"})
        mock_gc.return_value = client
        result = mod.check_create("C1", "http", 5, url="https://example.com")
        client.post.assert_called_once_with("/api/checks/", {
            "name": "C1", "type": "http", "project_id": 5, "url": "https://example.com",
        })
        self.assertEqual(result["id"], 100)

    @patch.object(mod, "_get_client")
    def test_create_database_with_new_fields(self, mock_gc):
        client = MagicMock()
        client.post.return_value = (201, {"id": 101, "name": "DB", "type": "database"})
        mock_gc.return_value = client
        mod.check_create(
            "DB", "database", 5,
            db_type="postgresql", db_host="db.example.com", db_port=5432,
            db_username="ro", db_password="s3cret", db_ssl_enabled=True,
            runbook_url="https://wiki/db", expected_status_codes=[200, 204],
            http_headers={"X-Api-Key": "k"}, owner_user_id=7,
        )
        _, payload = client.post.call_args[0]
        # New scalar + secret + list + JSON + create-only fields flow through _CHECK_FIELDS.
        self.assertEqual(payload["type"], "database")
        self.assertEqual(payload["db_host"], "db.example.com")
        self.assertEqual(payload["db_password"], "s3cret")
        self.assertEqual(payload["expected_status_codes"], [200, 204])
        self.assertEqual(payload["http_headers"], {"X-Api-Key": "k"})
        self.assertEqual(payload["runbook_url"], "https://wiki/db")
        self.assertEqual(payload["owner_user_id"], 7)

    @patch.object(mod, "_get_client")
    def test_get(self, mock_gc):
        client = MagicMock()
        client.get.return_value = (200, {"id": 100})
        mock_gc.return_value = client
        result = mod.check_get(100)
        client.get.assert_called_once_with("/api/checks/100")
        self.assertEqual(result["id"], 100)

    @patch.object(mod, "_get_client")
    def test_list_with_project(self, mock_gc):
        client = MagicMock()
        client.get.return_value = (200, [{"id": 100}])
        mock_gc.return_value = client
        mod.check_list(project_id=5)
        client.get.assert_called_once_with("/api/checks/?project_id=5")

    @patch.object(mod, "_get_client")
    def test_list_all(self, mock_gc):
        client = MagicMock()
        client.get.return_value = (200, [])
        mock_gc.return_value = client
        mod.check_list()
        client.get.assert_called_once_with("/api/checks/")

    @patch.object(mod, "_get_client")
    def test_list_with_org_and_pagination(self, mock_gc):
        client = MagicMock()
        client.get.return_value = (200, [{"id": 100}])
        mock_gc.return_value = client
        mod.check_list(org_id=93, limit=500, offset=500)
        client.get.assert_called_once_with("/api/checks/?org_id=93&limit=500&offset=500")

    @patch.object(mod, "_get_client")
    def test_update(self, mock_gc):
        client = MagicMock()
        client.put.return_value = (200, {"id": 100, "interval": 30})
        mock_gc.return_value = client
        result = mod.check_update(100, interval=30)
        client.put.assert_called_once_with("/api/checks/100", {"interval": 30})
        self.assertEqual(result["interval"], 30)

    @patch.object(mod, "_get_client")
    def test_delete(self, mock_gc):
        client = MagicMock()
        client.delete.return_value = (200, None)
        mock_gc.return_value = client
        mod.check_delete(100)
        client.delete.assert_called_once_with("/api/checks/100")


# ---------------------------------------------------------------------------
# Notification Channel CRUD
# ---------------------------------------------------------------------------

class TestNotificationChannel(unittest.TestCase):

    @patch.object(mod, "_get_client")
    def test_create(self, mock_gc):
        client = MagicMock()
        client.post.return_value = (201, {"id": 20, "name": "Slack"})
        mock_gc.return_value = client
        cfg = {"webhook_url": "https://hooks.slack.com/xxx"}
        result = mod.notification_channel_create("Slack", "slack", cfg, 1)
        client.post.assert_called_once_with("/api/notification-channels/", {
            "name": "Slack", "channel_type": "slack", "config": cfg, "organization_id": 1,
        })
        self.assertEqual(result["id"], 20)

    @patch.object(mod, "_get_client")
    def test_get(self, mock_gc):
        client = MagicMock()
        client.get.return_value = (200, {"id": 20})
        mock_gc.return_value = client
        result = mod.notification_channel_get(20)
        client.get.assert_called_once_with("/api/notification-channels/20")
        self.assertEqual(result["id"], 20)

    @patch.object(mod, "_get_client")
    def test_list(self, mock_gc):
        client = MagicMock()
        client.get.return_value = (200, [{"id": 20}])
        mock_gc.return_value = client
        result = mod.notification_channel_list()
        client.get.assert_called_once_with("/api/notification-channels/")
        self.assertEqual(len(result), 1)

    @patch.object(mod, "_get_client")
    def test_update(self, mock_gc):
        client = MagicMock()
        client.put.return_value = (200, {"id": 20, "is_active": False})
        mock_gc.return_value = client
        mod.notification_channel_update(20, is_active=False)
        client.put.assert_called_once_with("/api/notification-channels/20", {"is_active": False})

    @patch.object(mod, "_get_client")
    def test_delete(self, mock_gc):
        client = MagicMock()
        client.delete.return_value = (200, None)
        mock_gc.return_value = client
        mod.notification_channel_delete(20)
        client.delete.assert_called_once_with("/api/notification-channels/20")


# ---------------------------------------------------------------------------
# Escalation Policy CRUD
# ---------------------------------------------------------------------------

class TestEscalationPolicy(unittest.TestCase):

    @patch.object(mod, "_get_client")
    def test_create(self, mock_gc):
        client = MagicMock()
        steps = [{"step_order": 1, "delay_minutes": 5, "target_type": "user", "target_user_id": 1}]
        client.post.return_value = (201, {"id": 5, "name": "EP1", "steps": steps})
        mock_gc.return_value = client
        result = mod.escalation_policy_create(1, "EP1", steps=steps)
        client.post.assert_called_once_with(
            "/api/organizations/1/escalation-policies",
            {"name": "EP1", "steps": steps},
        )
        self.assertEqual(result["id"], 5)

    @patch.object(mod, "_get_client")
    def test_get(self, mock_gc):
        client = MagicMock()
        client.get.return_value = (200, {"id": 5})
        mock_gc.return_value = client
        result = mod.escalation_policy_get(1, 5)
        client.get.assert_called_once_with("/api/organizations/1/escalation-policies/5")
        self.assertEqual(result["id"], 5)

    @patch.object(mod, "_get_client")
    def test_list(self, mock_gc):
        client = MagicMock()
        client.get.return_value = (200, [{"id": 5}])
        mock_gc.return_value = client
        result = mod.escalation_policy_list(1)
        client.get.assert_called_once_with("/api/organizations/1/escalation-policies")
        self.assertEqual(len(result), 1)

    @patch.object(mod, "_get_client")
    def test_update(self, mock_gc):
        client = MagicMock()
        client.put.return_value = (200, {"id": 5, "name": "EP2"})
        mock_gc.return_value = client
        mod.escalation_policy_update(1, 5, name="EP2")
        client.put.assert_called_once_with(
            "/api/organizations/1/escalation-policies/5",
            {"name": "EP2"},
        )

    @patch.object(mod, "_get_client")
    def test_delete(self, mock_gc):
        client = MagicMock()
        client.delete.return_value = (200, None)
        mock_gc.return_value = client
        mod.escalation_policy_delete(1, 5)
        client.delete.assert_called_once_with("/api/organizations/1/escalation-policies/5")


# ---------------------------------------------------------------------------
# Status Page CRUD
# ---------------------------------------------------------------------------

class TestStatusPage(unittest.TestCase):

    @patch.object(mod, "_get_client")
    def test_create(self, mock_gc):
        client = MagicMock()
        client.post.return_value = (201, {"id": 3, "name": "SP", "slug": "sp"})
        mock_gc.return_value = client
        result = mod.status_page_create("SP", "sp", is_public=True)
        client.post.assert_called_once_with("/api/status-pages/", {
            "name": "SP", "slug": "sp", "is_public": True,
        })
        self.assertEqual(result["id"], 3)

    @patch.object(mod, "_get_client")
    def test_get(self, mock_gc):
        client = MagicMock()
        client.get.return_value = (200, {"id": 3})
        mock_gc.return_value = client
        result = mod.status_page_get(3)
        client.get.assert_called_once_with("/api/status-pages/3")
        self.assertEqual(result["id"], 3)

    @patch.object(mod, "_get_client")
    def test_list(self, mock_gc):
        client = MagicMock()
        client.get.return_value = (200, [{"id": 3}])
        mock_gc.return_value = client
        result = mod.status_page_list()
        client.get.assert_called_once_with("/api/status-pages/")
        self.assertEqual(len(result), 1)

    @patch.object(mod, "_get_client")
    def test_update(self, mock_gc):
        client = MagicMock()
        client.put.return_value = (200, {"id": 3, "is_public": True})
        mock_gc.return_value = client
        mod.status_page_update(3, is_public=True)
        client.put.assert_called_once_with("/api/status-pages/3", {"is_public": True})

    @patch.object(mod, "_get_client")
    def test_delete(self, mock_gc):
        client = MagicMock()
        client.delete.return_value = (200, None)
        mock_gc.return_value = client
        mod.status_page_delete(3)
        client.delete.assert_called_once_with("/api/status-pages/3")


# ---------------------------------------------------------------------------
# Maintenance Window CRUD
# ---------------------------------------------------------------------------

class TestMaintenanceWindow(unittest.TestCase):

    @patch.object(mod, "_get_client")
    def test_create(self, mock_gc):
        client = MagicMock()
        client.post.return_value = (201, {"id": 7, "name": "MW"})
        mock_gc.return_value = client
        result = mod.maintenance_window_create(
            "MW", "2026-03-12T02:00:00", "2026-03-12T04:00:00", timezone="UTC",
        )
        client.post.assert_called_once_with("/api/maintenance/", {
            "name": "MW",
            "start_time": "2026-03-12T02:00:00",
            "end_time": "2026-03-12T04:00:00",
            "timezone": "UTC",
        })
        self.assertEqual(result["id"], 7)

    @patch.object(mod, "_get_client")
    def test_create_recurring_with_org(self, mock_gc):
        client = MagicMock()
        client.post.return_value = (201, {"id": 8, "name": "MW"})
        mock_gc.return_value = client
        pattern = {"type": "weekly", "days": [0, 6], "time": "02:00", "duration_minutes": 120}
        mod.maintenance_window_create(
            "MW", "2026-03-12T02:00:00", "2026-03-12T04:00:00",
            organization_id=3, is_recurring=True, recurrence_pattern=pattern,
        )
        _, payload = client.post.call_args[0]
        self.assertEqual(payload["organization_id"], 3)
        self.assertTrue(payload["is_recurring"])
        self.assertEqual(payload["recurrence_pattern"], pattern)

    @patch.object(mod, "_get_client")
    def test_get(self, mock_gc):
        client = MagicMock()
        client.get.return_value = (200, {"id": 7})
        mock_gc.return_value = client
        result = mod.maintenance_window_get(7)
        client.get.assert_called_once_with("/api/maintenance/7")
        self.assertEqual(result["id"], 7)

    @patch.object(mod, "_get_client")
    def test_list(self, mock_gc):
        client = MagicMock()
        client.get.return_value = (200, [{"id": 7}])
        mock_gc.return_value = client
        result = mod.maintenance_window_list()
        client.get.assert_called_once_with("/api/maintenance/")
        self.assertEqual(len(result), 1)

    @patch.object(mod, "_get_client")
    def test_update(self, mock_gc):
        client = MagicMock()
        client.put.return_value = (200, {"id": 7, "is_active": False})
        mock_gc.return_value = client
        mod.maintenance_window_update(7, is_active=False)
        client.put.assert_called_once_with("/api/maintenance/7", {"is_active": False})

    @patch.object(mod, "_get_client")
    def test_delete(self, mock_gc):
        client = MagicMock()
        client.delete.return_value = (200, None)
        mock_gc.return_value = client
        mod.maintenance_window_delete(7)
        client.delete.assert_called_once_with("/api/maintenance/7")


# ---------------------------------------------------------------------------
# On-Call Schedule CRUD
# ---------------------------------------------------------------------------

class TestOnCallSchedule(unittest.TestCase):

    @patch.object(mod, "_get_client")
    def test_create(self, mock_gc):
        client = MagicMock()
        participants = [{"user_id": 1, "position": 0}]
        client.post.return_value = (201, {"id": 2, "name": "OC1"})
        mock_gc.return_value = client
        result = mod.oncall_schedule_create(1, "OC1", "WEEKLY", timezone="UTC", participants=participants)
        client.post.assert_called_once_with(
            "/api/organizations/1/oncall-schedules",
            {"name": "OC1", "rotation_type": "WEEKLY", "timezone": "UTC", "participants": participants},
        )
        self.assertEqual(result["id"], 2)

    @patch.object(mod, "_get_client")
    def test_get(self, mock_gc):
        client = MagicMock()
        client.get.return_value = (200, {"id": 2})
        mock_gc.return_value = client
        result = mod.oncall_schedule_get(1, 2)
        client.get.assert_called_once_with("/api/organizations/1/oncall-schedules/2")
        self.assertEqual(result["id"], 2)

    @patch.object(mod, "_get_client")
    def test_list(self, mock_gc):
        client = MagicMock()
        client.get.return_value = (200, [{"id": 2}])
        mock_gc.return_value = client
        result = mod.oncall_schedule_list(1)
        client.get.assert_called_once_with("/api/organizations/1/oncall-schedules")
        self.assertEqual(len(result), 1)

    @patch.object(mod, "_get_client")
    def test_update(self, mock_gc):
        client = MagicMock()
        client.put.return_value = (200, {"id": 2, "rotation_type": "DAILY"})
        mock_gc.return_value = client
        mod.oncall_schedule_update(1, 2, rotation_type="DAILY")
        client.put.assert_called_once_with(
            "/api/organizations/1/oncall-schedules/2",
            {"rotation_type": "DAILY"},
        )

    @patch.object(mod, "_get_client")
    def test_delete(self, mock_gc):
        client = MagicMock()
        client.delete.return_value = (200, None)
        mock_gc.return_value = client
        mod.oncall_schedule_delete(1, 2)
        client.delete.assert_called_once_with("/api/organizations/1/oncall-schedules/2")


# ---------------------------------------------------------------------------
# Check SLO CRUD
# ---------------------------------------------------------------------------

class TestCheckSLO(unittest.TestCase):

    @patch.object(mod, "_get_client")
    def test_create(self, mock_gc):
        client = MagicMock()
        client.post.return_value = (201, {"id": 50, "sli_type": "availability"})
        mock_gc.return_value = client
        result = mod.check_slo_create(100, "availability", 99.9, 30, is_active=True)
        client.post.assert_called_once_with("/api/checks/100/slo", {
            "sli_type": "availability",
            "target_percentage": 99.9,
            "window_days": 30,
            "is_active": True,
        })
        self.assertEqual(result["id"], 50)

    @patch.object(mod, "_get_client")
    def test_get(self, mock_gc):
        client = MagicMock()
        client.get.return_value = (200, {"id": 50})
        mock_gc.return_value = client
        result = mod.check_slo_get(100)
        client.get.assert_called_once_with("/api/checks/100/slo")
        self.assertEqual(result["id"], 50)

    @patch.object(mod, "_get_client")
    def test_update(self, mock_gc):
        client = MagicMock()
        client.put.return_value = (200, {"id": 50, "target_percentage": 99.95})
        mock_gc.return_value = client
        result = mod.check_slo_update(100, target_percentage=99.95)
        client.put.assert_called_once_with("/api/checks/100/slo", {"target_percentage": 99.95})
        self.assertEqual(result["target_percentage"], 99.95)

    @patch.object(mod, "_get_client")
    def test_delete(self, mock_gc):
        client = MagicMock()
        client.delete.return_value = (200, None)
        mock_gc.return_value = client
        mod.check_slo_delete(100)
        client.delete.assert_called_once_with("/api/checks/100/slo")


if __name__ == "__main__":
    unittest.main()
