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
  getStaff: (branchId = null) =>
    request(`/api/v1/workforce/staff${branchId ? `?branch_id=${branchId}` : ""}`),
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

  getAttendance: (workDate = null) =>
    request(`/api/v1/workforce/attendance${workDate ? `?work_date=${workDate}` : ""}`),
  punchAttendance: (action) =>
    request(`/api/v1/workforce/attendance/punch`, {
      method: "POST",
      body: JSON.stringify({ action }),
    }),

  analyzeWorkload: (branchId = null, question = "") => {
    const params = new URLSearchParams();
    if (branchId) params.set("branch_id", String(branchId));
    if (question) params.set("question", question);
    const qs = params.toString() ? `?${params.toString()}` : "";
    return request(`/api/v1/workforce/agent/analyze${qs}`, { method: "POST" });
  },
};
