const DEFAULT_BACKEND_URL = "http://127.0.0.1:8000";

const input = document.getElementById("backendUrl");
const status = document.getElementById("status");

chrome.storage.sync.get(["backendUrl"], (stored) => {
  input.value = stored.backendUrl || DEFAULT_BACKEND_URL;
});

document.getElementById("save").addEventListener("click", () => {
  const value = input.value.trim() || DEFAULT_BACKEND_URL;
  chrome.storage.sync.set({ backendUrl: value }, () => {
    status.textContent = "Saved.";
    setTimeout(() => (status.textContent = ""), 1500);
  });
});
