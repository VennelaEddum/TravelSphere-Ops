"""Module 1 - Authentication, RBAC, data isolation and audit trail (HTTP level)."""
import uuid

import pytest

from tests.conftest import DEMO, auth, login, token_for

API = "/api/v1"


def uniq(prefix="u"):
    return f"{prefix}{uuid.uuid4().hex[:8]}"


# ---------------------------------------------------------------- authentication
ADMIN_ENDPOINTS = [
    ("get", "/admin/registrations"),
    ("post", "/admin/registrations/REG-2026-4821/approve"),
    ("post", "/admin/registrations/REG-2026-4821/reject"),
    ("get", "/admin/users"),
    ("post", "/admin/users/4/toggle-status"),
    ("post", "/admin/users/create-staff"),
    ("get", "/admin/franchises"),
    ("post", "/admin/franchises"),
    ("get", "/admin/branches"),
    ("post", "/admin/branches"),
    ("get", "/admin/activity-logs"),
]


@pytest.mark.parametrize("method,path", ADMIN_ENDPOINTS)
def test_admin_endpoints_reject_anonymous(client, method, path):
    res = getattr(client, method)(API + path)
    assert res.status_code == 401, f"{method.upper()} {path} answered {res.status_code} without a token"


@pytest.mark.parametrize("token", [
    "demo_jwt_token_super_admin",
    "demo_jwt_token_super_admin_1",
    "garbage",
    "aaa.bbb.ccc",
])
def test_forged_tokens_rejected(client, token):
    assert client.get(API + "/admin/users", headers=auth(token)).status_code == 401
    assert client.get(API + "/workforce/tasks", headers=auth(token)).status_code == 401


def test_token_signed_with_other_key_rejected(client):
    import jwt
    forged = jwt.encode({"userId": 1, "role": "Super Admin", "jti": "x"}, "attacker-key" * 5, algorithm="HS256")
    assert client.get(API + "/admin/users", headers=auth(forged)).status_code == 401


def test_demo_login_issues_signed_jwt(client):
    res = login(client, *DEMO["Super Admin"])
    assert res.status_code == 200
    body = res.json()
    assert body["token"].count(".") == 2 and not body["token"].startswith("demo_")
    assert body["user"]["role"] == "Super Admin"


def test_role_comes_from_database_not_token(client):
    from backend.auth_utils import create_access_token
    staff_id = login(client, *DEMO["Staff"]).json()["user"]["id"]
    escalated = create_access_token({"userId": staff_id, "role": "Super Admin"})
    assert client.get(API + "/admin/registrations", headers=auth(escalated)).status_code == 403


def test_generic_login_errors_do_not_reveal_accounts(client):
    wrong_pw = login(client, "admin@travelsphere.demo", "WrongPass1")
    unknown = login(client, "nobody@nowhere.com", "WrongPass1")
    assert wrong_pw.status_code == unknown.status_code == 401
    assert wrong_pw.json()["detail"] == unknown.json()["detail"]


def test_sql_injection_attempts_fail(client):
    assert login(client, "' OR 1=1 --", "x").status_code == 422
    assert login(client, "admin@travelsphere.demo", "' OR '1'='1").status_code == 401


def test_overlong_password_rejected(client):
    assert login(client, "admin@travelsphere.demo", "A" * 80).status_code == 422


def test_login_lockout_after_repeated_failures(client):
    for _ in range(5):
        assert login(client, "owner@travelsphere.demo", "bad-password-1").status_code == 401
    locked = login(client, "owner@travelsphere.demo", "Owner@123")
    assert locked.status_code == 429
    assert "Retry-After" in locked.headers


def test_logout_revokes_token(client):
    token = token_for(client, "Staff")
    assert client.get(API + "/auth/me", headers=auth(token)).status_code == 200
    assert client.post(API + "/auth/logout", headers=auth(token)).status_code == 200
    assert client.get(API + "/auth/me", headers=auth(token)).status_code == 401


# ---------------------------------------------------------------- role matrix
@pytest.mark.parametrize("role,expected", [
    ("Super Admin", 200), ("Franchise Owner", 200), ("Branch Manager", 403), ("Staff", 403),
])
def test_user_list_role_matrix(client, tokens, role, expected):
    assert client.get(API + "/admin/users", headers=auth(tokens[role])).status_code == expected


@pytest.mark.parametrize("role,expected", [
    ("Super Admin", 200), ("Franchise Owner", 403), ("Branch Manager", 403), ("Staff", 403),
])
def test_approval_queue_is_super_admin_only(client, tokens, role, expected):
    assert client.get(API + "/admin/registrations", headers=auth(tokens[role])).status_code == expected
    assert client.get(API + "/admin/activity-logs", headers=auth(tokens[role])).status_code == expected


def test_franchise_owner_user_list_is_scoped(client, tokens):
    users = client.get(API + "/admin/users", headers=auth(tokens["Franchise Owner"])).json()["users"]
    assert users and all(u["franchise_id"] == 1 for u in users)
    everyone = client.get(API + "/admin/users", headers=auth(tokens["Super Admin"])).json()["users"]
    assert len(everyone) >= len(users)


# ---------------------------------------------------------------- data isolation
def test_branch_manager_cannot_read_other_branch(client, tokens):
    h = auth(tokens["Branch Manager"])
    assert client.get(API + "/workforce/tasks", headers=h).status_code == 200
    assert client.get(API + "/workforce/tasks?requested_branch_id=2", headers=h).status_code == 403
    assert client.get(API + "/bookings?requested_branch_id=2", headers=h).status_code == 403


def test_franchise_owner_cannot_read_other_franchise(client, tokens):
    h = auth(tokens["Franchise Owner"])
    assert client.get(API + "/workforce/tasks?requested_franchise_id=1", headers=h).status_code == 200
    assert client.get(API + "/workforce/tasks?requested_franchise_id=2", headers=h).status_code == 403


def test_super_admin_can_read_any_branch(client, tokens):
    h = auth(tokens["Super Admin"])
    assert client.get(API + "/workforce/tasks?requested_branch_id=2", headers=h).status_code == 200


# ---------------------------------------------------------------- registration -> approval -> login
def test_registration_approval_workflow(client, tokens):
    email = f"{uniq('mgr')}@travelsphere.test"
    reg = client.post(API + "/auth/register", json={
        "fullName": "Workflow Tester", "email": email, "phone": "9820055443",
        "accountType": "Branch Manager", "branchName": "Pune",
        "authCode": "INV-PUN-2026", "password": "ManagerSecure@123",
    })
    assert reg.status_code in (200, 201), reg.text
    ref = reg.json()["referenceId"]

    pending = login(client, email, "ManagerSecure@123")
    assert pending.status_code == 403 and "awaiting" in pending.json()["detail"].lower()

    # Only Super Admin can approve
    assert client.post(API + f"/admin/registrations/{ref}/approve", json={},
                       headers=auth(tokens["Franchise Owner"])).status_code == 403
    approved = client.post(API + f"/admin/registrations/{ref}/approve", json={"branchId": 2},
                           headers=auth(tokens["Super Admin"]))
    assert approved.status_code == 200, approved.text
    assert approved.json()["branch_id"] == 2

    ok = login(client, email, "ManagerSecure@123")
    assert ok.status_code == 200
    assert ok.json()["user"]["role"] == "Branch Manager" and ok.json()["user"]["branchId"] == 2


def test_rejected_applicant_cannot_log_in(client, tokens):
    email = f"{uniq('rej')}@travelsphere.test"
    ref = client.post(API + "/auth/register", json={
        "fullName": "Rejected Person", "email": email, "phone": "9820055443",
        "accountType": "Franchise Owner", "orgName": "Rej LLP", "branchName": "Jaipur",
        "password": "Passw0rdOK",
    }).json()["referenceId"]
    assert client.post(API + f"/admin/registrations/{ref}/reject", json={"reason": "Not eligible"},
                       headers=auth(tokens["Super Admin"])).status_code == 200
    assert login(client, email, "Passw0rdOK").status_code == 403


def test_public_cannot_register_privileged_roles(client):
    for account_type in ("Super Admin", "Staff"):
        res = client.post(API + "/auth/register", json={
            "fullName": "Intruder", "email": f"{uniq('x')}@test.com", "phone": "9820055443",
            "accountType": account_type, "password": "Passw0rdOK",
        })
        assert res.status_code == 403


def test_invitation_code_must_match_branch(client):
    res = client.post(API + "/auth/register", json={
        "fullName": "Wrong Branch", "email": f"{uniq('w')}@test.com", "phone": "9820055443",
        "accountType": "Branch Manager", "branchName": "Nagpur",
        "authCode": "INV-PUN-2026", "password": "Passw0rdOK",
    })
    assert res.status_code == 400


def test_public_branch_list_does_not_leak_invitation_codes(client):
    body = client.get(API + "/auth/branches").json()
    assert "sampleInvitations" not in body and "INV-" not in str(body)


# ---------------------------------------------------------------- user management
def test_staff_provisioning_scope_and_lifecycle(client, tokens):
    mgr = auth(tokens["Branch Manager"])
    email = f"{uniq('staff')}@travelsphere.test"
    created = client.post(API + "/admin/users/create-staff", headers=mgr, json={
        "fullName": "New Hire", "email": email, "phone": "9988776655", "branchId": 1,
        "password": "TempPassword1"})
    assert created.status_code == 200, created.text
    uid = created.json()["user_id"]

    # other branch / non-staff role are refused
    assert client.post(API + "/admin/users/create-staff", headers=mgr, json={
        "fullName": "Other Branch", "email": f"{uniq('o')}@t.com", "phone": "9988776655",
        "branchId": 2, "password": "TempPassword1"}).status_code == 403
    assert client.post(API + "/admin/users/create-staff", headers=auth(tokens["Super Admin"]), json={
        "fullName": "Sneaky Admin", "email": f"{uniq('s')}@t.com", "phone": "9988776655",
        "branchId": 1, "role": "Super Admin", "password": "TempPassword1"}).status_code == 400

    # deactivation kills access immediately, even for an already-issued token
    live = login(client, email, "TempPassword1").json()["token"]
    assert client.post(API + f"/admin/users/{uid}/toggle-status", headers=mgr).status_code == 200
    assert client.get(API + "/auth/me", headers=auth(live)).status_code == 403
    assert login(client, email, "TempPassword1").status_code == 403


def test_generated_temporary_password_when_none_given(client, tokens):
    res = client.post(API + "/admin/users/create-staff", headers=auth(tokens["Super Admin"]), json={
        "fullName": "No Password", "email": f"{uniq('np')}@travelsphere.test",
        "phone": "9988776655", "branchId": 1})
    assert res.status_code == 200 and len(res.json()["temporaryPassword"]) >= 12


def test_users_cannot_toggle_themselves_or_the_super_admin(client, tokens):
    admin_id = login(client, *DEMO["Super Admin"]).json()["user"]["id"]
    assert client.post(API + f"/admin/users/{admin_id}/toggle-status",
                       headers=auth(tokens["Super Admin"])).status_code == 400
    assert client.post(API + f"/admin/users/{admin_id}/toggle-status",
                       headers=auth(tokens["Franchise Owner"])).status_code == 403


# ---------------------------------------------------------------- franchise & branch management
def _new_branch_manager(client, super_admin_headers):
    """Register + approve a fresh Branch Manager (keeps the shared demo accounts untouched)."""
    email = f"{uniq('bm')}@travelsphere.test"
    ref = client.post(API + "/auth/register", json={
        "fullName": "Fresh Manager", "email": email, "phone": "9820055443",
        "accountType": "Branch Manager", "branchName": "Mumbai",
        "authCode": "INV-MUM-2026", "password": "ManagerSecure@123"}).json()["referenceId"]
    res = client.post(API + f"/admin/registrations/{ref}/approve", json={"branchId": 1}, headers=super_admin_headers)
    return res.json()["user_id"]


def test_franchise_and_branch_management(client, tokens):
    sa, fo = auth(tokens["Super Admin"]), auth(tokens["Franchise Owner"])
    name = f"Coastal Trails {uniq()}"

    created = client.post(API + "/admin/franchises", headers=sa, json={"franchiseName": name, "headquarters": "Goa"})
    assert created.status_code == 201, created.text
    new_id = created.json()["franchise"]["franchise_id"]
    assert client.post(API + "/admin/franchises", headers=sa, json={"franchiseName": name}).status_code == 409
    assert client.post(API + "/admin/franchises", headers=fo, json={"franchiseName": uniq("F")}).status_code == 403

    # owner: may change HQ of own franchise only
    assert client.put(API + "/admin/franchises/1", headers=fo, json={"headquarters": "Mumbai BKC"}).status_code == 200
    assert client.put(API + "/admin/franchises/1", headers=fo, json={"franchiseName": "Renamed"}).status_code == 403
    assert client.put(API + f"/admin/franchises/{new_id}", headers=fo, json={"headquarters": "x"}).status_code == 403

    # owner adds a branch to own franchise, not to another
    branch = client.post(API + "/admin/branches", headers=fo,
                         json={"branchName": f"Kochi {uniq()}", "city": "Kochi", "franchiseId": 1})
    assert branch.status_code == 201, branch.text
    bid = branch.json()["branch"]["branch_id"]
    assert client.post(API + "/admin/branches", headers=fo,
                       json={"branchName": uniq("B"), "city": "x", "franchiseId": new_id}).status_code == 403
    assert client.put(API + f"/admin/branches/{bid}", headers=fo, json={"city": "Cochin"}).status_code == 200
    assert client.put(API + "/admin/branches/3", headers=fo, json={"city": "Nope"}).status_code == 403

    # manager assignment rules
    assert client.post(API + f"/admin/branches/{bid}/assign-manager", headers=fo,
                       json={"userId": 4}).status_code == 400   # user 4 is Staff
    manager_id = _new_branch_manager(client, sa)
    assert client.post(API + f"/admin/branches/{bid}/assign-manager", headers=fo,
                       json={"userId": manager_id}).status_code == 200

    # visibility of the branch list per role
    listed = lambda r: client.get(API + "/admin/branches", headers=auth(tokens[r])).json()["branches"]
    assert all(b["franchise_id"] == 1 for b in listed("Franchise Owner"))
    assert len(listed("Super Admin")) >= len(listed("Franchise Owner"))
    assert len(listed("Staff")) <= 1


# ---------------------------------------------------------------- audit trail & hardening
def test_audit_log_records_security_events(client, tokens):
    login(client, "admin@travelsphere.demo", "WrongPass1")
    client.get(API + "/admin/users", headers=auth(tokens["Staff"]))        # denied
    logs = client.get(API + "/admin/activity-logs?limit=200", headers=auth(tokens["Super Admin"])).json()["logs"]
    actions = {(l["action"], l["outcome"]) for l in logs}
    assert ("LOGIN_SUCCESS", "SUCCESS") in actions
    assert ("LOGIN_FAILED", "DENIED") in actions
    assert ("ACCESS_DENIED", "DENIED") in actions
    assert not any("Admin@123" in (l["details"] or "") for l in logs)


def test_security_headers_present(client):
    res = client.get(API + "/auth/branches")
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["x-frame-options"] == "DENY"


def test_cors_only_allows_configured_origins(client):
    preflight = {"Access-Control-Request-Method": "POST"}
    bad = client.options(API + "/auth/login", headers={"Origin": "https://evil.example", **preflight})
    assert "access-control-allow-origin" not in bad.headers
    good = client.options(API + "/auth/login", headers={"Origin": "http://localhost:5173", **preflight})
    assert good.headers.get("access-control-allow-origin") == "http://localhost:5173"
