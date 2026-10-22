/** One owner process per Electron user-data profile; second launch only reveals dashboard. */
type InstanceApp = {
  requestSingleInstanceLock(): boolean;
  quit(): void;
  on(event: "second-instance", listener: () => void): unknown;
};

export function claimCompanionInstance(app: InstanceApp, revealDashboard: () => void): boolean {
  if (!app.requestSingleInstanceLock()) {
    app.quit();
    return false;
  }
  app.on("second-instance", revealDashboard);
  return true;
}
