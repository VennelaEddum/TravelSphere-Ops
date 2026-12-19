const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

function authHeaders() {
  const token =
    localStorage.getItem("travelsphere_token") ||
    localStorage.getItem("token") ||
    localStorage.getItem("access_token");
  return {
    "Content-Type": "application/json",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: { ...authHeaders(), ...(options.headers || {}) },
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = Array.isArray(data.detail)
      ? data.detail.map((d) => d.msg).join(", ")
      : data.detail;
    throw new Error(detail || data.message || `Request failed (${res.status})`);
  }
  return data;
}

export const workforceApi = {
  getStaff: (branchId = null, filters = {}) => {
    const params = new URLSearchParams();
    if (branchId) params.set("branch_id", String(branchId));
    Object.entries(filters).forEach(([key, value]) => {
      if (value) params.set(key, String(value));
    });
    const query = params.toString();
    return request(`/api/v1/workforce/staff${query ? `?${query}` : ""}`);
  },
  updateStaff: (userId, body) =>
    request(`/api/v1/workforce/staff/${userId}`, { method: "PUT", body: JSON.stringify(body) }),

  getLeaves: (status = "All") =>
    request(`/api/v1/workforce/leaves?status=${encodeURIComponent(status)}`),
  createLeave: (body) =>
    request(`/api/v1/workforce/leaves`, { method: "POST", body: JSON.stringify(body) }),
  reviewLeave: (leaveId, decision, reviewNote = "") =>
    request(`/api/v1/workforce/leaves/${leaveId}/review`, {
      method: "PUT",
      body: JSON.stringify({ decision, review_note: reviewNote }),
    }),

  getTasks: (status = "All") => {
    const qs = status && status !== "All" ? `?status=${encodeURIComponent(status)}` : "";
    return request(`/api/v1/workforce/tasks${qs}`);
  },
  createTask: (body) =>
    request(`/api/v1/workforce/tasks`, {
      method: "POST",
      body: JSON.stringify({
        title: body.title,
        description: body.description || "",
        assignedTo: body.assigned_to ?? body.assignedTo,
        dueDate: body.due_date || body.dueDate || new Date().toISOString().slice(0, 10),
        priority: body.priority || "Medium",
      }),
    }),
  updateTask: (taskId, body) =>
    request(`/api/v1/workforce/tasks/${taskId}`, { method: "PUT", body: JSON.stringify(body) }),
  getTaskTimeline: (taskId) =>
    request(`/api/v1/workforce/tasks/${taskId}/timeline`),

  getAttendance: (workDate = null, filters = {}) => {
    const params = new URLSearchParams();
    if (workDate) params.set("work_date", workDate);
    Object.entries(filters).forEach(([key, value]) => {
      if (value) params.set(key, String(value));
    });
    const query = params.toString();
    return request(`/api/v1/workforce/attendance${query ? `?${query}` : ""}`);
  },
  punchAttendance: (action) =>
    request(`/api/v1/workforce/attendance/punch`, {
      method: "POST",
      body: JSON.stringify({ action }),
    }),
  updateAttendanceStatus: (recordId, body) =>
    request(`/api/v1/workforce/attendance/${recordId}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  createAttendanceStatus: (body) =>
    request("/api/v1/workforce/attendance", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  analyzeWorkload: (branchId = null, question = "") => {
    const params = new URLSearchParams();
    if (branchId) params.set("branch_id", String(branchId));
    if (question) params.set("question", question);
    const qs = params.toString() ? `?${params.toString()}` : "";
    return request(`/api/v1/workforce/agent/analyze${qs}`, { method: "POST" });
  },
  getChecklistTemplates: () =>
    request("/api/v1/workforce/checklists/templates"),
  launchChecklist: (body) =>
    request("/api/v1/workforce/checklists/launch", { method: "POST", body: JSON.stringify(body) }),
  getChecklistRuns: (branchId = null) =>
    request(`/api/v1/workforce/checklists/runs${branchId ? `?branch_id=${branchId}` : ""}`),
  getScorecard: (filters = {}) => {
    const params = new URLSearchParams();
    Object.entries(filters).forEach(([key, value]) => {
      if (value) params.set(key, String(value));
    });
    const query = params.toString();
    return request(`/api/v1/workforce/scorecard${query ? `?${query}` : ""}`);
  },
};
