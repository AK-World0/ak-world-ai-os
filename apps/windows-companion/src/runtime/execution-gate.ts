/**
 * Revocable execution ticket. Resuming never revives pre-stop queued commands.
 * Already completed OS effects cannot be undone by Emergency Stop.
 */
export class CommandExecutionGate {
  private stopped = false;
  private generation = 0;

  setStopped(stopped: boolean): void {
    if (stopped === this.stopped) return;
    this.stopped = stopped;
    this.generation += 1;
  }

  ticket(): number | null {
    return this.stopped ? null : this.generation;
  }

  allows(ticket: number | null): boolean {
    return !this.stopped && ticket !== null && ticket === this.generation;
  }
}
