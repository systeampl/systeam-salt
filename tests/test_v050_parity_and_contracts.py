"""Stage 6 (v0.5.0) offline schema-parity, redaction, rollback, and hygiene contract tests."""

import hashlib
import importlib.util
import inspect
import json
import os
import re
import sys
from io import BytesIO
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError
from urllib.request import Request

import pytest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for sub in ("_utils", "_modules"):
    p = os.path.join(REPO_ROOT, sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import systeam_monitoring_common as common  # noqa: E402
import systeam_monitoring as exec_mod  # noqa: E402

_state_spec = importlib.util.spec_from_file_location(
    "systeam_monitoring_state_v050",
    os.path.join(REPO_ROOT, "_states", "systeam_monitoring.py"),
)
state_mod = importlib.util.module_from_spec(_state_spec)
_state_spec.loader.exec_module(state_mod)


def _resp(body, status=200):
    m = MagicMock()
    m.status = status
    m.read.return_value = json.dumps(body).encode("utf-8") if body is not None else b""
    return m


def _http_err(code, detail):
    return HTTPError(
        url="http://test.local/api/test",
        code=code,
        msg="Error",
        hdrs=None,
        fp=BytesIO(json.dumps({"detail": detail}).encode("utf-8")),
    )


def test_pinned_contract_hash_and_file_size_caps():
    spec = json.load(open(os.path.join(REPO_ROOT, ".syschecks-spec.json"), encoding="utf-8"))
    contract_bytes = open(os.path.join(REPO_ROOT, ".syschecks-contract.json"), "rb").read()
    assert hashlib.sha256(contract_bytes).hexdigest() == spec["contract_sha256"]
    assert spec["salt_version"] == "0.5.0"

    for rel in (
        "_utils/systeam_monitoring_common.py",
        "_modules/systeam_monitoring.py",
        "_states/systeam_monitoring.py",
    ):
        lines = len(open(os.path.join(REPO_ROOT, rel), encoding="utf-8").readlines())
        assert lines < 1000, f"{rel} has {lines} lines (hard cap 1000)"


def test_100_percent_write_field_parity_against_pinned_contract():
    contract = json.load(open(os.path.join(REPO_ROOT, ".syschecks-contract.json"), encoding="utf-8"))

    field_map = {
        "systeam_check": set(common.CHECK_FIELDS),
        "systeam_check_slo": set(common.SLO_FIELDS),
        "systeam_contact_method": set(common.CONTACT_METHOD_CREATE_FIELDS) | set(common.CONTACT_METHOD_UPDATE_FIELDS),
        "systeam_escalation_policy": set(common.ESCALATION_FIELDS),
        "systeam_integration_key": set(common.INTEGRATION_KEY_FIELDS),
        "systeam_lifecycle_watch": set(common.LIFECYCLE_FIELDS),
        "systeam_maintenance_window": set(common.MAINTENANCE_FIELDS),
        "systeam_notification_channel": set(common.CHANNEL_FIELDS),
        "systeam_oncall_schedule": set(common.ONCALL_FIELDS),
        "systeam_playbook": set(common.PLAYBOOK_FIELDS),
        "systeam_project": set(common.PROJECT_FIELDS),
        "systeam_service": set(common.SERVICE_FIELDS),
        "systeam_status_page": set(common.STATUS_PAGE_FIELDS),
        "systeam_team": set(common.TEAM_FIELDS),
    }

    missing = {}
    for tf_res, cfg in contract["resources"].items():
        expected = set(cfg["write_fields"])
        actual = field_map[tf_res]
        diff = sorted(expected - actual)
        if diff:
            missing[tf_res] = diff

        # Verify state *_present function accepts every write_field (directly or via **kwargs)
        state_fn_name = tf_res.removeprefix("systeam_") + "_present"
        state_fn = getattr(state_mod, state_fn_name)
        sig = inspect.signature(state_fn)
        has_varkw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
        if not has_varkw:
            param_names = set(sig.parameters.keys())
            sig_diff = sorted(expected - param_names)
            if sig_diff:
                missing[state_fn_name + "_sig"] = sig_diff

    assert not missing, f"Salt write-field parity gaps: {missing}"

    # Verify check_present does NOT set client defaults for geo_monitoring_enabled or pagespeed_interval
    check_sig = inspect.signature(state_mod.check_present)
    assert check_sig.parameters["geo_monitoring_enabled"].default is None
    assert "pagespeed_interval" not in check_sig.parameters  # accepted via **kwargs with no default


def test_doc_hygiene_no_legacy_api_host_or_sk_tokens():
    forbidden_host = re.compile(r"api\.syschecks\.com")
    forbidden_tok = re.compile(r"\bsk_[A-Za-z0-9_]+")
    violations = []
    for root, dirs, files in os.walk(REPO_ROOT):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for fname in files:
            if fname.endswith((".py", ".md", ".yml", ".yaml", ".sls", ".json")):
                fpath = os.path.join(root, fname)
                if os.path.abspath(fpath) == os.path.abspath(__file__):
                    continue
                content = open(fpath, encoding="utf-8").read()
                if forbidden_host.search(content):
                    violations.append((fpath, "api.syschecks.com"))
                if forbidden_tok.search(content):
                    violations.append((fpath, "sk_ token"))
    assert not violations, f"Doc hygiene violations: {violations}"


def test_redirect_handler_preserves_method_and_body_on_307_308():
    handler = common.MethodPreservingRedirectHandler()
    for method in ("POST", "PUT", "PATCH"):
        req = Request("https://syschecks.com/api/checks", data=b'{"a":1}', headers={"Authorization": "Bearer x"}, method=method)
        for code in (307, 308):
            redirected = handler.redirect_request(req, None, code, "Redirect", {}, "https://syschecks.com/api/checks/")
            assert redirected.get_method() == method
            assert redirected.data == b'{"a":1}'
            assert redirected.full_url == "https://syschecks.com/api/checks/"


def test_check_create_reconciles_dns_update_only_and_rolls_back(monkeypatch):
    monkeypatch.setenv("SYSTEAM_API_URL", "http://test.local")
    monkeypatch.setenv("SYSTEAM_API_TOKEN", "pat_test")

    created = {"id": 601, "name": "DNS", "type": "dns", "dns_dnssec_enabled": False}
    patched = {**created, "dns_dnssec_enabled": True, "dns_change_detection_enabled": True}

    with patch("systeam_monitoring.urlopen", side_effect=[_resp(created, 201), _resp(patched, 200)]) as m:
        res = exec_mod.check_create(
            "DNS", "dns", 1, host="example.com",
            dns_dnssec_enabled=True, dns_change_detection_enabled=True,
            flap_detection_enabled=True, flap_threshold=3,
        )
        assert res["dns_dnssec_enabled"] is True
        post_body = json.loads(m.call_args_list[0][0][0].data.decode("utf-8"))
        assert "dns_dnssec_enabled" not in post_body
        assert post_body["flap_detection_enabled"] is True
        put_req = m.call_args_list[1][0][0]
        assert put_req.method == "PUT"
        assert json.loads(put_req.data.decode("utf-8")) == {
            "dns_change_detection_enabled": True,
            "dns_dnssec_enabled": True,
        }

    # Rollback succeeds
    with patch("systeam_monitoring.urlopen", side_effect=[_resp(created, 201), _http_err(500, "err"), _resp(None, 204)]) as m:
        with pytest.raises(exec_mod._APIError, match="rolled back"):
            exec_mod.check_create("DNS", "dns", 1, dns_dnssec_enabled=True)
        assert m.call_args_list[2][0][0].method == "DELETE"

    # Double failure reports check ID
    with patch("systeam_monitoring.urlopen", side_effect=[_resp(created, 201), _http_err(500, "err"), _http_err(503, "down")]):
        with pytest.raises(exec_mod._APIError, match="id=601"):
            exec_mod.check_create("DNS", "dns", 1, dns_dnssec_enabled=True)


def test_service_create_is_active_false_reconciles_and_rolls_back(monkeypatch):
    monkeypatch.setenv("SYSTEAM_API_URL", "http://test.local")
    monkeypatch.setenv("SYSTEAM_API_TOKEN", "pat_test")

    created = {"id": 701, "name": "Svc", "is_active": True}
    updated = {**created, "is_active": False}
    with patch("systeam_monitoring.urlopen", side_effect=[_resp(created, 201), _resp(updated, 200)]) as m:
        res = exec_mod.service_create(1, "Svc", is_active=False, slack_channel="#ops", metadata_json={"k": "v"})
        assert res["is_active"] is False
        post_body = json.loads(m.call_args_list[0][0][0].data.decode("utf-8"))
        assert "is_active" not in post_body
        assert post_body["slack_channel"] == "#ops"
        assert post_body["metadata_json"] == {"k": "v"}
        assert json.loads(m.call_args_list[1][0][0].data.decode("utf-8")) == {"is_active": False}


def test_integration_key_patch_and_secret_redaction_in_changes(monkeypatch):
    monkeypatch.setattr(state_mod, "__opts__", {"test": False}, raising=False)
    created_key = {"id": 44, "name": "ik", "key": "secret_raw_token_never_leak", "alert_timeout_seconds": 600, "is_active": True}

    # Create redacts raw 'key' in changes
    monkeypatch.setattr(state_mod, "__salt__", {
        "systeam_monitoring.integration_key_list": lambda org: [],
        "systeam_monitoring.integration_key_create": lambda *a, **kw: created_key,
    }, raising=False)
    ret = state_mod.integration_key_present("ik", 1, 10, alert_timeout_seconds=600)
    assert ret["result"] is True
    assert ret["changes"]["new"]["key"] == "<redacted>"
    assert "secret_raw_token_never_leak" not in json.dumps(ret)

    # Update alert_timeout_seconds works WITHOUT passing create-only escalation_policy_id
    patch_calls = []
    monkeypatch.setattr(state_mod, "__salt__", {
        "systeam_monitoring.integration_key_list": lambda org: [{**created_key, "key": None}],
        "systeam_monitoring.integration_key_update": lambda org, kid, timeout: (
            patch_calls.append((org, kid, timeout)) or {**created_key, "key": None, "alert_timeout_seconds": timeout}
        ),
    }, raising=False)
    ret = state_mod.integration_key_present("ik", 1, alert_timeout_seconds=1800)
    assert ret["result"] is True
    assert patch_calls == [(1, 44, 1800)]
    assert ret["changes"]["new"]["alert_timeout_seconds"] == 1800

    # Creating a missing key without escalation_policy_id fails cleanly
    monkeypatch.setattr(state_mod, "__salt__", {
        "systeam_monitoring.integration_key_list": lambda org: [],
    }, raising=False)
    ret = state_mod.integration_key_present("new-ik", 1, alert_timeout_seconds=1800)
    assert ret["result"] is False
    assert "escalation_policy_id" in ret["comment"]


def test_notification_channel_masked_secret_idempotency_and_redaction(monkeypatch):
    monkeypatch.setattr(state_mod, "__opts__", {"test": False}, raising=False)
    existing = {
        "id": 22,
        "name": "Hook",
        "channel_type": "webhook",
        "config": {"url": "******", "webhook_secret": "******", "signing_secret": "******"},
        "is_active": True,
        "organization_id": 93,
    }
    update_calls = []
    monkeypatch.setattr(state_mod, "__salt__", {
        "systeam_monitoring.notification_channel_list": lambda: [existing],
        "systeam_monitoring.notification_channel_update": lambda cid, **kw: (
            update_calls.append(kw) or {**existing, "config": kw.get("config", existing["config"])}
        ),
    }, raising=False)

    # Immediate repeat with server signing_secret -> zero changes
    ret = state_mod.notification_channel_present(
        "Hook", "webhook", {"url": "https://example.com/h", "webhook_secret": "s3cr3t"}, organization_id=93
    )
    assert ret["result"] is True
    assert ret["changes"] == {}
    assert update_calls == []

    # force_secret_update=True -> PUT preserves signing_secret and redacts config in changes
    ret = state_mod.notification_channel_present(
        "Hook", "webhook", {"url": "https://example.com/h", "webhook_secret": "rotated"},
        organization_id=93, force_secret_update=True,
    )
    assert ret["result"] is True
    assert update_calls[0]["config"]["signing_secret"] == "******"
    assert ret["changes"]["new"]["config"] == "<redacted>"
    assert "rotated" not in json.dumps(ret)


def test_oncall_schedule_utc_instant_and_status_page_org_id(monkeypatch):
    monkeypatch.setattr(state_mod, "__opts__", {"test": False}, raising=False)
    existing_sched = {
        "id": 9,
        "name": "Primary",
        "timezone": "UTC",
        "rotation_type": "WEEKLY",
        "rotation_start": "2026-06-01T09:00:00Z",
        "rotation_length": 2,
        "rotation_unit": "week",
        "is_active": True,
        "participants": [{"pending_membership_id": 5, "position": 0}],
    }
    monkeypatch.setattr(state_mod, "__salt__", {
        "systeam_monitoring.oncall_schedule_list": lambda org: [existing_sched],
    }, raising=False)
    ret = state_mod.oncall_schedule_present(
        "Primary", 93, rotation_start="2026-06-01T09:00:00+00:00",
        rotation_length=2, rotation_unit="week",
        participants=[{"pending_membership_id": 5, "position": 0}],
    )
    assert ret["changes"] == {}

    # Status page passes organization_id to list & create
    seen = {}
    monkeypatch.setattr(state_mod, "__salt__", {
        "systeam_monitoring.status_page_list": lambda organization_id=None: seen.setdefault("list_org", organization_id) and [] or [],
        "systeam_monitoring.status_page_create": lambda n, s, **kw: seen.update(kw) or {"id": 1, "name": n, "slug": s, **kw},
    }, raising=False)
    ret = state_mod.status_page_present(
        "Org Status", "org-status", [1], 93, theme="dark", accent_color="#2563eb",
        show_inbound_incidents=True, inbound_min_severity="error",
    )
    assert seen["list_org"] == 93
    assert seen["organization_id"] == 93
    assert seen["theme"] == "dark"
    assert ret["result"] is True

    # Moving AND renaming an existing page via authoritative page_id MUST update (never duplicate)
    existing_sp = {
        "id": 1, "name": "Old Status Name", "slug": "org-status", "check_ids": [1],
        "organization_id": 93, "is_public": True, "is_active": True,
        "theme": "dark", "accent_color": "#2563eb",
        "show_inbound_incidents": True, "inbound_min_severity": "error",
    }
    put_calls = []
    monkeypatch.setattr(state_mod, "__salt__", {
        "systeam_monitoring.status_page_get": lambda pid: existing_sp,
        "systeam_monitoring.status_page_update": lambda pid, **kw: (
            put_calls.append((pid, kw)) or {**existing_sp, **kw}
        ),
    }, raising=False)
    ret = state_mod.status_page_present(
        "Renamed Status", "org-status", [1], organization_id=94, page_id=1,
        theme="dark", accent_color="#2563eb",
        show_inbound_incidents=True, inbound_min_severity="error",
    )
    assert ret["result"] is True
    assert ret["changes"]
    assert put_calls == [(1, {"name": "Renamed Status", "organization_id": 94})]

    # Deleting via authoritative page_id MUST delete even when stored name differs
    deleted_by_id = []
    monkeypatch.setattr(state_mod, "__salt__", {
        "systeam_monitoring.status_page_get": lambda pid: existing_sp,
        "systeam_monitoring.status_page_delete": lambda pid: deleted_by_id.append(pid),
    }, raising=False)
    ret = state_mod.status_page_absent("Different Name", page_id=1)
    assert ret["result"] is True
    assert deleted_by_id == [1]

    # Non-404 errors on page_id lookup MUST propagate (never swallowed as missing)
    def _boom_500(pid):
        raise common.APIError(500, "internal error")

    monkeypatch.setattr(state_mod, "__salt__", {
        "systeam_monitoring.status_page_get": _boom_500,
    }, raising=False)
    with pytest.raises(common.APIError, match="500"):
        state_mod.status_page_present("Any", "any", [1], organization_id=93, page_id=1)
    with pytest.raises(common.APIError, match="500"):
        state_mod.status_page_absent("Any", page_id=1)

    # Real 404 on page_id lookup IS treated as absent
    def _not_found(pid):
        raise common.APIError(404, "not found")

    monkeypatch.setattr(state_mod, "__salt__", {
        "systeam_monitoring.status_page_get": _not_found,
    }, raising=False)
    ret = state_mod.status_page_absent("Any", page_id=999)
    assert ret["result"] is True
    assert ret["changes"] == {}

    # Personal (organization-less) status page: create, list without org filter, and delete without org_id
    personal_calls = []
    personal_page = {"id": 5, "name": "Personal", "slug": "personal", "check_ids": [1], "organization_id": None}
    monkeypatch.setattr(state_mod, "__salt__", {
        "systeam_monitoring.status_page_list": lambda: personal_calls.append("list_unfiltered") or [],
        "systeam_monitoring.status_page_create": lambda n, s, **kw: personal_calls.append(("create", kw)) or personal_page,
    }, raising=False)
    ret = state_mod.status_page_present("Personal", "personal", [1])
    assert ret["result"] is True
    assert "list_unfiltered" in personal_calls
    create_kw = dict(personal_calls[1][1])
    assert create_kw["organization_id"] is None
    assert create_kw["check_ids"] == [1]

    deleted_ids = []
    monkeypatch.setattr(state_mod, "__salt__", {
        "systeam_monitoring.status_page_list": lambda: [personal_page],
        "systeam_monitoring.status_page_delete": lambda pid: deleted_ids.append(pid),
    }, raising=False)
    ret = state_mod.status_page_absent("Personal")
    assert ret["result"] is True
    assert deleted_ids == [5]
