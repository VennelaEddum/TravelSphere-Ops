import api from './client.js';
import { INITIAL_CUSTOMERS } from '../mock/customerData.js';
import { INITIAL_CAMPAIGNS, CHANNEL_DISTRIBUTION, FUNNEL_DATA } from '../mock/marketingData.js';
import { INITIAL_NOTIFICATIONS } from '../mock/notificationsData.js';
import { FEEDBACK_SUMMARY, RATING_DISTRIBUTION, BRANCH_SATISFACTION, INITIAL_REVIEWS } from '../mock/feedbackData.js';

// ==========================================
// 1. CUSTOMER MANAGEMENT APIS
// ==========================================
export const customerApi = {
  async getCustomers(params = {}) {
    try {
      const response = await api.get('/customers', { params });
      return response.data;
    } catch (err) {
      console.warn('Backend unavailable, using customer fallback data:', err.message);
      return {
        customers: INITIAL_CUSTOMERS,
        count: INITIAL_CUSTOMERS.length,
        data_scope: 'Offline Fallback',
        authorized_role: 'Super Admin'
      };
    }
  },

  async getCustomerStats() {
    try {
      const response = await api.get('/customers/stats/summary');
      return response.data;
    } catch (err) {
      console.warn('Backend unavailable, calculating fallback customer stats:', err.message);
      const totalSpend = INITIAL_CUSTOMERS.reduce((acc, c) => acc + (c.lifetimeValue || 0), 0);
      return {
        summary: {
          total_customers: INITIAL_CUSTOMERS.length,
          total_revenue: totalSpend,
          avg_ltv: Math.round(totalSpend / INITIAL_CUSTOMERS.length),
          platinum_count: INITIAL_CUSTOMERS.filter(c => c.tier === 'Platinum').length,
          gold_count: INITIAL_CUSTOMERS.filter(c => c.tier === 'Gold').length,
          silver_count: INITIAL_CUSTOMERS.filter(c => c.tier === 'Silver').length,
          bronze_count: INITIAL_CUSTOMERS.filter(c => c.tier === 'Bronze').length,
          churn_risk_count: 1,
          active_count: INITIAL_CUSTOMERS.length - 1
        }
      };
    }
  },

  async getCustomerDetail(customerId) {
    try {
      const response = await api.get(`/customers/${customerId}`);
      return response.data;
    } catch (err) {
      console.warn(`Backend detail unavailable for customer #${customerId}, using fallback:`, err.message);
      const fallback = INITIAL_CUSTOMERS.find(c => c.id === customerId) || INITIAL_CUSTOMERS[0];
      return {
        ...fallback,
        customer_id: fallback.id,
        full_name: fallback.name,
        total_spend: fallback.lifetimeValue,
        booking_history: fallback.history || []
      };
    }
  },

  async createCustomer(customerData) {
    try {
      const response = await api.post('/customers', customerData);
      return response.data;
    } catch (err) {
      console.error('Error creating customer:', err.message);
      throw err;
    }
  },

  async updateCustomer(customerId, customerData) {
    try {
      const response = await api.put(`/customers/${customerId}`, customerData);
      return response.data;
    } catch (err) {
      console.error('Error updating customer:', err.message);
      throw err;
    }
  },

  async deleteCustomer(customerId) {
    try {
      const response = await api.delete(`/customers/${customerId}`);
      return response.data;
    } catch (err) {
      console.error('Error deleting customer:', err.message);
      throw err;
    }
  }
};

// ==========================================
// 2. MARKETING & CAMPAIGNS APIS
// ==========================================
export const marketingApi = {
  async getCampaigns(params = {}) {
    try {
      const response = await api.get('/marketing/campaigns', { params });
      return response.data;
    } catch (err) {
      console.warn('Backend unavailable, using campaigns fallback data:', err.message);
      return {
        campaigns: INITIAL_CAMPAIGNS,
        count: INITIAL_CAMPAIGNS.length,
        data_scope: 'Offline Fallback'
      };
    }
  },

  async getMarketingStats() {
    try {
      const response = await api.get('/marketing/stats');
      return response.data;
    } catch (err) {
      console.warn('Backend unavailable, using fallback marketing stats:', err.message);
      const totalBudget = INITIAL_CAMPAIGNS.reduce((acc, c) => acc + c.budget, 0);
      const totalSpend = INITIAL_CAMPAIGNS.reduce((acc, c) => acc + c.spend, 0);
      const totalLeads = INITIAL_CAMPAIGNS.reduce((acc, c) => acc + c.leads, 0);
      const totalConversions = INITIAL_CAMPAIGNS.reduce((acc, c) => acc + c.conversions, 0);
      return {
        metrics: {
          total_campaigns: INITIAL_CAMPAIGNS.length,
          total_budget: totalBudget,
          total_spend: totalSpend,
          total_leads: totalLeads,
          total_conversions: totalConversions,
          avg_roi: '348%',
          overall_conversion_rate: '8.4%',
          active_campaigns: INITIAL_CAMPAIGNS.filter(c => c.status === 'Active').length
        },
        channel_distribution: CHANNEL_DISTRIBUTION,
        funnel_data: FUNNEL_DATA
      };
    }
  },

  async createCampaign(campaignData) {
    try {
      const response = await api.post('/marketing/campaigns', campaignData);
      return response.data;
    } catch (err) {
      console.error('Error creating campaign:', err.message);
      throw err;
    }
  },

  async updateCampaign(campaignId, campaignData) {
    try {
      const response = await api.put(`/marketing/campaigns/${campaignId}`, campaignData);
      return response.data;
    } catch (err) {
      console.error('Error updating campaign:', err.message);
      throw err;
    }
  },

  async deleteCampaign(campaignId) {
    try {
      const response = await api.delete(`/marketing/campaigns/${campaignId}`);
      return response.data;
    } catch (err) {
      console.error('Error deleting campaign:', err.message);
      throw err;
    }
  },

  async getLeads(params = {}) {
    try {
      const response = await api.get('/marketing/leads', { params });
      return response.data;
    } catch (err) {
      console.warn('Error fetching leads:', err.message);
      return { leads: [], count: 0 };
    }
  },

  async createLead(leadData) {
    try {
      const response = await api.post('/marketing/leads', leadData);
      return response.data;
    } catch (err) {
      console.error('Error creating lead:', err.message);
      throw err;
    }
  }
};

// ==========================================
// 3. NOTIFICATIONS ENGINE APIS
// ==========================================
export const notificationsApi = {
  async getNotifications(params = {}) {
    try {
      const response = await api.get('/notifications', { params });
      return response.data;
    } catch (err) {
      console.warn('Backend unavailable, using fallback notifications:', err.message);
      return {
        notifications: INITIAL_NOTIFICATIONS,
        total: INITIAL_NOTIFICATIONS.length,
        unread_count: INITIAL_NOTIFICATIONS.filter(n => !n.isRead).length
      };
    }
  },

  async markAsRead(notificationId) {
    try {
      const response = await api.put(`/notifications/${notificationId}/read`);
      return response.data;
    } catch (err) {
      console.warn('Failed to mark read on backend:', err.message);
      return { success: true };
    }
  },

  async markAllAsRead() {
    try {
      const response = await api.post('/notifications/mark-all-read');
      return response.data;
    } catch (err) {
      console.warn('Failed to mark all read on backend:', err.message);
      return { success: true };
    }
  },

  async createNotification(notificationData) {
    try {
      const response = await api.post('/notifications', notificationData);
      return response.data;
    } catch (err) {
      console.error('Error creating notification:', err.message);
      throw err;
    }
  },

  async evaluateReminders(referenceDate = null) {
    try {
      const params = referenceDate ? { reference_date: referenceDate } : {};
      const response = await api.post('/reminders/evaluate', null, { params });
      return response.data;
    } catch (err) {
      console.error('Error evaluating travel reminders:', err.message);
      throw err;
    }
  }
};

// ==========================================
// 4. CUSTOMER FEEDBACK APIS
// ==========================================
export const feedbackApi = {
  async getFeedback(params = {}) {
    try {
      const response = await api.get('/feedback', { params });
      return response.data;
    } catch (err) {
      console.warn('Backend unavailable, using fallback feedback:', err.message);
      return { reviews: INITIAL_REVIEWS, count: INITIAL_REVIEWS.length };
    }
  },

  async getFeedbackSummary() {
    try {
      const response = await api.get('/feedback/summary');
      return response.data;
    } catch (err) {
      console.warn('Backend unavailable, using fallback feedback summary:', err.message);
      return {
        summary: FEEDBACK_SUMMARY,
        branchSatisfaction: BRANCH_SATISFACTION,
        ratingDistribution: RATING_DISTRIBUTION
      };
    }
  },

  async submitFeedback(data) {
    try {
      const response = await api.post('/feedback', data);
      return response.data;
    } catch (err) {
      console.error('Error submitting feedback:', err.message);
      throw err;
    }
  },

  async respondFeedback(feedbackId, responseText) {
    try {
      const response = await api.put(`/feedback/${feedbackId}/respond`, { officialResponse: responseText });
      return response.data;
    } catch (err) {
      console.error('Error responding to feedback:', err.message);
      throw err;
    }
  }
};

// ==========================================
// 5. CUSTOMER MARKETING AI AGENT APIS
// ==========================================
export const customerMarketingAgentApi = {
  async getChurnRisks() {
    try {
      const response = await api.get('/agent/customer-marketing/churn-risks');
      return response.data;
    } catch (err) {
      console.warn('Backend AI agent unavailable, using mock churn evaluation:', err.message);
      return {
        at_risk_customers: [
          {
            customer_id: 12,
            full_name: 'Vikram Sethi',
            city: 'Nagpur',
            tier: 'Bronze',
            total_spend: 30000,
            preferred_destinations: 'Himachal',
            churn_analysis: {
              score: 100,
              risk_tier: 'High Risk',
              days_inactive: 103,
              reasons: ['No bookings in 103 days', 'Unresolved negative review on refund communication delay'],
              suggested_action: 'Immediate phone outreach with a 15% VIP re-engagement perk.'
            }
          }
        ],
        count: 1
      };
    }
  },

  async getRecommendations(customerId) {
    try {
      const response = await api.get(`/agent/customer-marketing/recommendations/${customerId}`);
      return response.data;
    } catch (err) {
      console.warn('Backend recommendations unavailable, generating fallback:', err.message);
      return {
        customer_id: customerId,
        customer_name: 'Valued Traveler',
        tier: 'Platinum',
        top_matches: [
          {
            package_id: 'PKG-02',
            package_name: 'Kerala Backwaters & Houseboat Extravaganza',
            category: 'Relaxation / Nature',
            base_price: 105000,
            match_score: '98%',
            match_reasons: ['Matches preferred destination Kerala', 'Premium luxury tier match']
          },
          {
            package_id: 'PKG-01',
            package_name: 'Himachal Snow Paradise & Solang Valley',
            category: 'Adventure / Winter',
            base_price: 98000,
            match_score: '88%',
            match_reasons: ['Matches preferred destination Himachal']
          }
        ]
      };
    }
  },

  async generateCampaignCopy(params) {
    try {
      const response = await api.post('/agent/customer-marketing/generate-copy', params);
      return response.data;
    } catch (err) {
      console.warn('Backend copy generator unavailable, generating fallback copy:', err.message);
      const dest = params.destination || 'Himachal Pradesh';
      return {
        destination: dest,
        target_audience: params.targetAudience,
        channels: {
          meta_instagram: {
            platform: 'Meta Ads (Instagram & Facebook)',
            caption: `✨ Wanderlust calling! Discover the breathtaking magic of ${dest} this Winter with TravelSphere Ops. Enjoy 15% OFF with code ${params.discountCode || 'TRAVELSPHERE15'}! 🏔️✈️`
          },
          sms: {
            platform: 'Direct SMS & WhatsApp Marketing',
            content: `TravelSphere Ops Alert: Escape to ${dest}! Flat 15% OFF with code ${params.discountCode || 'TRAVELSPHERE15'}. Call local branch now!`
          },
          email: {
            platform: 'Email Marketing Newsletter',
            subject: `Exclusive Invitation: Experience ${dest} in Premium Style (Save 15%)`,
            body: `Dear Valued Traveler,\n\nExperience ${dest} with handpicked boutique stays, certified chauffeurs, and dedicated 24/7 concierge support.\n\nWarm regards,\nTravelSphere Ops Team`
          }
        }
      };
    }
  },

  async triggerReengagement(params) {
    try {
      const response = await api.post('/agent/customer-marketing/reengage', params);
      return response.data;
    } catch (err) {
      console.warn('Backend re-engagement touchpoint simulated:', err.message);
      return {
        success: true,
        message: 'Re-engagement incentive touchpoint recorded successfully (offline fallback).'
      };
    }
  },

  async getOfferRecommendations(customerId) {
    try {
      const response = await api.get(`/agent/customer-marketing/offer-recommendations/${customerId}`);
      return response.data;
    } catch (err) {
      console.warn('Backend AI offer recommendations unavailable, generating fallback:', err.message);
      return {
        customer_id: customerId,
        customer_name: 'Valued Traveler',
        tier: 'Gold',
        recommended_offers: [
          {
            offer_id: 1,
            title: 'Kerala Backwaters Monsoon Special',
            description: 'Flat 15% discount for houseboat departures.',
            discount_type: 'PERCENTAGE',
            discount_value: 15.0,
            match_score: '95%',
            match_reasons: ['Matches preferred destination Kerala', 'VIP Gold tier incentive'],
            applicable_packages: ['Kerala Backwaters & Houseboat Extravaganza']
          }
        ],
        count: 1
      };
    }
  },

  async generateThankYou(bookingIdentifier) {
    const payload = typeof bookingIdentifier === 'number'
      ? { bookingId: bookingIdentifier }
      : { bookingReference: String(bookingIdentifier) };
    const response = await api.post('/agent/customer-marketing/generate-thank-you', payload);
    return response.data;
  },

  async generateReminder(bookingIdentifier, reminderType = 'DESTINATION_10D') {
    const payload = typeof bookingIdentifier === 'number'
      ? { bookingId: bookingIdentifier, reminderType }
      : { bookingReference: String(bookingIdentifier), reminderType };
    const response = await api.post('/agent/customer-marketing/generate-reminder', payload);
    return response.data;
  }
};

// ==========================================
// 6. BOOKINGS MANAGEMENT APIS
// ==========================================
export const bookingsApi = {
  async getBookings(params = {}) {
    const response = await api.get('/bookings', { params });
    return response.data;
  },

  async getBooking(bookingId) {
    const response = await api.get(`/bookings/${bookingId}`);
    return response.data;
  },

  async createBooking(bookingData) {
    try {
      const response = await api.post('/bookings', bookingData);
      return response.data;
    } catch (err) {
      console.error('Error creating booking on backend:', err.message);
      throw err;
    }
  },

  async updateBooking(bookingId, updateData) {
    try {
      const response = await api.put(`/bookings/${bookingId}`, updateData);
      return response.data;
    } catch (err) {
      console.error('Error updating booking on backend:', err.message);
      throw err;
    }
  },

  async deleteBooking(bookingId) {
    const response = await api.delete(`/bookings/${bookingId}`);
    return response.data;
  },

  async refundBooking(bookingId, refundData = {}) {
    try {
      const response = await api.post(`/bookings/${bookingId}/refund`, refundData);
      return response.data;
    } catch (err) {
      console.error('Error processing refund on backend:', err.message);
      throw err;
    }
  }
};

// ==========================================
// 6A. TOUR PACKAGE, PARTNER & ITINERARY APIS
// ==========================================
export const packagesApi = {
  getPackages(params = {}) {
    return api.get('/packages', { params }).then((response) => response.data);
  },
  getPackage(packageId) {
    return api.get(`/packages/${packageId}`).then((response) => response.data);
  },
  getPackageStats() {
    return api.get('/packages/stats').then((response) => response.data);
  },
  createPackage(payload) {
    return api.post('/packages', payload).then((response) => response.data);
  },
  updatePackage(packageId, payload) {
    return api.put(`/packages/${packageId}`, payload).then((response) => response.data);
  },
  setPackageStatus(packageId, status) {
    return api.patch(`/packages/${packageId}/status`, null, { params: { status } }).then((response) => response.data);
  },
  deletePackage(packageId) {
    return api.delete(`/packages/${packageId}`).then((response) => response.data);
  }
};

export const partnersApi = {
  getPartners(params = {}) {
    return api.get('/partners', { params }).then((response) => response.data);
  },
  getPartner(partnerId) {
    return api.get(`/partners/${partnerId}`).then((response) => response.data);
  },
  getPartnerStats() {
    return api.get('/partners/stats').then((response) => response.data);
  },
  createPartner(payload) {
    return api.post('/partners', payload).then((response) => response.data);
  },
  updatePartner(partnerId, payload) {
    return api.put(`/partners/${partnerId}`, payload).then((response) => response.data);
  },
  setPartnerStatus(partnerId, active) {
    return api.patch(`/partners/${partnerId}/status`, null, { params: { active } }).then((response) => response.data);
  },
  deletePartner(partnerId) {
    return api.delete(`/partners/${partnerId}`).then((response) => response.data);
  }
};

export const itinerariesApi = {
  getItineraries(params = {}) {
    return api.get('/itineraries', { params }).then((response) => response.data);
  },
  getItinerary(itineraryId) {
    return api.get(`/itineraries/${itineraryId}`).then((response) => response.data);
  },
  createItinerary(payload) {
    return api.post('/itineraries', payload).then((response) => response.data);
  },
  updateItinerary(itineraryId, payload) {
    return api.put(`/itineraries/${itineraryId}`, payload).then((response) => response.data);
  },
  addDay(itineraryId, payload) {
    return api.post(`/itineraries/${itineraryId}/days`, payload).then((response) => response.data);
  },
  updateDay(dayId, payload) {
    return api.put(`/itinerary-days/${dayId}`, payload).then((response) => response.data);
  },
  deleteDay(dayId) {
    return api.delete(`/itinerary-days/${dayId}`).then((response) => response.data);
  },
  deleteItinerary(itineraryId) {
    return api.delete(`/itineraries/${itineraryId}`).then((response) => response.data);
  },
  publishItinerary(itineraryId) {
    return api.post(`/itineraries/${itineraryId}/publish`).then((response) => response.data);
  },
  markReady(itineraryId) {
    return api.post(`/itineraries/${itineraryId}/ready`).then((response) => response.data);
  },
  getHistory(itineraryId) {
    return api.get(`/itineraries/${itineraryId}/history`).then((response) => response.data);
  }
};

// ==========================================
// 7. OFFERS & PROMOTIONS APIS
// ==========================================
export const offersApi = {
  async getOffers(params = {}) {
    try {
      const response = await api.get('/offers', { params });
      return response.data;
    } catch (err) {
      console.warn('Error fetching offers from backend:', err.message);
      return { offers: [], count: 0 };
    }
  },

  async getActiveOffers() {
    try {
      const response = await api.get('/offers/active');
      return response.data;
    } catch (err) {
      console.warn('Error fetching active offers:', err.message);
      return { active_offers: [], count: 0 };
    }
  },

  async getOfferDetail(offerId) {
    try {
      const response = await api.get(`/offers/${offerId}`);
      return response.data;
    } catch (err) {
      console.error('Error fetching offer detail:', err.message);
      throw err;
    }
  },

  async createOffer(offerData) {
    try {
      const response = await api.post('/offers', offerData);
      return response.data;
    } catch (err) {
      console.error('Error creating offer:', err.message);
      throw err;
    }
  },

  async updateOffer(offerId, offerData) {
    try {
      const response = await api.put(`/offers/${offerId}`, offerData);
      return response.data;
    } catch (err) {
      console.error('Error updating offer:', err.message);
      throw err;
    }
  },

  async deactivateOffer(offerId) {
    try {
      const response = await api.delete(`/offers/${offerId}`);
      return response.data;
    } catch (err) {
      console.error('Error deactivating offer:', err.message);
      throw err;
    }
  },

  async validateOffer(payload) {
    try {
      const response = await api.post('/offers/validate', payload);
      return response.data;
    } catch (err) {
      console.error('Error validating offer:', err.message);
      throw err;
    }
  }
};
