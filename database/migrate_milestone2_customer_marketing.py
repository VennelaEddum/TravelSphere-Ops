"""
TRAVELSPHERE OPS - Milestone 2 Database Migration
Creates Customer Relationship, Marketing Campaign, Notification Engine, 
and Feedback/Interaction tables, and non-destructively links Bookings.
"""
import sqlite3
import os
import json
from datetime import datetime

# Import connection helper
import sys
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from database.db_connection import get_connection

def migrate_milestone2():
    conn = get_connection()
    cursor = conn.cursor()
    print("Beginning Milestone 2 Database Migration for TravelSphere Ops...")

    # 1. Create customers table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS customers (
            customer_id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            phone TEXT,
            city TEXT,
            tier TEXT DEFAULT 'Bronze',
            status TEXT DEFAULT 'Active',
            total_spend REAL DEFAULT 0.0,
            bookings_count INTEGER DEFAULT 0,
            loyalty_points INTEGER DEFAULT 0,
            preferred_destinations TEXT,
            franchise_id INTEGER REFERENCES franchises(franchise_id),
            branch_id INTEGER REFERENCES branches(branch_id),
            assigned_staff_id INTEGER REFERENCES users(id),
            notes TEXT,
            last_booking_date TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    print("Verified/created 'customers' table.")

    # 2. Add customer_id column to bookings if not already present
    cursor.execute("PRAGMA table_info(bookings)")
    booking_columns = [col[1] for col in cursor.fetchall()]
    if "customer_id" not in booking_columns:
        cursor.execute("ALTER TABLE bookings ADD COLUMN customer_id INTEGER REFERENCES customers(customer_id)")
        print("Non-destructively added 'customer_id' foreign key column to 'bookings'.")
    else:
        print("Column 'customer_id' already present in 'bookings'.")

    # 3. Create campaigns table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS campaigns (
            campaign_id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            channel TEXT NOT NULL,
            target_audience TEXT,
            status TEXT DEFAULT 'Active',
            budget REAL DEFAULT 0.0,
            spend REAL DEFAULT 0.0,
            leads_count INTEGER DEFAULT 0,
            conversions_count INTEGER DEFAULT 0,
            cpc REAL DEFAULT 0.0,
            roi TEXT DEFAULT '0%',
            revenue_generated REAL DEFAULT 0.0,
            start_date TEXT,
            end_date TEXT,
            franchise_id INTEGER REFERENCES franchises(franchise_id),
            branch_id INTEGER REFERENCES branches(branch_id),
            created_by INTEGER REFERENCES users(id),
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    print("Verified/created 'campaigns' table.")

    # 4. Create campaign_leads table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS campaign_leads (
            lead_id INTEGER PRIMARY KEY AUTOINCREMENT,
            campaign_id INTEGER REFERENCES campaigns(campaign_id),
            customer_id INTEGER REFERENCES customers(customer_id),
            lead_name TEXT NOT NULL,
            email TEXT,
            phone TEXT,
            source_channel TEXT,
            status TEXT DEFAULT 'New',
            notes TEXT,
            franchise_id INTEGER REFERENCES franchises(franchise_id),
            branch_id INTEGER REFERENCES branches(branch_id),
            assigned_staff_id INTEGER REFERENCES users(id),
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    print("Verified/created 'campaign_leads' table.")

    # 5. Create notifications table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS notifications (
            notification_id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            category TEXT DEFAULT 'System',
            priority TEXT DEFAULT 'Info',
            target_role TEXT DEFAULT 'All',
            user_id INTEGER REFERENCES users(id),
            franchise_id INTEGER REFERENCES franchises(franchise_id),
            branch_id INTEGER REFERENCES branches(branch_id),
            is_read INTEGER DEFAULT 0,
            action_route TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    print("Verified/created 'notifications' table.")

    # 6. Create customer_feedback table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS customer_feedback (
            feedback_id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER REFERENCES customers(customer_id),
            customer_name TEXT NOT NULL,
            booking_id INTEGER REFERENCES bookings(booking_id),
            tour_package TEXT NOT NULL,
            rating INTEGER NOT NULL,
            nps_score INTEGER DEFAULT 8,
            sentiment TEXT DEFAULT 'Positive',
            comment TEXT,
            response_status TEXT DEFAULT 'Pending Action',
            official_response TEXT,
            franchise_id INTEGER REFERENCES franchises(franchise_id),
            branch_id INTEGER REFERENCES branches(branch_id),
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    print("Verified/created 'customer_feedback' table.")

    # 7. Create customer_interactions table (for AI agent logging & staff notes)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS customer_interactions (
            interaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER REFERENCES customers(customer_id),
            channel TEXT DEFAULT 'Email',
            interaction_type TEXT DEFAULT 'Promotion',
            message TEXT NOT NULL,
            agent_generated INTEGER DEFAULT 0,
            status TEXT DEFAULT 'Sent',
            sent_by_user_id INTEGER REFERENCES users(id),
            franchise_id INTEGER REFERENCES franchises(franchise_id),
            branch_id INTEGER REFERENCES branches(branch_id),
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    print("Verified/created 'customer_interactions' table.")

    # ==================== SEED INITIAL DATA ====================

    # Check if customers already exist
    cursor.execute("SELECT COUNT(*) as count FROM customers")
    if cursor.fetchone()["count"] == 0:
        print("Seeding initial customers...")
        initial_customers = [
            # ID, Name, Email, Phone, City, Tier, Status, TotalSpend, BookingsCount, LoyaltyPoints, PreferredDest, FranchiseId, BranchId, StaffId, Notes, LastBookingDate
            (1, "Aarav Sharma", "aarav.sharma@travelsphere.demo", "+91 98201 11001", "Mumbai", "Platinum", "Active", 78000.0, 1, 780, "Rajasthan, Kerala", 1, 1, 4, "High-value family vacationer", "2026-11-19"),
            (2, "Deepak & Neha Mehta", "mehta.family@travelsphere.demo", "+91 98202 22002", "Mumbai", "Gold", "Active", 115000.0, 1, 1150, "Kerala, Goa", 1, 1, 4, "Luxury houseboat enthusiasts", "2026-11-19"),
            (3, "Priya Nair", "priya.nair@travelsphere.demo", "+91 98203 33003", "Mumbai", "Silver", "Active", 42000.0, 1, 420, "Goa, Pondicherry", 1, 1, 4, "Prefers weekend beach retreats", "2026-11-19"),
            (4, "Vikram Rathore", "vikram.rathore@travelsphere.demo", "+91 98204 44004", "Mumbai", "Gold", "Active", 95000.0, 1, 950, "Kashmir, Himachal", 1, 1, 4, "Mountain trek enthusiast", "2026-11-19"),
            (5, "Kiran Reddy", "kiran.reddy@travelsphere.demo", "+91 98491 55005", "Hyderabad", "Silver", "Active", 64000.0, 1, 640, "Golden Triangle, Agra", 2, 3, None, "Cultural heritage traveler", "2026-11-19"),
            (6, "Aarav Malhotra", "aarav.m@gmail.com", "+91 98201 44521", "Mumbai", "Platinum", "Active", 245000.0, 4, 2450, "Kerala, Himachal, Andaman", 1, 1, 4, "VIP frequent flyer. Prefers 5-star accommodations.", "2026-11-18"),
            (7, "Pooja Deshmukh", "pooja.desh@outlook.com", "+91 98190 22310", "Mumbai", "Gold", "Active", 82000.0, 2, 820, "Goa, Rajasthan", 1, 1, 4, "Loyal couple travel customer", "2026-11-14"),
            (8, "Rahul Sundaram", "rahul.sundaram@infosys.com", "+91 97411 99882", "Bengaluru", "Platinum", "Active", 380000.0, 5, 3800, "Kashmir, Himachal, Europe, Sikkim", 2, 5, None, "Tech corporate executive. High spend limit.", "2026-11-15"),
            (9, "Sanjay Reddy", "sanjay.reddy@techm.com", "+91 98490 11234", "Hyderabad", "Gold", "Active", 195000.0, 3, 1950, "Kashmir, Kerala, Goa", 2, 3, None, "Prefers customized private itineraries.", "2026-11-10"),
            (10, "Kavita Chawla", "kavita.c@yahoo.in", "+91 94221 55660", "Nagpur", "Silver", "Active", 77000.0, 1, 770, "Rajasthan, Gujarat", 3, 4, None, "First time traveler with Nagpur branch.", "2026-10-10"),
            (11, "Rohan Joshi", "rohan.joshi@gmail.com", "+91 98220 77881", "Pune", "Gold", "Active", 140000.0, 2, 1400, "Himachal, Goa", 1, 2, None, "Adventure sports and road-trip lover.", "2026-09-22"),
            (12, "Vikram Sethi", "vikram.sethi@gmail.com", "+91 94220 99887", "Nagpur", "Bronze", "Churn Risk", 30000.0, 1, 300, "Himachal", 3, 4, None, "Disgruntled over previous refund delay. Candidate for AI re-engagement offer.", "2026-08-15")
        ]

        cursor.executemany("""
            INSERT INTO customers (
                customer_id, full_name, email, phone, city, tier, status, total_spend,
                bookings_count, loyalty_points, preferred_destinations, franchise_id,
                branch_id, assigned_staff_id, notes, last_booking_date
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, initial_customers)
        print(f"Seeded {len(initial_customers)} customer records.")

    # Link existing bookings to customers
    booking_customer_links = [
        (1, 1), # TS-BK-2026-901 -> Aarav Sharma
        (2, 2), # TS-BK-2026-902 -> Deepak & Neha Mehta
        (3, 3), # TS-BK-2026-903 -> Priya Nair
        (4, 4), # TS-BK-2026-904 -> Vikram Rathore
        (5, 5)  # TS-BK-2026-905 -> Kiran Reddy
    ]
    for b_id, c_id in booking_customer_links:
        cursor.execute("UPDATE bookings SET customer_id = ? WHERE booking_id = ?", (c_id, b_id))
    print("Linked existing bookings to customer profiles.")

    # Check if campaigns already exist
    cursor.execute("SELECT COUNT(*) as count FROM campaigns")
    if cursor.fetchone()["count"] == 0:
        print("Seeding initial marketing campaigns...")
        initial_campaigns = [
            (1, "Winter Wonderland Himachal Snow Campaign", "Meta Ads (Instagram & FB)", "All Branches", "Active", 85000.0, 72000.0, 380, 42, 18.5, "380%", 320000.0, "2026-11-01", "2026-12-15", 1, 1, 1),
            (2, "Goa Weekend Getaway Flash Sale", "Google Search Ads", "Mumbai & Pune", "Active", 50000.0, 48000.0, 290, 35, 22.0, "310%", 195000.0, "2026-11-10", "2026-11-30", 1, 1, 2),
            (3, "Kerala Serene Backwaters Email Blast", "Email Marketing (Loyalty)", "Bengaluru Tech Corridor", "Active", 15000.0, 14200.0, 185, 24, 8.0, "540%", 95000.0, "2026-11-05", "2026-11-25", 2, 5, 1),
            (4, "Kashmir Paradise Honeymoon Special", "Influencer & YouTube Collab", "Hyderabad Premium", "Active", 70000.0, 68000.0, 240, 20, 35.0, "260%", 210000.0, "2026-11-01", "2026-11-30", 2, 3, 1),
            (5, "Nagpur Central Travel Expo & Print Ads", "Offline Newspapers & Banners", "Nagpur & Vidarbha", "Active", 45000.0, 44000.0, 110, 12, 45.0, "140%", 65000.0, "2026-11-08", "2026-11-22", 3, 4, 1)
        ]

        cursor.executemany("""
            INSERT INTO campaigns (
                campaign_id, title, channel, target_audience, status, budget, spend,
                leads_count, conversions_count, cpc, roi, revenue_generated,
                start_date, end_date, franchise_id, branch_id, created_by
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, initial_campaigns)
        print(f"Seeded {len(initial_campaigns)} campaign records.")

    # Check if notifications already exist
    cursor.execute("SELECT COUNT(*) as count FROM notifications")
    if cursor.fetchone()["count"] == 0:
        print("Seeding initial notifications...")
        initial_notifications = [
            (1, "Nagpur Revenue Alert: Deficit Exceeds Threshold", "Nagpur branch has fallen below the 75% achievement threshold (Current: 71.43%). Head office intervention recommended.", "Branch Performance", "Critical", "All", None, 3, 4, 0, "/performance"),
            (2, "Low Inventory Alert: Kerala Backwaters (2 Slots Remaining)", "Only 2 available slots remain for Kerala Backwaters departure on 20 Nov 2026. Review extra room allotment.", "Inventory", "Warning", "All", None, 1, 1, 0, "/packages"),
            (3, "Audit Warning: High Cancellation Rate Flagged", "Nagpur outlet recorded 18 cancellations out of 110 bookings (16.36%). Audit ticket AUD-2026-08 generated for review.", "System", "Critical", "Super Admin", None, 3, 4, 0, "/audit"),
            (4, "Booking Confirmed: Aarav Malhotra (₹1,02,000)", "Full payment received and travel manifest confirmed for 3 pax to Kerala Backwaters.", "Bookings", "Info", "All", None, 1, 1, 1, "/bookings"),
            (5, "Staff Schedule Check: 8 of 9 Agents Checked In", "Morning shift operational. Ankita Sawant marked on pre-approved leave.", "Staff", "Info", "Branch Manager", None, 1, 1, 1, "/staff"),
            (6, "Monthly Royalty Payment Settled: Bengaluru", "Franchise royalty fee of ₹40,000 for October-November period processed successfully by Bengaluru outlet.", "Finance", "Info", "Franchise Owner", None, 2, 5, 1, "/finance"),
            (7, "Churn Risk Alert: Vikram Sethi (Nagpur)", "AI Engagement Agent detected customer inactivity for 103 days with unresolved refund feedback. Re-engagement promo suggested.", "Customer Engagement", "Warning", "Branch Manager", None, 3, 4, 0, "/customers"),
            (8, "Campaign Optimization: Himachal Snow Meta Ads", "Himachal Snow Campaign ROI reached 380% with 42 conversions. Recommended increasing daily spend by 15%.", "Marketing", "Success", "All", None, 1, 1, 0, "/marketing")
        ]

        cursor.executemany("""
            INSERT INTO notifications (
                notification_id, title, message, category, priority, target_role,
                user_id, franchise_id, branch_id, is_read, action_route
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, initial_notifications)
        print(f"Seeded {len(initial_notifications)} notification records.")

    # Check if customer_feedback already exists
    cursor.execute("SELECT COUNT(*) as count FROM customer_feedback")
    if cursor.fetchone()["count"] == 0:
        print("Seeding customer feedback...")
        initial_feedback = [
            (1, 6, "Aarav Malhotra", 1, "Kerala Backwaters & Tea Gardens", 5, 10, "Positive", "The houseboat experience in Alleppey was magnificent. Freshly cooked Karimeen fish and sunset on Vembanad lake made our anniversary trip unforgettable. Seamless coordination from Mumbai office!", "Responded", "Thank you Aarav! We are delighted you enjoyed your anniversary celebration with us.", 1, 1),
            (2, 8, "Rahul Sundaram", 3, "Himachal Snow Paradise", 5, 10, "Positive", "Exceptional tour leadership by our guide Amit Verma. Snow gear arrangements at Solang valley were top-notch and our cab driver was courteous and safe across winding mountain roads.", "Responded", "We appreciate the kind words, Rahul! We will pass your praise along to Amit Verma.", 2, 5),
            (3, 7, "Pooja Deshmukh", 2, "Goa Coastal Weekend Break", 5, 9, "Positive", "Quick and responsive booking support from Utkarsh at the Mumbai outlet. The resort in Varca was calm, clean, and right on the beach.", "Responded", "Glad you had a refreshing break, Pooja!", 1, 1),
            (4, 12, "Vikram Sethi", 4, "Himachal Snow Paradise", 2, 3, "Negative", "Had to cancel due to personal reasons. While the refund was processed, communication from the local Nagpur branch representative took over 48 hours to confirm cancellation terms.", "Pending Action", None, 3, 4),
            (5, 9, "Sanjay Reddy", 5, "Kashmir Paradise Odyssey", 4, 8, "Positive", "Scenic tour and great Shikara ride in Dal lake. The Gondola queue was long on Day 3, but the views from Phase 2 were completely worth it.", "Responded", "Thank you Sanjay. We are currently implementing VIP express gondola passes to reduce queue wait times.", 2, 3)
        ]

        cursor.executemany("""
            INSERT INTO customer_feedback (
                feedback_id, customer_id, customer_name, booking_id, tour_package,
                rating, nps_score, sentiment, comment, response_status,
                official_response, franchise_id, branch_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, initial_feedback)
        print(f"Seeded {len(initial_feedback)} feedback records.")

    conn.commit()
    conn.close()
    print("Milestone 2 Database Migration completed successfully!")

if __name__ == "__main__":
    migrate_milestone2()
