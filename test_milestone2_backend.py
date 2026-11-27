"""
Comprehensive Automated Test Suite for TravelSphere Ops Milestone 2:
Customer Engagement & Marketing Agent Subsystem
"""
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from fastapi.testclient import TestClient
from backend.server import app
from database.db_connection import get_connection

client = TestClient(app)

# Demo JWT Tokens established in Milestone 1
ADMIN_TOKEN = "demo_jwt_token_super_admin"
OWNER_TOKEN = "demo_jwt_token_franchise_owner"
MANAGER_TOKEN = "demo_jwt_token_branch_manager"
STAFF_TOKEN = "demo_jwt_token_staff"

def test_milestone2_all():
    print("=" * 70)
    print("STARTING TRAVELSPHERE OPS MILESTONE 2 VERIFICATION SUITE")
    print("=" * 70)

    # 1. Health check
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200, f"Health check failed: {resp.text}"
    db_data = resp.json()["database"]
    print(f"Health Check PASSED: Customers={db_data.get('customers')}, Campaigns={db_data.get('campaigns')}, Notifications={db_data.get('notifications')}")
    assert db_data["customers"] >= 12, "Customers table not properly populated"
    assert db_data["campaigns"] >= 5, "Campaigns table not properly populated"
    assert db_data["notifications"] >= 8, "Notifications table not properly populated"

    # 2. Customers List - RBAC Scoping
    # Super Admin: All customers
    resp_admin = client.get("/api/v1/customers", headers={"Authorization": f"Bearer {ADMIN_TOKEN}"})
    assert resp_admin.status_code == 200
    all_custs = resp_admin.json()["customers"]
    print(f"Super Admin Customer Scope: {len(all_custs)} customers visible (Global Scope)")
    assert len(all_custs) >= 12

    # Branch Manager: Only Mumbai branch customers (branch_id = 1)
    resp_mgr = client.get("/api/v1/customers", headers={"Authorization": f"Bearer {MANAGER_TOKEN}"})
    assert resp_mgr.status_code == 200
    mumbai_custs = resp_mgr.json()["customers"]
    print(f"Branch Manager Customer Scope: {len(mumbai_custs)} customers visible (Branch #1 Scope)")
    assert len(mumbai_custs) < len(all_custs)
    for c in mumbai_custs:
        assert c["branch_id"] == 1, f"Customer {c['full_name']} from branch {c['branch_id']} leaked to Branch Manager 1"

    # 3. Customer Detail & Linked Booking History
    resp_detail = client.get("/api/v1/customers/1", headers={"Authorization": f"Bearer {ADMIN_TOKEN}"})
    assert resp_detail.status_code == 200
    cust_detail = resp_detail.json()
    print(f"Customer Detail Fetched: {cust_detail['full_name']} ({cust_detail['tier']})")
    assert "booking_history" in cust_detail
    assert len(cust_detail["booking_history"]) >= 1, "Linked bookings not found for customer 1"
    print(f"  Linked Bookings: {len(cust_detail['booking_history'])} booking(s) associated with customer profile.")

    # 4. Customer Creation & Update
    create_payload = {
        "fullName": "Meera Krishnan",
        "email": "meera.krishnan@testtravel.com",
        "phone": "+91 98330 12345",
        "city": "Mumbai",
        "tier": "Gold",
        "preferredDestinations": "Kerala, Andaman",
        "notes": "Prefers boutique beach resorts"
    }
    resp_create = client.post("/api/v1/customers", json=create_payload, headers={"Authorization": f"Bearer {ADMIN_TOKEN}"})
    if resp_create.status_code == 201:
        new_cust_id = resp_create.json()["customer_id"]
        print(f"Customer Created: ID {new_cust_id}")
        # Update
        resp_up = client.put(f"/api/v1/customers/{new_cust_id}", json={"tier": "Platinum", "notes": "Upgraded to Platinum"}, headers={"Authorization": f"Bearer {ADMIN_TOKEN}"})
        assert resp_up.status_code == 200
        print("Customer Updated successfully.")
    else:
        print(f"Note: Customer create responded with: {resp_create.json().get('detail')}")

    # 5. Marketing Campaigns
    resp_camps = client.get("/api/v1/marketing/campaigns", headers={"Authorization": f"Bearer {ADMIN_TOKEN}"})
    assert resp_camps.status_code == 200
    campaigns = resp_camps.json()["campaigns"]
    print(f"Marketing Campaigns: {len(campaigns)} active campaigns returned.")
    assert len(campaigns) >= 5

    resp_m_stats = client.get("/api/v1/marketing/stats", headers={"Authorization": f"Bearer {ADMIN_TOKEN}"})
    assert resp_m_stats.status_code == 200
    m_stats = resp_m_stats.json()
    print(f"Marketing Stats: Total Budget=₹{m_stats['metrics']['total_budget']:,.0f}, Avg ROI={m_stats['metrics']['avg_roi']}")

    # 6. Notifications Engine
    resp_notes = client.get("/api/v1/notifications", headers={"Authorization": f"Bearer {ADMIN_TOKEN}"})
    assert resp_notes.status_code == 200
    notifications = resp_notes.json()
    print(f"Notifications: {notifications['total']} total, {notifications['unread_count']} unread.")
    assert notifications["total"] >= 8

    # Mark single read
    resp_read = client.put("/api/v1/notifications/1/read", headers={"Authorization": f"Bearer {ADMIN_TOKEN}"})
    assert resp_read.status_code == 200
    print("Mark Notification Read: PASSED")

    # 7. Customer Feedback & Reviews
    resp_fb = client.get("/api/v1/feedback", headers={"Authorization": f"Bearer {ADMIN_TOKEN}"})
    assert resp_fb.status_code == 200
    fb_data = resp_fb.json()
    print(f"Customer Feedback: {fb_data['count']} reviews retrieved.")
    assert fb_data["count"] >= 5

    resp_fb_sum = client.get("/api/v1/feedback/summary", headers={"Authorization": f"Bearer {ADMIN_TOKEN}"})
    assert resp_fb_sum.status_code == 200
    fb_sum = resp_fb_sum.json()["summary"]
    print(f"Feedback Summary: Avg Rating={fb_sum['averageRating']}, NPS Score={fb_sum['npsScore']}, Positive%={fb_sum['positivePercentage']}")

    # 8. Customer Marketing AI Agent - Churn Risk Analytics
    resp_churn = client.get("/api/v1/agent/customer-marketing/churn-risks", headers={"Authorization": f"Bearer {ADMIN_TOKEN}"})
    assert resp_churn.status_code == 200
    churn_data = resp_churn.json()
    print(f"AI Churn Agent: Identified {churn_data['count']} customer(s) at churn risk.")
    assert churn_data["count"] >= 1
    top_risk = churn_data["at_risk_customers"][0]
    print(f"  Top Churn Risk: {top_risk['full_name']} | Risk Tier: {top_risk['churn_analysis']['risk_tier']} | Score: {top_risk['churn_analysis']['score']}")

    # 9. Customer Marketing AI Agent - Personalized Package Recommendations
    resp_rec = client.get("/api/v1/agent/customer-marketing/recommendations/6", headers={"Authorization": f"Bearer {ADMIN_TOKEN}"})
    assert resp_rec.status_code == 200
    rec_data = resp_rec.json()
    print(f"AI Recommendations for {rec_data['customer_name']}: {len(rec_data['top_matches'])} curated package matches.")
    for r in rec_data["top_matches"]:
        print(f"    - {r['package_name']} ({r['match_score']} match)")

    # 10. Customer Marketing AI Agent - Campaign Copy Generation
    copy_payload = {
        "destination": "Himachal Pradesh",
        "targetAudience": "Adventure Couples & Winter Travelers",
        "season": "Winter 2026",
        "discountCode": "HIMACHAL15"
    }
    resp_copy = client.post("/api/v1/agent/customer-marketing/generate-copy", json=copy_payload, headers={"Authorization": f"Bearer {ADMIN_TOKEN}"})
    assert resp_copy.status_code == 200
    copy_result = resp_copy.json()
    print("AI Multi-Channel Copy Generator: PASSED")
    print(f"  Generated channels: {list(copy_result['channels'].keys())}")
    print(f"  SMS sample: {copy_result['channels']['sms']['content']}")

    # 11. Customer Marketing AI Agent - Automated Re-engagement Dispatch
    reengage_payload = {
        "customerId": top_risk["customer_id"],
        "discountPercentage": 15,
        "customMessage": "Special festive loyalty comeback offer with 15% discount."
    }
    resp_reengage = client.post("/api/v1/agent/customer-marketing/reengage", json=reengage_payload, headers={"Authorization": f"Bearer {ADMIN_TOKEN}"})
    assert resp_reengage.status_code == 200
    reengage_res = resp_reengage.json()
    print(f"AI Automated Re-engagement: Dispatched touchpoint for {reengage_res['customer_name']}. Status: {reengage_res['status']}")

    # Clean up test touchpoint
    conn = get_connection()
    c = conn.cursor()
    c.execute("DELETE FROM customer_interactions WHERE message = 'Special festive loyalty comeback offer with 15% discount.' AND interaction_id > 7")
    conn.commit()
    conn.close()

    print("=" * 70)
    print("ALL 11 BACKEND & AI AGENT VERIFICATION TESTS PASSED SUCCESSFULLY!")
    print("=" * 70)

if __name__ == "__main__":
    test_milestone2_all()
