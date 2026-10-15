export function officeState(agent, jobs = []) {
  if (agent?.active !== true) return { mode: "inactive", label: "Inactive" };
  const reported = String(agent.status || "unknown").toLowerCase();
  const job = jobs.find(item => String(item.owner_id) === String(agent.id) &&
    ["ai_employee", "ai_agent", "agent"].includes(item.owner_type) &&
    ["running", "executing"].includes(item.status));
  if (job) return { mode: "working", label: `Working · ${String(job.name || "Assigned job")}`, jobId: String(job.id) };
  if (["idle", "available", "ready"].includes(reported)) return { mode: "available", label: "Available · no running job verified" };
  if (["resting", "paused", "offline"].includes(reported)) return { mode: "resting", label: `Reported: ${reported}` };
  return { mode: "unknown", label: `Reported: ${reported} · activity unverified` };
}
