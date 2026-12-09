import React, { useEffect, useState } from "react";
import { workforceApi } from "../../api/workforceApi";

export default function WorkforceTasks() {
  const [activeTab, setActiveTab] = useState("tasks");
  const [staff, setStaff] = useState([]);
  const [tasks, setTasks] = useState([]);
  const [leaves, setLeaves] = useState([]);
  const [attendance, setAttendance] = useState([]);
  const [workload, setWorkload] = useState(null);
  const [statusFilter, setStatusFilter] = useState("All");
  const [error, setError] = useState("");
  const [banner, setBanner] = useState("");

  const [newTask, setNewTask] = useState({
    title: "",
    description: "",
    assigned_to: "",
    due_date: "",
    priority: "Medium",
  });

  const [newLeave, setNewLeave] = useState({
    leave_type: "Casual Leave",
    start_date: "",
    end_date: "",
    reason: "",
  });

  const userRole = (localStorage.getItem("user_role") || localStorage.getItem("role") || "").toLowerCase();
  const canManage = ["super_admin", "franchise_owner", "branch_manager", "franchise manager", "manager"].includes(userRole);

  async function loadAll() {
    setError("");
    try {
      const [staffRes, taskRes, leaveRes, attRes] = await Promise.all([
        workforceApi.getStaff(),
        workforceApi.getTasks(statusFilter),
        workforceApi.getLeaves("All"),
        workforceApi.getAttendance(),
      ]);
      setStaff(staffRes.staff || []);
      setTasks(taskRes.tasks || []);
      setLeaves(leaveRes.leaves || []);
      setAttendance(attRes.attendance || []);
      if (canManage) {
        const wl = await workforceApi.analyzeWorkload();
        setWorkload(wl);
      }
    } catch (err) {
      setError(err.message || "Failed to load workforce data");
    }
  }

  useEffect(() => {
    loadAll();
  }, [statusFilter]);

  async function handleCreateTask(e) {
    e.preventDefault();
    setError("");
    setBanner("");
    if (!newTask.assigned_to) {
      setError("Please select a staff member to assign the task.");
      return;
    }
    try {
      await workforceApi.createTask({
        title: newTask.title,
        description: newTask.description,
        assignedTo: Number(newTask.assigned_to),
        dueDate: newTask.due_date || new Date().toISOString().slice(0, 10),
        priority: newTask.priority,
      });
      setNewTask({ title: "", description: "", assigned_to: "", due_date: "", priority: "Medium" });
      setBanner("Task created in SQLite.");
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleToggleTask(task) {
    const nextStatus = task.status === "Completed" ? "In Progress" : "Completed";
    try {
      await workforceApi.updateTask(task.task_id, { status: nextStatus });
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleSubmitLeave(e) {
    e.preventDefault();
    setError("");
    setBanner("");
    try {
      await workforceApi.createLeave(newLeave);
      setNewLeave({ leave_type: "Casual Leave", start_date: "", end_date: "", reason: "" });
      setBanner("Leave request submitted.");
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleReviewLeave(leaveId, decision) {
    setError("");
    setBanner("");
    try {
      await workforceApi.reviewLeave(leaveId, decision, `${decision} via Workforce console`);
      setBanner(`Leave ${decision.toLowerCase()}.`);
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handlePunch(action) {
    setError("");
    try {
      await workforceApi.punchAttendance(action);
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Workforce & Tasks</h1>
        <div className="space-x-2">
          <button onClick={() => handlePunch("punch_in")} className="px-3 py-1.5 border rounded">
            Punch In
          </button>
          <button onClick={() => handlePunch("punch_out")} className="px-3 py-1.5 border rounded">
            Punch Out
          </button>
        </div>
      </div>

      {error && <div className="p-3 bg-red-100 text-red-800 rounded">{error}</div>}
      {banner && <div className="p-3 bg-green-100 text-green-800 rounded">{banner}</div>}

      {workload && (
        <div className="p-4 border rounded bg-slate-50">
          <div className="font-semibold">Workforce Agent: {workload.status}</div>
          <p className="text-sm mt-1">{workload.summary}</p>
          <p className="text-sm text-slate-600 mt-1">{workload.recommendation}</p>
        </div>
      )}

      <div className="flex gap-2 border-b pb-2">
        {["tasks", "leaves", "staff", "attendance"].map((tab) => (
          <button
            key={tab}
            onClick={() => setActiveTab(tab)}
            className={`px-3 py-1.5 rounded capitalize ${activeTab === tab ? "bg-blue-600 text-white" : "bg-gray-100"}`}
          >
            {tab}
          </button>
        ))}
      </div>

      {activeTab === "tasks" && (
        <div className="space-y-4">
          {canManage && (
            <form onSubmit={handleCreateTask} className="grid grid-cols-1 md:grid-cols-5 gap-2 p-4 border rounded">
              <input
                required
                placeholder="Task title"
                value={newTask.title}
                onChange={(e) => setNewTask({ ...newTask, title: e.target.value })}
                className="border p-2 rounded"
              />
              <input
                placeholder="Description"
                value={newTask.description}
                onChange={(e) => setNewTask({ ...newTask, description: e.target.value })}
                className="border p-2 rounded"
              />
              <select
                required
                value={newTask.assigned_to}
                onChange={(e) => setNewTask({ ...newTask, assigned_to: e.target.value })}
                className="border p-2 rounded"
              >
                <option value="">Select Assignee</option>
                {staff.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.full_name} ({s.role})
                  </option>
                ))}
              </select>
              <input
                type="date"
                required
                value={newTask.due_date}
                onChange={(e) => setNewTask({ ...newTask, due_date: e.target.value })}
                className="border p-2 rounded"
              />
              <button type="submit" className="bg-blue-600 text-white px-4 py-2 rounded">
                Add Task
              </button>
            </form>
          )}

          <div className="flex items-center gap-2">
            <span>Filter:</span>
            {["All", "Pending", "In Progress", "Completed"].map((st) => (
              <button
                key={st}
                onClick={() => setStatusFilter(st)}
                className={`px-2.5 py-1 border rounded text-sm ${statusFilter === st ? "bg-slate-800 text-white" : ""}`}
              >
                {st}
              </button>
            ))}
          </div>

          <div className="space-y-2">
            {tasks.map((t) => (
              <div key={t.task_id} className="p-3 border rounded flex items-center justify-between">
                <div>
                  <div className="font-semibold">{t.title}</div>
                  <div className="text-sm text-gray-600">
                    {t.description} · Assignee: {t.assignee_name || "Unassigned"} · Due: {t.due_date || "—"}
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  <span className="text-sm font-medium">{t.status}</span>
                  <button onClick={() => handleToggleTask(t)} className="px-3 py-1 border rounded text-sm">
                    {t.status === "Completed" ? "Reopen" : "Complete"}
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {activeTab === "leaves" && (
        <div className="space-y-4">
          <form onSubmit={handleSubmitLeave} className="grid grid-cols-1 md:grid-cols-5 gap-2 p-4 border rounded">
            <select
              value={newLeave.leave_type}
              onChange={(e) => setNewLeave({ ...newLeave, leave_type: e.target.value })}
              className="border p-2 rounded"
            >
              <option value="Casual Leave">Casual Leave</option>
              <option value="Sick Leave">Sick Leave</option>
              <option value="Earned Leave">Earned Leave</option>
            </select>
            <input
              type="date"
              required
              value={newLeave.start_date}
              onChange={(e) => setNewLeave({ ...newLeave, start_date: e.target.value })}
              className="border p-2 rounded"
            />
            <input
              type="date"
              required
              value={newLeave.end_date}
              onChange={(e) => setNewLeave({ ...newLeave, end_date: e.target.value })}
              className="border p-2 rounded"
            />
            <input
              required
              placeholder="Reason"
              value={newLeave.reason}
              onChange={(e) => setNewLeave({ ...newLeave, reason: e.target.value })}
              className="border p-2 rounded"
            />
            <button type="submit" className="bg-blue-600 text-white px-4 py-2 rounded">
              Request Leave
            </button>
          </form>

          <div className="space-y-2">
            {leaves.map((lv) => (
              <div key={lv.leave_id} className="p-3 border rounded flex items-center justify-between">
                <div>
                  <div className="font-semibold">
                    {lv.staff_name} · {lv.leave_type} ({lv.start_date} to {lv.end_date}, {lv.days_count}d)
                  </div>
                  <div className="text-sm text-gray-600">
                    Reason: {lv.reason} · Status: <strong>{lv.status}</strong>
                  </div>
                </div>
                {canManage && lv.status === "Pending" && (
                  <div className="space-x-2">
                    <button
                      onClick={() => handleReviewLeave(lv.leave_id, "Approved")}
                      className="px-3 py-1 bg-green-600 text-white rounded text-sm"
                    >
                      Approve
                    </button>
                    <button
                      onClick={() => handleReviewLeave(lv.leave_id, "Rejected")}
                      className="px-3 py-1 bg-red-600 text-white rounded text-sm"
                    >
                      Reject
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {activeTab === "staff" && (
        <div className="overflow-x-auto border rounded">
          <table className="w-full text-left text-sm">
            <thead className="bg-gray-100">
              <tr>
                <th className="p-2">Name</th>
                <th className="p-2">Role</th>
                <th className="p-2">Branch</th>
                <th className="p-2">Shift</th>
                <th className="p-2">Leave Balance</th>
              </tr>
            </thead>
            <tbody>
              {staff.map((s) => (
                <tr key={s.id} className="border-t">
                  <td className="p-2">{s.full_name}</td>
                  <td className="p-2">{s.role}</td>
                  <td className="p-2">{s.branch_name || "—"}</td>
                  <td className="p-2">{s.shift_timing}</td>
                  <td className="p-2">{s.leave_balance} days</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {activeTab === "attendance" && (
        <div className="space-y-2">
          {attendance.map((a) => (
            <div key={a.attendance_id} className="p-3 border rounded flex justify-between text-sm">
              <span>
                <strong>{a.staff_name}</strong> ({a.branch_name || "—"}) — {a.status}
              </span>
              <span>
                In: {a.punch_in || "—"} | Out: {a.punch_out || "—"}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
