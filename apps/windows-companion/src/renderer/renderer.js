const api = window.akCompanion;
const pairingCard = document.getElementById("pairing-card");
const deviceCard = document.getElementById("device-card");
const tokenInput = document.getElementById("pairing-token");
const pairButton = document.getElementById("pair-button");
const disconnectButton = document.getElementById("disconnect-button");
const autostart = document.getElementById("autostart");
const statusPill = document.getElementById("status-pill");
const deviceId = document.getElementById("device-id");
const secretPrefix = document.getElementById("secret-prefix");
const apiBase = document.getElementById("api-base");
const errorBox = document.getElementById("error");

function render(snapshot) {
  pairingCard.classList.toggle("hidden", snapshot.paired);
  deviceCard.classList.toggle("hidden", !snapshot.paired);
  statusPill.textContent = snapshot.status;
  statusPill.className = `pill ${snapshot.status}`;
  deviceId.textContent = snapshot.deviceId || "—";
  secretPrefix.textContent = snapshot.secretPrefix ? `${snapshot.secretPrefix}…` : "—";
  apiBase.textContent = snapshot.apiBaseUrl || "—";
  autostart.checked = Boolean(snapshot.autostart);
  if (snapshot.lastError) {
    errorBox.textContent = snapshot.lastError;
    errorBox.classList.remove("hidden");
  } else {
    errorBox.textContent = "";
    errorBox.classList.add("hidden");
  }
}

pairButton.addEventListener("click", async () => {
  pairButton.disabled = true;
  pairButton.textContent = "Pairing…";
  try {
    render(await api.claimPairing(tokenInput.value));
    tokenInput.value = "";
  } catch (error) {
    errorBox.textContent = error?.message || String(error);
    errorBox.classList.remove("hidden");
  } finally {
    pairButton.disabled = false;
    pairButton.textContent = "Securely pair device";
  }
});

disconnectButton.addEventListener("click", async () => render(await api.disconnect()));
autostart.addEventListener("change", async () => render(await api.setAutostart(autostart.checked)));

api.onSnapshot(render);
api.getSnapshot().then(render);
