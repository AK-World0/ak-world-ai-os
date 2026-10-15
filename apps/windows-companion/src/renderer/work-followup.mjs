// Follow only jobs explicitly requested in this presence. Read-only monitoring;
// clearing a watch never claims to cancel the backend worker.
const TERMINAL = new Set(["completed", "failed", "cancelled", "canceled", "expired"]);
const COUNTERS = Object.freeze({projects:"projects",tasks:"tasks",ai_employees:"AI specialists",pending_approvals:"pending approvals",active_jobs:"active jobs",revenue_signals:"revenue signals",leads:"leads",accounts:"accounts",opportunities:"opportunities",followups:"follow-ups",conversations:"conversations",brain_sources:"Brain sources"});
export class WorkFollowupTracker {
  constructor({now = Date.now, ttl = 600000, limit = 8} = {}) {
    this.now = now; this.ttl = ttl; this.limit = limit;
    this.generation = 0; this.pending = new Map(); this.reading = false;
  }
  watch(receipt) {
    if (typeof receipt?.id !== "string" || !receipt.id || receipt.id.length > 120) return false;
    if (this.pending.has(receipt.id)) return true;
    if (this.pending.size >= this.limit) return false;
    this.pending.set(receipt.id, {id:receipt.id, started:this.now(), outcome:null});
    return true;
  }
  clear() { this.generation++; this.pending.clear(); }
  async poll(fetchSnapshot) {
    if (this.reading || !this.pending.size) return;
    this.reading = true;
    const generation = this.generation;
    try {
      const data = await fetchSnapshot();
      if (generation !== this.generation) return;
      if (data?.source !== "verified_tenant_database" || !Array.isArray(data.jobs)) throw new Error("Unverified work snapshot");
      for (const entry of this.pending.values()) {
        if (entry.outcome) continue;
        const job = data.jobs.find(row => row?.id === entry.id);
        if (job && TERMINAL.has(job.status)) {
          const counters = {};
          if (job.status === "completed" && job.result_summary && typeof job.result_summary === "object") {
            for (const key of Object.keys(COUNTERS)) {
              const n = job.result_summary[key];
              if (Number.isSafeInteger(n) && n >= 0) counters[key] = n;
            }
          }
          entry.outcome = {id:entry.id, status:job.status, counters};
        } else if (this.now() - entry.started >= this.ttl) {
          // Missing from the last-30 snapshot is NOT completion or failure.
          entry.outcome = {id:entry.id, status:"unconfirmed", counters:{}};
        }
      }
    } finally { this.reading = false; }
  }
  takeReady() {
    for (const [id, entry] of this.pending) {
      if (entry.outcome) { this.pending.delete(id); return entry.outcome; }
    }
    return null;
  }
}
export function workFollowupText(result, language = "roman_ur") {
  if (!result) return "";
  const completed = result.status === "completed";
  const unconfirmed = result.status === "unconfirmed";
  const evidence = Object.entries(result.counters || {}).filter(([key,n]) =>
    Object.hasOwn(COUNTERS,key) && Number.isSafeInteger(n) && n >= 0
  ).slice(0,4).map(([key,n]) => `${n} ${COUNTERS[key]}`).join(", ");
  if (language === "en") return completed
    ? `Your requested internal report is confirmed complete.${evidence ? ` Verified counts: ${evidence}.` : ""}`
    : unconfirmed ? "Your requested report's completion could not be verified. Check Agents and Work for its current status."
    : "Your requested internal report did not complete successfully. Check Agents and Work for its verified status.";
  if (language === "ur") return completed
    ? `آپ کی درخواست کردہ اندرونی رپورٹ مکمل ہونے کی تصدیق ہوگئی ہے۔${evidence ? ` تصدیق شدہ اعداد: ${evidence}۔` : ""}`
    : unconfirmed ? "آپ کی رپورٹ مکمل ہونے کی تصدیق نہیں ہوسکی۔ موجودہ حالت کے لیے ایجنٹس اور ورک دیکھیں۔"
    : "آپ کی اندرونی رپورٹ کامیابی سے مکمل نہیں ہوئی۔ تصدیق شدہ حالت ایجنٹس اور ورک میں دیکھیں۔";
  return completed
    ? `Aapki requested internal report complete hone ki tasdeeq ho gayi hai.${evidence ? ` Verified counts: ${evidence}.` : ""}`
    : unconfirmed ? "Aapki report ki completion verify nahi ho saki. Current status Agents aur Work mein dekhein."
    : "Aapki internal report successfully complete nahi hui. Verified status Agents aur Work mein dekhein.";
}
