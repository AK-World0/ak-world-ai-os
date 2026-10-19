# Owner-approved annual milestones — engineering implementation

Windows Agents & Work now offers Once, Birthday every year, or Milestone every year.
The owner enters the next occurrence and confirms the title, device timezone, recurrence,
and February 29 policy (February 28 or March 1). No personal date is inferred.
Changing an annual schedule requires cancelling that series and confirming a new schedule.

The existing authenticated reminders API, companion queue, JobRun/WorkTask metadata,
notification delivery and paired owner identity are reused; no schema migration is added.
A series lock serializes delivery and cancellation. Every occurrence has a separate task,
notification identity and delivery receipt; a retry reuses the next occurrence's key.
Future years retain the original wall-clock anchor, including a February 29 anchor.
Missed years are skipped. A nonexistent local DST time advances by the clock gap;
subsequent years use the original anchor. Cancellation from any occurrence stops the series
and cancels scheduled/queued successors. An in-flight notification cannot be recalled.
Owner task completion remains separate: completing an annual occurrence does not disable
its yearly schedule. Use Stop annual reminders to stop the schedule.

This source is not the previously signed 0.4.3 Android/0.5.16 Windows draft.
Android retains its existing single-reminder UI; it can list/acknowledge/complete/cancel
owner reminders through the same API, but annual creation is in the Windows dashboard.
A matching isolated backend/Windows build and one physical acceptance round are required.
No new API, signing identity, pairing reset, main merge, shared proxy or live service change.
