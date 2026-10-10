// One accepted owner turn owns the reply. Ambient speech never creates a turn.
export class ConversationSession {
  constructor() { this.generation = 0; }
  begin() { return ++this.generation; }
  current(ticket) { return ticket === this.generation; }
  cancel() { this.generation += 1; }
}

export function localDay(now = new Date()) {
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
}

// Use structured verified records; never repeat backend English text in Urdu mode.
export function briefingSummary(data, language) {
  if (!data || !Array.isArray(data.meetings) || !Array.isArray(data.jobs) ||
      !Array.isArray(data.approvals) || !Array.isArray(data.unread)) return "";
  const [meetings, jobs, approvals] = [data.meetings.length, data.jobs.length, data.approvals.length];
  const unread = data.unread.reduce((total, item) => total + Math.max(0, Number(item.unread_count) || 0), 0);
  const prefix = language === "en" ? "Your verified work brief:" : language === "ur" ? "آپ کے تصدیق شدہ کام کا خلاصہ:" : "Aapke verified kaam ka khulasa:";
  const parts = language === "en"
    ? [`${meetings} calendar items in the next 24 hours.`, `${unread} unread mirrored messages.`, `${jobs} active or pending jobs.`, `${approvals} pending approvals.`]
    : language === "ur"
    ? [`اگلے چوبیس گھنٹوں میں ${meetings} کیلنڈر آئٹمز ہیں۔`, `${unread} غیر پڑھے ہوئے پیغامات ہیں۔`, `${jobs} کام جاری یا زیر انتظار ہیں۔`, `${approvals} منظوریوں کا انتظار ہے۔`]
    : [`Agle 24 ghanton mein ${meetings} calendar items hain.`, `${unread} unread mirrored messages hain.`, `${jobs} kaam active ya pending hain.`, `${approvals} approvals ka intezar hai.`];
  // Other supported languages use the verified backend text, never invented translations.
  if (!["en", "ur", "roman_ur"].includes(language)) return String(data.text || "");
  return `${prefix} ${parts.join(" ")}`;
}
