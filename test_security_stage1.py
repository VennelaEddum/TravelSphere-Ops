"""Focused Stage 1 security & RBAC verification tests (no external HTTP client required)."""

import sys
import os
from datetime import timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import HTTPException
import jwt

from backend.auth_utils import create_access_token, SECRET_KEY, ALGORITHM
from backend.routes_admin import (
    get_current_user,
    get_all_registrations,
    approve_registration,
    reject_registration,
    get_all_users,
    toggle_user_status,
    create_staff_user,
    get_franchise_directory,
)
from backend.routes_data import (
    query_scoped_tasks,
    query_scoped_bookings,
    assistant_chat,
)
from backend.schemas import ChatRequest, CreateStaffRequest


def assert_raises_status(fn, expected_status: int, label: str):
    try:
        fn()
    except HTTPException as exc:
        assert exc.status_code == expected_status, (
            f"{label}: expected HTTP {expected_status}, got {exc.status_code} ({exc.detail})"
        )
        print(f"  [PASS] {label} -> {exc.status_code}")
        return
    raise AssertionError(f"{label}: expected HTTP {expected_status}, but no exception was raised")


def run_tests():
    print("=" * 65)
    print("TRAVELSPHERE OPS – STAGE 1 SECURITY & RBAC TESTS")
    print("=" * 65)

    # Create valid role tokens
    admin_token = create_access_token(
        {"sub": "admin@travelsphere.demo", "userId": 1, "role": "Super Admin", "franchiseId": None, "branchId": None}
    )
    owner_token = create_access_token(
        {"sub": "owner@travelsphere.demo", "userId": 2, "role": "Franchise Owner", "franchiseId": 1, "branchId": None}
    )
    manager_token = create_access_token(
        {"sub": "manager@travelsphere.demo", "userId": 3, "role": "Branch Manager", "franchiseId": 1, "branchId": 1}
    )
    staff_token = create_access_token(
        {"sub": "staff@travelsphere.demo", "userId": 4, "role": "Staff", "franchiseId": 1, "branchId": 1}
    )
    expired_token = create_access_token(
        {"sub": "admin@travelsphere.demo", "userId": 1, "role": "Super Admin"},
        expires_delta=timedelta(seconds=-10),
    )
    forged_role_token = jwt.encode(
        {"sub": "hacker@example.com", "userId": 999, "role": "RootAdmin"},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    bad_sig_token = jwt.encode(
        {"sub": "admin@travelsphere.demo", "userId": 1, "role": "Super Admin"},
        "wrong-secret-key-for-testing-only-1234567890",
        algorithm=ALGORITHM,
    )

    # 1. Missing, invalid, malformed, expired JWT -> 401
    print("\n--- 1. JWT Authentication Enforcement ---")
    assert_raises_status(lambda: get_current_user(None), 401, "Missing token")
    assert_raises_status(lambda: get_current_user("Token abc"), 401, "Malformed auth header")
    assert_raises_status(lambda: get_current_user("Bearer not-a-jwt"), 401, "Invalid JWT string")
    assert_raises_status(lambda: get_current_user(f"Bearer {bad_sig_token}"), 401, "Invalid JWT signature")
    assert_raises_status(lambda: get_current_user(f"Bearer {expired_token}"), 401, "Expired JWT")

    # 2. Forged / unrecognized role -> 403
    print("\n--- 2. Forged Role Rejection ---")
    assert_raises_status(lambda: get_current_user(f"Bearer {forged_role_token}"), 403, "Forged role claim")

    # Resolve authenticated claims
    admin_user = get_current_user(f"Bearer {admin_token}")
    owner_user = get_current_user(f"Bearer {owner_token}")
    manager_user = get_current_user(f"Bearer {manager_token}")
    staff_user = get_current_user(f"Bearer {staff_token}")

    # 3. Staff attempting administrator operations -> 403
    print("\n--- 3. Staff Blocked from Admin Endpoints ---")
    assert_raises_status(lambda: get_all_registrations("ALL", current_user=staff_user), 403, "Staff list registrations")
    assert_raises_status(lambda: approve_registration("REG-FAKE", None, current_user=staff_user), 403, "Staff approve registration")
    assert_raises_status(lambda: reject_registration("REG-FAKE", None, current_user=staff_user), 403, "Staff reject registration")
    assert_raises_status(lambda: get_all_users(None, current_user=staff_user), 403, "Staff list users")
    assert_raises_status(lambda: toggle_user_status(2, current_user=staff_user), 403, "Staff toggle user status")
    assert_raises_status(lambda: get_franchise_directory(current_user=staff_user), 403, "Staff franchise directory")

    # 4. Branch Manager attempting another branch -> 403
    print("\n--- 4. Branch Manager Cross-Branch Isolation ---")
    assert_raises_status(lambda: query_scoped_tasks(manager_user, req_branch_id=2), 403, "Manager cross-branch tasks")
    assert_raises_status(lambda: query_scoped_bookings(manager_user, req_branch_id=2), 403, "Manager cross-branch bookings")
    assert_raises_status(lambda: get_franchise_directory(current_user=manager_user), 403, "Manager franchise directory")
    assert_raises_status(
        lambda: create_staff_user(
            CreateStaffRequest(
                fullName="Cross Branch Test",
                email="crossbranch.test@example.com",
                phone="9999999999",
                branchId=2,
            ),
            current_user=manager_user,
        ),
        403,
        "Manager create staff in another branch",
    )

    # 5. Franchise Owner attempting another franchise -> 403
    print("\n--- 5. Franchise Owner Cross-Franchise Isolation ---")
    assert_raises_status(lambda: query_scoped_tasks(owner_user, req_franchise_id=2), 403, "Owner cross-franchise tasks")
    assert_raises_status(lambda: query_scoped_bookings(owner_user, req_franchise_id=2), 403, "Owner cross-franchise bookings")
    assert_raises_status(lambda: get_all_registrations("ALL", current_user=owner_user), 403, "Owner list registrations")

    # 6. Authorized Super Admin operations -> succeed
    print("\n--- 6. Super Admin Authorized Operations ---")
    regs = get_all_registrations("ALL", current_user=admin_user)
    assert "requests" in regs and "summary" in regs
    print(f"  [PASS] Super Admin listed registrations ({regs['summary']['total']} total)")

    users = get_all_users(None, current_user=admin_user)
    assert users["total"] >= 1
    print(f"  [PASS] Super Admin listed users ({users['total']} total)")

    franchises = get_franchise_directory(current_user=admin_user)
    assert len(franchises["franchises"]) >= 1
    print(f"  [PASS] Super Admin listed franchises ({len(franchises['franchises'])} total)")

    # 7. AI Assistant authorization & live DB output
    print("\n--- 7. Central AI Assistant Authorization & Live Data ---")
    assert_raises_status(
        lambda: assistant_chat(ChatRequest(message="Give me an overview"), authorization=None),
        401,
        "AI Assistant missing token",
    )
    assert_raises_status(
        lambda: assistant_chat(ChatRequest(message="Give me an overview"), authorization="Bearer invalid"),
        401,
        "AI Assistant invalid token",
    )

    for label, tok in [
        ("Super Admin", admin_token),
        ("Franchise Owner", owner_token),
        ("Branch Manager", manager_token),
        ("Staff", staff_token),
    ]:
        res = assistant_chat(ChatRequest(message="Give me my operational overview"), authorization=f"Bearer {tok}")
        assert res.is_demo is False, f"{label}: expected live DB response (is_demo=False)"
        assert res.authorized_role == label
        print(f"  [PASS] AI Assistant live response for {label} (scope: {res.data_scope})")

    print("\n" + "=" * 65)
    print("ALL STAGE 1 SECURITY & RBAC TESTS PASSED!")
    print("=" * 65)


if __name__ == "__main__":
    run_tests()
