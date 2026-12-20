"""
TRAVELSPHERE OPS - Customer Engagement & Marketing Agent
Intelligent AI subsystem for customer churn prediction, personalized travel recommendations,
automated re-engagement workflows, and multi-channel campaign copy generation.
"""

import os
import sys
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Union

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from database.db_connection import get_connection
from backend.services.notification_service import NotificationService

AVAILABLE_PACKAGES = [
    {
        "id": "PKG-01",
        "name": "Himachal Snow Paradise & Solang Valley",
        "category": "Adventure / Winter",
        "destinations": ["Himachal", "Manali", "Shimla", "Solang"],
        "base_price": 98000,
        "ideal_for": "Families, Winter lovers, Adventure enthusiasts",
        "highlights": ["Private snow cab", "Solang valley paragliding voucher", "Heated luxury cottage stay"]
    },
    {
        "id": "PKG-02",
        "name": "Kerala Backwaters & Houseboat Extravaganza",
        "category": "Relaxation / Nature",
        "destinations": ["Kerala", "Alleppey", "Munnar", "Kochi"],
        "base_price": 105000,
        "ideal_for": "Couples, Anniversaries, Serene nature retreats",
        "highlights": ["Private luxury houseboat", "Ayurvedic wellness massage", "Tea estate plantation tour"]
    },
    {
        "id": "PKG-03",
        "name": "Kashmir Paradise Odyssey & Dal Lake",
        "category": "Luxury / Scenic",
        "destinations": ["Kashmir", "Srinagar", "Gulmarg", "Pahalgam"],
        "base_price": 115000,
        "ideal_for": "Honeymooners, Scenic explorers, Luxury travelers",
        "highlights": ["Gondola Phase 2 VIP pass", "Stay in heritage Cedar houseboat", "Shikara sunset ride"]
    },
    {
        "id": "PKG-04",
        "name": "Goa Coastal Heritage & Sunset Cruise",
        "category": "Beach / Weekend Break",
        "destinations": ["Goa", "North Goa", "South Goa", "Varca"],
        "base_price": 45000,
        "ideal_for": "Young professionals, Quick weekend getaways, Beach lovers",
        "highlights": ["Beachfront 5-star resort", "Mandovi river catamaran cruise", "Water sports package"]
    },
    {
        "id": "PKG-05",
        "name": "Majestic Rajasthan Royal Palaces Tour",
        "category": "Heritage / Culture",
        "destinations": ["Rajasthan", "Jaipur", "Udaipur", "Jodhpur"],
        "base_price": 85000,
        "ideal_for": "Heritage enthusiasts, Culture & architecture seekers",
        "highlights": ["Lake Pichola private boat ride", "Amer fort sound & light show", "Royal heritage haveli stay"]
    },
    {
        "id": "PKG-06",
        "name": "Andaman Islands Coral Reef Odyssey",
        "category": "Island / Exotic",
        "destinations": ["Andaman", "Havelock", "Neil Island", "Port Blair"],
        "base_price": 125000,
        "ideal_for": "Marine lovers, Scuba divers, High LTV VIPs",
        "highlights": ["Radhanagar sunset private cabana", "Scuba dive with certified instructor", "Catamaran ferry transfers"]
    }
]

class CustomerMarketingAgent:
    """
    AI-powered operations engine for franchise customer engagement and marketing performance.
    """

    @staticmethod
    def calculate_churn_risk(customer: dict, recent_feedback: Optional[dict] = None) -> dict:
        score = 0
        reasons = []

        # 1. Inactivity evaluation
        last_date_str = customer.get("last_booking_date")
        days_inactive = 60
        if last_date_str:
            try:
                last_dt = datetime.strptime(last_date_str[:10], "%Y-%m-%d")
                days_inactive = (datetime.now() - last_dt).days
            except Exception:
                days_inactive = 60

        if days_inactive > 90:
            score += 45
            reasons.append(f"No bookings in {days_inactive} days (Exceeds 90-day retention threshold)")
        elif days_inactive > 60:
            score += 25
            reasons.append(f"Inactive for {days_inactive} days without new travel enquiries")
        elif days_inactive < 30:
            score -= 15

        # 2. Feedback Sentiment Penalty / Reward
        if recent_feedback:
            sentiment = (recent_feedback.get("sentiment") or "").lower()
            rating = recent_feedback.get("rating") or 5
            if sentiment == "negative" or rating <= 2:
                score += 35
                reasons.append(f"Unresolved negative review ({rating}/5 stars: '{recent_feedback.get('comment', '')[:40]}...')")
            elif sentiment == "neutral" or rating == 3:
                score += 15
                reasons.append("Recent neutral feedback indicates risk of brand disengagement")
            elif sentiment == "positive" or rating >= 4:
                score -= 20

        # 3. Customer Tier and Status adjustment
        status = customer.get("status") or "Active"
        if status == "Churn Risk":
            score += 20
            reasons.append("Manual churn risk flag set by branch manager")

        score = max(0, min(100, score))

        if score >= 65:
            risk_tier = "High Risk"
            suggested_action = "Immediate phone contact by Senior Travel Consultant with a 15% VIP re-engagement perk."
        elif score >= 35:
            risk_tier = "Moderate Risk"
            suggested_action = "Automated email campaign with tailored seasonal package recommendations."
        else:
            risk_tier = "Low Risk"
            suggested_action = "Healthy engagement. Regular loyalty newsletter and seasonal greetings."

        return {
            "score": score,
            "risk_tier": risk_tier,
            "days_inactive": days_inactive,
            "reasons": reasons,
            "suggested_action": suggested_action
        }

    @staticmethod
    def get_at_risk_customers(branch_id: Optional[int] = None, franchise_id: Optional[int] = None) -> List[Dict[str, Any]]:
        conn = get_connection()
        cursor = conn.cursor()

        conditions = []
        params = []
        if branch_id:
            conditions.append("c.branch_id = ?")
            params.append(branch_id)
        elif franchise_id:
            conditions.append("c.franchise_id = ?")
            params.append(franchise_id)

        where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""

        cursor.execute(f"""
            SELECT c.customer_id, c.full_name, c.city, c.tier, c.status, c.total_spend,
                   c.last_booking_date, c.preferred_destinations, b.branch_name, f.franchise_name
            FROM customers c
            LEFT JOIN branches b ON c.branch_id = b.branch_id
            LEFT JOIN franchises f ON c.franchise_id = f.franchise_id
            {where_clause}
            ORDER BY c.total_spend DESC
        """, tuple(params))
        customers = [dict(r) for r in cursor.fetchall()]

        analyzed_list = []
        for cust in customers:
            cursor.execute("""
                SELECT rating, sentiment, comment FROM customer_feedback
                WHERE customer_id = ?
                ORDER BY created_at DESC LIMIT 1
            """, (cust["customer_id"],))
            latest_fb = cursor.fetchone()
            fb_dict = dict(latest_fb) if latest_fb else None

            # Only pass minimized calculation data into churn evaluation
            minimized_calc_data = {
                "last_booking_date": cust.get("last_booking_date"),
                "status": cust.get("status")
            }
            risk_eval = CustomerMarketingAgent.calculate_churn_risk(minimized_calc_data, fb_dict)
            if risk_eval["score"] >= 35: # Moderate or High
                # Minimized output: PII like phone, email, and notes are excluded from AI analytics
                analyzed_list.append({
                    "customer_id": cust["customer_id"],
                    "full_name": cust["full_name"],
                    "city": cust["city"],
                    "tier": cust["tier"],
                    "total_spend": cust["total_spend"],
                    "branch_name": cust["branch_name"],
                    "preferred_destinations": cust["preferred_destinations"],
                    "churn_analysis": risk_eval
                })

        conn.close()
        analyzed_list.sort(key=lambda x: x["churn_analysis"]["score"], reverse=True)
        return analyzed_list

    @staticmethod
    def recommend_packages_for_customer(customer_id: int) -> Dict[str, Any]:
        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT customer_id, full_name, tier, preferred_destinations FROM customers WHERE customer_id = ?", (customer_id,))
        customer = cursor.fetchone()
        if not customer:
            conn.close()
            raise ValueError("Customer not found")

        cust_dict = dict(customer)
        pref_str = (cust_dict.get("preferred_destinations") or "").lower()
        tier = cust_dict.get("tier") or "Bronze"

        recommendations = []
        for pkg in AVAILABLE_PACKAGES:
            match_score = 60 # base score
            match_reasons = []

            # Check destination matches
            for dest in pkg["destinations"]:
                if dest.lower() in pref_str:
                    match_score += 25
                    match_reasons.append(f"Matches preferred destination '{dest}'")
                    break

            # Tier suitability
            if tier == "Platinum" and pkg["base_price"] >= 100000:
                match_score += 15
                match_reasons.append("Premium package aligned with Platinum customer spend profile")
            elif tier == "Silver" and pkg["base_price"] <= 75000:
                match_score += 15
                match_reasons.append("High value budget-optimized choice for Silver traveler")

            match_score = min(98, match_score)

            recommendations.append({
                "package_id": pkg["id"],
                "package_name": pkg["name"],
                "category": pkg["category"],
                "base_price": pkg["base_price"],
                "ideal_for": pkg["ideal_for"],
                "highlights": pkg["highlights"],
                "match_score": f"{match_score}%",
                "match_reasons": match_reasons or ["Popular seasonal favorite across your home branch network"]
            })

        recommendations.sort(key=lambda x: int(x["match_score"].replace("%", "")), reverse=True)
        conn.close()

        return {
            "customer_id": customer_id,
            "customer_name": cust_dict["full_name"],
            "tier": tier,
            "top_matches": recommendations[:3]
        }

    @staticmethod
    def generate_campaign_copy(destination: str, target_audience: str, season: str = "Winter", discount_code: str = "TRAVELSPHERE15") -> Dict[str, Any]:
        dest_clean = destination.title()
        
        meta_caption = (
            f"✨ Wanderlust calling! Discover the breathtaking magic of {dest_clean} this {season} with TravelSphere Ops. "
            f"Enjoy curated luxury accommodations, private scenic transfers, and 24/7 dedicated local concierge support. "
            f"Book by this weekend and unlock an exclusive 15% early-bird waiver with code {discount_code}! 🏔️✈️\n\n"
            f"👉 Reserve your slot: travelsphere.demo/explore\n\n"
            f"#{dest_clean.replace(' ', '')}Travel #TravelSphereOps #LuxuryGetaway #IncredibleIndia #{season}Odyssey"
        )

        sms_promo = (
            f"TravelSphere Ops Alert: Escape to {dest_clean} this {season}! Flat 15% OFF for {target_audience}. "
            f"Use code {discount_code}. Limited slots! Call your local branch or visit travelsphere.demo"
        )

        email_subject = f"Exclusive Invitation: Experience {dest_clean} in Premium Style (Save 15%)"
        email_body = f"""Dear Valued Traveler,

Winter is the most magical time to experience {dest_clean}. As part of our {target_audience} community, you are invited to reserve our flagship curated journey before public bookings open.

✨ What Your TravelSphere Experience Includes:
• Handpicked 4 & 5-Star boutique resort stays with daily complimentary breakfast
• Dedicated private chauffeurs with comprehensive regional safety certifications
• Express priority passes to major local viewpoints and cultural monuments
• Complete travel insurance and 24/7 on-ground concierge support

🎁 Exclusive Member Discount:
Apply promotional code {discount_code} during checkout to receive an instant 15% waiver on all packages confirmed this month.

Ready to pack your bags? Connect with our dedicated destination specialist today.

Warm regards,
TravelSphere Ops Client Engagement Team
Manage Every Journey. Empower Every Franchise."""

        return {
            "destination": dest_clean,
            "target_audience": target_audience,
            "season": season,
            "discount_code": discount_code,
            "channels": {
                "meta_instagram": {
                    "platform": "Meta Ads (Instagram & Facebook)",
                    "caption": meta_caption,
                    "recommended_visual": f"High-contrast scenic shot of {dest_clean} during sunrise/sunset with brand emblem badge"
                },
                "sms": {
                    "platform": "Direct SMS & WhatsApp Marketing",
                    "content": sms_promo,
                    "character_count": len(sms_promo)
                },
                "email": {
                    "platform": "Email Marketing Newsletter",
                    "subject": email_subject,
                    "body": email_body
                }
            }
        }

    @staticmethod
    def execute_reengagement(customer_id: int, user_id: int, discount_pct: int = 12, custom_message: Optional[str] = None) -> Dict[str, Any]:
        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT customer_id, full_name, tier, preferred_destinations, branch_id, franchise_id, city, communication_consent, communication_preferences FROM customers WHERE customer_id = ?", (customer_id,))
        customer = cursor.fetchone()
        if not customer:
            conn.close()
            raise ValueError("Customer not found")

        cust_dict = dict(customer)
        c_name = cust_dict["full_name"]
        branch_id = cust_dict["branch_id"]
        franchise_id = cust_dict["franchise_id"]
        consent = cust_dict.get("communication_consent")

        message_content = custom_message or (
            f"Dear {c_name}, we miss traveling with you! TravelSphere Ops has credited your account "
            f"with a {discount_pct}% VIP loyalty incentive for your next dream holiday. Connect with your "
            f"{cust_dict.get('city', 'Mumbai')} branch manager today."
        )

        dispatch_status = "Delivered (In-App Operational Touchpoint)" if consent else "Restricted (Customer Opted Out of Promotional Outreach)"
        interaction_status = "Sent - In-App" if consent else "Draft - Restricted"

        # 1. Log interaction strictly as in-app operational record (no false claim of external SMS/email/WhatsApp delivery)
        cursor.execute("""
            INSERT INTO customer_interactions (
                customer_id, channel, interaction_type, message, agent_generated, status,
                sent_by_user_id, franchise_id, branch_id
            ) VALUES (?, 'In-App Notification', 'Churn Re-engagement', ?, 1, ?, ?, ?, ?)
        """, (customer_id, message_content, interaction_status, user_id, franchise_id, branch_id))
        interaction_id = cursor.lastrowid

        # 2. Update customer status (COALESCE preserves notes when NULL)
        cursor.execute("""
            UPDATE customers
            SET status = 'Active', loyalty_points = COALESCE(loyalty_points, 0) + 200, notes = COALESCE(notes, '') || ' [AI Re-engagement offer logged]'
            WHERE customer_id = ?
        """, (customer_id,))

        conn.commit()
        conn.close()

        # 3. Trigger in-app notification via Centralized Notification Service
        NotificationService.create_notification(
            title=f"Re-engagement Dispatched: {c_name}",
            message=f"AI Customer Engagement Agent logged a {discount_pct}% re-engagement incentive for {c_name} ({cust_dict.get('city')}).",
            category="Customer Engagement",
            priority="Success",
            target_role="Branch Manager",
            franchise_id=franchise_id,
            branch_id=branch_id,
            action_route="/customers",
            related_record_type="CUSTOMER",
            related_record_id=customer_id,
            idempotency_key=f"reengage_customer_{customer_id}_{interaction_id}"
        )

        return {
            "success": True,
            "status": dispatch_status,
            "interaction_id": interaction_id,
            "customer_id": customer_id,
            "customer_name": c_name,
            "communication_consent": bool(consent),
            "promotional_dispatch_allowed": bool(consent),
            "message": "AI Re-engagement dispatched successfully as in-app operational touchpoint." if consent else "Customer opted out of promotional communications. Draft logged for internal review only; no external delivery permitted."
        }

    @staticmethod
    def recommend_offers_for_customer(customer_id: int, user_claims: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Rule-based Personalized Offer Recommendation Engine (Non-LLM).
        Matches active, unexpired, authorized offers to customer preferences and travel history.
        Enforces strict PII minimization (no phone, email, or notes accessed).
        """
        conn = get_connection()
        cursor = conn.cursor()

        # 1. Retrieve customer profile with data minimization (strictly required attributes only)
        cursor.execute("""
            SELECT customer_id, full_name, tier, preferred_destinations, franchise_id, branch_id,
                   communication_consent, communication_preferences 
            FROM customers 
            WHERE customer_id = ?
        """, (customer_id,))
        customer = cursor.fetchone()
        if not customer:
            conn.close()
            raise ValueError("Customer profile not found")

        cust_dict = dict(customer)
        c_name = cust_dict["full_name"]
        tier = cust_dict.get("tier") or "Bronze"
        c_franchise = cust_dict.get("franchise_id")
        c_branch = cust_dict.get("branch_id")
        pref_str = (cust_dict.get("preferred_destinations") or "").lower()

        # 2. Retrieve past booking destinations
        cursor.execute("SELECT package_name FROM bookings WHERE customer_id = ? OR customer_name = ?", (customer_id, c_name))
        past_packages = [r["package_name"].lower() for r in cursor.fetchall()]

        # 3. Retrieve currently active offers matching franchise/branch scope
        today_str = datetime.now().strftime("%Y-%m-%d")
        query = """
            SELECT o.*, GROUP_CONCAT(op.package_name, '||') as mapped_packages
            FROM offers o
            LEFT JOIN offer_packages op ON o.offer_id = op.offer_id
            WHERE o.status = 'ACTIVE'
              AND o.start_date <= ?
              AND o.end_date >= ?
        """
        params = [today_str, today_str]

        # Tenant isolation
        if user_claims:
            role = user_claims.get("role")
            if role == "Franchise Owner":
                query += " AND (o.franchise_id = ? OR o.franchise_id IS NULL)"
                params.append(user_claims.get("franchiseId"))
            elif role == "Branch Manager":
                query += " AND (o.branch_id = ? OR (o.branch_id IS NULL AND o.franchise_id = ?) OR (o.branch_id IS NULL AND o.franchise_id IS NULL))"
                params.extend([user_claims.get("branchId"), user_claims.get("franchiseId")])
            elif role == "Staff":
                query += " AND (o.branch_id = ? OR o.franchise_id = ? OR (o.branch_id IS NULL AND o.franchise_id IS NULL))"
                params.extend([user_claims.get("branchId"), user_claims.get("franchiseId")])
        else:
            # Match customer's franchise/branch
            query += " AND (o.franchise_id IS NULL OR o.franchise_id = ?) AND (o.branch_id IS NULL OR o.branch_id = ?)"
            params.extend([c_franchise, c_branch])

        query += " GROUP BY o.offer_id"
        cursor.execute(query, tuple(params))
        active_offers = [dict(r) for r in cursor.fetchall()]
        conn.close()

        recommendations = []
        for off in active_offers:
            raw_pkgs = off.get("mapped_packages")
            package_list = raw_pkgs.split("||") if raw_pkgs else []
            match_score = 65
            reasons = []

            # Package or destination match
            matched_pkg = None
            for p in package_list:
                p_lower = p.lower()
                if any(p_lower in past for past in past_packages):
                    match_score += 20
                    reasons.append(f"Applies to previously booked itinerary: '{p}'")
                    matched_pkg = p
                    break
                elif any(word in pref_str for word in p_lower.split()):
                    match_score += 18
                    reasons.append(f"Applies to your preferred destination package: '{p}'")
                    matched_pkg = p
                    break

            # Tier suitability
            if tier in ["Gold", "Platinum"]:
                if off["discount_type"] == "PERCENTAGE" and off["discount_value"] >= 15:
                    match_score += 15
                    reasons.append(f"High-value VIP promotion suited for {tier} tier member")
                elif off["discount_type"] == "FIXED" and off["discount_value"] >= 5000:
                    match_score += 15
                    reasons.append(f"Exclusive cash-back incentive for {tier} tier member")
            else:
                reasons.append("Standard loyalty promotion")

            match_score = min(96, match_score)

            recommendations.append({
                "offer_id": off["offer_id"],
                "title": off["title"],
                "description": off.get("description"),
                "discount_type": off["discount_type"],
                "discount_value": off["discount_value"],
                "min_booking_amount": off.get("min_booking_amount", 0.0),
                "max_discount_amount": off.get("max_discount_amount"),
                "start_date": off["start_date"],
                "end_date": off["end_date"],
                "applicable_packages": package_list,
                "match_score": f"{match_score}%",
                "match_reasons": reasons or ["Available franchise seasonal promotional offer"]
            })

        recommendations.sort(key=lambda x: int(x["match_score"].replace("%", "")), reverse=True)

        consent = bool(cust_dict.get("communication_consent"))
        return {
            "engine": "Rule-Based Personalized Offer Engine (Deterministic Non-LLM)",
            "customer_id": customer_id,
            "customer_name": c_name,
            "tier": tier,
            "communication_consent": consent,
            "promotional_status": "Opted-In (Promotional direct communications permitted)" if consent else "Opted-Out (Promotional direct communications restricted)",
            "recommended_offers": recommendations,
            "count": len(recommendations),
            "notice": "Rule-based recommendations only. Discounts must be validated at booking checkout and are never applied automatically."
        }

    @staticmethod
    def generate_thank_you_message(booking_identifier: Union[int, str]) -> Dict[str, Any]:
        """
        On-demand thank-you message generation for staff preview.
        Retrieves booking, customer, branch, and franchise details to produce
        personalized multi-channel drafts (Email, SMS, WhatsApp).
        Accepts internal numeric booking_id or public booking_reference.
        Preview-mode only; does NOT dispatch external communications.
        """
        conn = get_connection()
        cursor = conn.cursor()
        base_query = """
            SELECT bk.*,
                   c.full_name as customer_name,
                   c.email as customer_email,
                   c.phone as customer_phone,
                   c.tier as customer_tier,
                   c.communication_consent,
                   c.communication_preferences,
                   br.branch_name,
                   fr.franchise_name
            FROM bookings bk
            JOIN customers c ON bk.customer_id = c.customer_id
            LEFT JOIN branches br ON bk.branch_id = br.branch_id
            LEFT JOIN franchises fr ON bk.franchise_id = fr.franchise_id
        """
        row = None
        if isinstance(booking_identifier, int):
            cursor.execute(base_query + " WHERE bk.booking_id = ?", (booking_identifier,))
            row = cursor.fetchone()
        else:
            ident_str = str(booking_identifier).strip()
            cursor.execute(base_query + " WHERE bk.booking_reference = ?", (ident_str,))
            row = cursor.fetchone()
            if not row and ident_str.isdigit():
                cursor.execute(base_query + " WHERE bk.booking_id = ?", (int(ident_str),))
                row = cursor.fetchone()
        conn.close()

        if not row:
            raise ValueError(f"Booking with ID or Reference '{booking_identifier}' not found.")

        b = dict(row)
        booking_id = b["booking_id"]
        c_name = b.get("customer_name") or b.get("customer_name_manual") or "Valued Guest"
        pkg_name = b.get("package_name") or "Exclusive Holiday Package"
        travel_date = b.get("travel_date") or "Upcoming"
        pax = b.get("pax") or 1
        b_ref = b.get("booking_reference") or f"BK-{booking_id:04d}"
        branch_name = b.get("branch_name") or "TravelSphere Operations"
        tier = b.get("customer_tier") or "Silver"

        tier_greeting = f"As a valued {tier} tier member" if tier in ["Gold", "Platinum"] else "As our valued traveler"

        # Generate drafts for multiple channels
        email_subject = f"Thank You for Choosing TravelSphere Ops – Booking Confirmation {b_ref}"
        email_body = (
            f"Dear {c_name},\n\n"
            f"Thank you for confirming your upcoming travel with TravelSphere Ops ({branch_name})! "
            f"{tier_greeting}, we are delighted to curate your journey for '{pkg_name}'.\n\n"
            f"Booking Summary:\n"
            f"• Reference: {b_ref}\n"
            f"• Package: {pkg_name}\n"
            f"• Departure Date: {travel_date}\n"
            f"• Travelers: {pax} Guest(s)\n\n"
            f"Our dedicated operations team is finalizing your itinerary and travel vouchers. "
            f"Should you have any special requirements or inquiries, our team at {branch_name} is always at your service.\n\n"
            f"Warm regards,\n"
            f"The TravelSphere Ops Team ({branch_name})"
        )

        sms_body = (
            f"TravelSphere Ops: Thank you, {c_name}! Your booking for {pkg_name} ({b_ref}) is confirmed for {travel_date} ({pax} pax). "
            f"Vouchers will be issued shortly by {branch_name}."
        )

        whatsapp_body = (
            f"🌟 *Thank You for Booking with TravelSphere Ops!*\n\n"
            f"Dear *{c_name}*,\n"
            f"We are thrilled to welcome you on board for *{pkg_name}*!\n\n"
            f"📋 *Booking Reference:* {b_ref}\n"
            f"📅 *Departure Date:* {travel_date}\n"
            f"👥 *Travelers:* {pax} Guest(s)\n"
            f"🏢 *Servicing Branch:* {branch_name}\n\n"
            f"Your personal travel specialist is preparing all travel documentation. "
            f"Feel free to reply here if you need any assistance!\n\n"
            f"Safe travels,\n"
            f"*TravelSphere Ops Team*"
        )

        return {
            "booking_id": booking_id,
            "booking_reference": b_ref,
            "customer_id": b["customer_id"],
            "customer_name": c_name,
            "customer_email": b.get("customer_email"),
            "customer_phone": b.get("customer_phone"),
            "customer_tier": tier,
            "package_name": pkg_name,
            "travel_date": travel_date,
            "pax": pax,
            "branch_name": branch_name,
            "email_subject": email_subject,
            "email_body": email_body,
            "sms_body": sms_body,
            "whatsapp_body": whatsapp_body,
            "channel_templates": {
                "EMAIL": {"subject": email_subject, "body": email_body},
                "SMS": {"body": sms_body},
                "WHATSAPP": {"body": whatsapp_body}
            },
            "preview_mode": True,
            "external_delivery": False,
            "disclaimer": "Staff preview draft only. No external SMS, Email, or WhatsApp communications dispatched."
        }

    @staticmethod
    def generate_travel_reminder(booking_identifier: Union[int, str], reminder_type: str) -> Dict[str, Any]:
        """
        On-demand personalized travel reminder generation for staff preview.
        Supports reminder_type: 'DESTINATION_10D' and 'PRE_DEPARTURE_3D'.
        Accepts internal numeric booking_id or public booking_reference.
        Preview-mode only; does NOT dispatch external communications.
        """
        normalized_type = (reminder_type or "").strip().upper()
        if normalized_type not in ["DESTINATION_10D", "PRE_DEPARTURE_3D"]:
            raise ValueError(f"Invalid reminder type '{reminder_type}'. Must be 'DESTINATION_10D' or 'PRE_DEPARTURE_3D'.")

        conn = get_connection()
        cursor = conn.cursor()
        base_query = """
            SELECT bk.*,
                   c.full_name as customer_name,
                   c.email as customer_email,
                   c.phone as customer_phone,
                   c.tier as customer_tier,
                   c.preferred_destinations,
                   c.communication_consent,
                   c.communication_preferences,
                   br.branch_name,
                   fr.franchise_name
            FROM bookings bk
            JOIN customers c ON bk.customer_id = c.customer_id
            LEFT JOIN branches br ON bk.branch_id = br.branch_id
            LEFT JOIN franchises fr ON bk.franchise_id = fr.franchise_id
        """
        row = None
        if isinstance(booking_identifier, int):
            cursor.execute(base_query + " WHERE bk.booking_id = ?", (booking_identifier,))
            row = cursor.fetchone()
        else:
            ident_str = str(booking_identifier).strip()
            cursor.execute(base_query + " WHERE bk.booking_reference = ?", (ident_str,))
            row = cursor.fetchone()
            if not row and ident_str.isdigit():
                cursor.execute(base_query + " WHERE bk.booking_id = ?", (int(ident_str),))
                row = cursor.fetchone()
        conn.close()

        if not row:
            raise ValueError(f"Booking with ID or Reference '{booking_identifier}' not found.")

        b = dict(row)
        booking_id = b["booking_id"]
        c_name = b.get("customer_name") or "Valued Traveler"
        pkg_name = b.get("package_name") or "Holiday Itinerary"
        travel_date = b.get("travel_date") or "Upcoming"
        pax = b.get("pax") or 1
        b_ref = b.get("booking_reference") or f"BK-{booking_id:04d}"
        branch_name = b.get("branch_name") or "TravelSphere Operations"
        tier = b.get("customer_tier") or "Silver"

        if normalized_type == "DESTINATION_10D":
            title = f"Destination Advisory & Preparation: {pkg_name} (10-Day Reminder)"
            subject = f"Your Journey to {pkg_name} is 10 Days Away! – Destination Insights & Packing Guide"
            checklist = [
                "Review destination weather forecasts and pack appropriate seasonal clothing",
                "Ensure valid government photo ID / passport validity for all travelers",
                "Review daily itinerary highlights and optional adventure excursion vouchers",
                "Verify prescribed medications and personal medical essentials",
                "Check local branch emergency contact numbers and hotel concierge details"
            ]
            message = (
                f"Dear {c_name},\n\n"
                f"Your exciting journey with '{pkg_name}' is just 10 days away (Departure: {travel_date})! "
                f"To make your trip seamless and unforgettable, here are essential destination preparation tips:\n\n"
                f"Recommended Checklist:\n"
                + "\n".join(f"• {item}" for item in checklist) + "\n\n"
                f"Our operations team at {branch_name} has finalized your ground arrangements. "
                f"If you have any questions or dietary preferences, please connect with us.\n\n"
                f"Warm regards,\n"
                f"The TravelSphere Ops Team ({branch_name})"
            )
            sms_body = (
                f"TravelSphere Ops: 10 days until your departure for {pkg_name} ({b_ref}) on {travel_date}! "
                f"Please review your packing checklist and itinerary vouchers."
            )
            whatsapp_body = (
                f"✈️ *10 Days to Departure – Destination Insights!*\n\n"
                f"Dear *{c_name}*,\n"
                f"Your holiday for *{pkg_name}* departs on *{travel_date}* ({b_ref}).\n\n"
                f"📋 *Essential Checklist:*\n"
                + "\n".join(f"✅ {item}" for item in checklist) + "\n\n"
                f"Your travel consultant at *{branch_name}* is ready to assist you anytime!\n\n"
                f"Safe travels,\n"
                f"*TravelSphere Ops Team*"
            )
        else:  # PRE_DEPARTURE_3D
            title = f"Final Pre-Departure Notice: {pkg_name} (3-Day Reminder)"
            subject = f"Final Pre-Departure Alert: {pkg_name} Departs in 3 Days! (Ref: {b_ref})"
            checklist = [
                "Print or download hotel and flight / transportation vouchers to offline storage",
                "Verify luggage weight allowances and airline / transport baggage tags",
                "Double check all original identification documents and emergency contact cards",
                "Confirm airport / station pickup meeting point and driver coordinator contacts",
                "Review check-in time windows and emergency local helpline"
            ]
            message = (
                f"Dear {c_name},\n\n"
                f"Final countdown! Your departure for '{pkg_name}' is in just 3 days on {travel_date} (Booking Ref: {b_ref}).\n\n"
                f"Final Pre-Departure Checklist:\n"
                + "\n".join(f"• {item}" for item in checklist) + "\n\n"
                f"Your vouchers and hotel confirmations are confirmed by {branch_name}. "
                f"Have a wonderful and memorable vacation!\n\n"
                f"Warm regards,\n"
                f"The TravelSphere Ops Team ({branch_name})"
            )
            sms_body = (
                f"TravelSphere Ops: Final 3-day reminder for {pkg_name} ({b_ref})! "
                f"Departure is on {travel_date}. Please ensure vouchers and IDs are handy."
            )
            whatsapp_body = (
                f"🎒 *Final 3-Day Countdown to Departure!*\n\n"
                f"Dear *{c_name}*,\n"
                f"Your trip *{pkg_name}* begins on *{travel_date}* (Ref: {b_ref})!\n\n"
                f"📋 *Final Pre-Departure Checklist:*\n"
                + "\n".join(f"✅ {item}" for item in checklist) + "\n\n"
                f"We wish you a safe and extraordinary journey!\n"
                f"*TravelSphere Ops Team ({branch_name})*"
            )

        return {
            "booking_id": booking_id,
            "booking_reference": b_ref,
            "reminder_type": normalized_type,
            "customer_id": b["customer_id"],
            "customer_name": c_name,
            "customer_email": b.get("customer_email"),
            "customer_phone": b.get("customer_phone"),
            "customer_tier": tier,
            "package_name": pkg_name,
            "travel_date": travel_date,
            "destination": pkg_name,
            "pax": pax,
            "branch_name": branch_name,
            "title": title,
            "subject": subject,
            "message": message,
            "checklist": checklist,
            "email_subject": subject,
            "email_body": message,
            "sms_body": sms_body,
            "whatsapp_body": whatsapp_body,
            "channel_templates": {
                "EMAIL": {"subject": subject, "body": message},
                "SMS": {"body": sms_body},
                "WHATSAPP": {"body": whatsapp_body}
            },
            "preview_mode": True,
            "external_delivery": False,
            "disclaimer": "Staff preview draft only. No external SMS, Email, or WhatsApp communications dispatched."
        }
