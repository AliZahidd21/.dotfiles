const STORAGE_KEYS = {
  shortcuts: "rice_ntp_shortcuts_v1",
  prefs: "rice_ntp_prefs_v1"
};

const DEFAULT_SHORTCUTS = [
  { name: "YouTube", url: "https://www.youtube.com" },
  { name: "GitHub", url: "https://github.com" },
  { name: "Gmail", url: "https://mail.google.com" },
  { name: "Drive", url: "https://drive.google.com" },
  { name: "Reddit", url: "https://www.reddit.com" }
];

const DEFAULT_PREFS = {
  clockFormat: "24h",
  ambient: "none",
  iconStyle: "muted",
  googleSearch: "on"
};

function loadJSON(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : structuredClone(fallback);
  } catch {
    return structuredClone(fallback);
  }
}

function saveJSON(key, value) {
  localStorage.setItem(key, JSON.stringify(value));
}

let shortcuts = loadJSON(STORAGE_KEYS.shortcuts, DEFAULT_SHORTCUTS);
let prefs = { ...DEFAULT_PREFS, ...loadJSON(STORAGE_KEYS.prefs, DEFAULT_PREFS) };

const clockEl = document.getElementById("clock");
const dateEl = document.getElementById("date");
const searchForm = document.getElementById("search-form");
const searchInput = document.getElementById("search-input");
const shortcutsGrid = document.getElementById("shortcuts-grid");

const settingsBtn = document.getElementById("settings-btn");
const settingsPanel = document.getElementById("settings-panel");
const addShortcutBtn = document.getElementById("add-shortcut-btn");
const editModeBtn = document.getElementById("edit-mode-btn");
const resetBtn = document.getElementById("reset-btn");

const modalBackdrop = document.getElementById("modal-backdrop");
const shortcutForm = document.getElementById("shortcut-form");
const shortcutNameInput = document.getElementById("shortcut-name");
const shortcutUrlInput = document.getElementById("shortcut-url");
const modalCancel = document.getElementById("modal-cancel");

function updateClock() {
  const now = new Date();
  const is12h = prefs.clockFormat === "12h";

  clockEl.textContent = now.toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    hour12: is12h
  });

  dateEl.textContent = now.toLocaleDateString([], {
    weekday: "long",
    month: "short",
    day: "numeric"
  });
}

function normalizeUrl(raw) {
  const trimmed = raw.trim();
  if (/^https?:\/\//i.test(trimmed)) return trimmed;
  return `https://${trimmed}`;
}

function isLikelyUrl(input) {
  const trimmed = input.trim();
  if (!trimmed || /\s/.test(trimmed)) return false;
  if (/^https?:\/\//i.test(trimmed)) return true;
  if (/^localhost(:\d+)?(\/.*)?$/i.test(trimmed)) return true;
  return /^[a-z0-9-]+(\.[a-z0-9-]+)+([:/?#].*)?$/i.test(trimmed);
}

function getFaviconUrl(pageUrl) {
  if (typeof chrome !== "undefined" && chrome.runtime && chrome.runtime.getURL) {
    const url = new URL(chrome.runtime.getURL("/_favicon/"));
    url.searchParams.set("pageUrl", pageUrl);
    url.searchParams.set("size", "32");
    return url.toString();
  }
  return "";
}

function renderShortcuts() {
  shortcutsGrid.innerHTML = "";

  shortcuts.forEach((item, index) => {
    const card = document.createElement("a");
    card.className = "shortcut-card";
    card.href = item.url;

    const iconWrap = document.createElement("div");
    iconWrap.className = "shortcut-icon-wrap";

    const faviconSrc = getFaviconUrl(item.url);
    if (faviconSrc) {
      const img = document.createElement("img");
      img.className = "shortcut-favicon";
      img.src = faviconSrc;
      img.alt = "";
      img.addEventListener("error", () => {
        img.remove();
        const fb = document.createElement("span");
        fb.className = "shortcut-fallback";
        fb.textContent = (item.name[0] || "?").toUpperCase();
        iconWrap.appendChild(fb);
      });
      iconWrap.appendChild(img);
    } else {
      const fb = document.createElement("span");
      fb.className = "shortcut-fallback";
      fb.textContent = (item.name[0] || "?").toUpperCase();
      iconWrap.appendChild(fb);
    }

    const label = document.createElement("span");
    label.className = "shortcut-name";
    label.textContent = item.name;

    const removeBtn = document.createElement("button");
    removeBtn.type = "button";
    removeBtn.className = "shortcut-remove";
    removeBtn.title = `Remove ${item.name}`;
    removeBtn.textContent = "×";
    removeBtn.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      shortcuts.splice(index, 1);
      saveJSON(STORAGE_KEYS.shortcuts, shortcuts);
      renderShortcuts();
    });

    card.appendChild(iconWrap);
    card.appendChild(label);
    card.appendChild(removeBtn);
    shortcutsGrid.appendChild(card);
  });
}

function applyPrefs() {
  document.body.dataset.ambient = prefs.ambient;
  document.body.dataset.iconStyle = prefs.iconStyle;

  setActiveSegment("clock-format-group", prefs.clockFormat);
  setActiveSegment("ambient-group", prefs.ambient);
  setActiveSegment("icon-style-group", prefs.iconStyle);
  setActiveSegment("gsearch-group", prefs.googleSearch);
  if (typeof chrome !== "undefined" && chrome.storage && chrome.storage.local) {
    chrome.storage.local.set({ googleSearchTheme: prefs.googleSearch !== "off" });
  }
  updateClock();
}

function setActiveSegment(groupId, value) {
  const group = document.getElementById(groupId);
  if (!group) return;
  group.querySelectorAll("button").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.value === value);
  });
}

function bindSegment(groupId, prefKey) {
  const group = document.getElementById(groupId);
  if (!group) return;
  group.addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-value]");
    if (!btn) return;
    prefs[prefKey] = btn.dataset.value;
    saveJSON(STORAGE_KEYS.prefs, prefs);
    applyPrefs();
  });
}

// Search handler
searchForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const q = searchInput.value.trim();
  if (!q) return;
  if (isLikelyUrl(q)) {
    window.location.href = normalizeUrl(q);
  } else {
    window.location.href = `https://www.google.com/search?q=${encodeURIComponent(q)}`;
  }
});

// Keyboard shortcuts
document.addEventListener("keydown", (e) => {
  if (e.key === "/" && document.activeElement !== searchInput && modalBackdrop.classList.contains("hidden")) {
    e.preventDefault();
    searchInput.focus();
  } else if (e.key === "Escape") {
    closeModal();
    settingsPanel.classList.add("hidden");
    settingsBtn.classList.remove("active");
    document.body.classList.remove("edit-mode");
    editModeBtn.textContent = "Edit shortcuts";
  }
});

// Settings popover
settingsBtn.addEventListener("click", (e) => {
  e.stopPropagation();
  const isHidden = settingsPanel.classList.toggle("hidden");
  settingsBtn.classList.toggle("active", !isHidden);
});

document.addEventListener("click", (e) => {
  if (!settingsPanel.contains(e.target) && e.target !== settingsBtn) {
    settingsPanel.classList.add("hidden");
    settingsBtn.classList.remove("active");
  }
});

editModeBtn.addEventListener("click", () => {
  const editing = document.body.classList.toggle("edit-mode");
  editModeBtn.textContent = editing ? "Done editing" : "Edit shortcuts";
});

resetBtn.addEventListener("click", () => {
  shortcuts = structuredClone(DEFAULT_SHORTCUTS);
  prefs = structuredClone(DEFAULT_PREFS);
  saveJSON(STORAGE_KEYS.shortcuts, shortcuts);
  saveJSON(STORAGE_KEYS.prefs, prefs);
  document.body.classList.remove("edit-mode");
  editModeBtn.textContent = "Edit shortcuts";
  applyPrefs();
  renderShortcuts();
});

// Add shortcut modal
function openModal() {
  shortcutNameInput.value = "";
  shortcutUrlInput.value = "";
  modalBackdrop.classList.remove("hidden");
  shortcutNameInput.focus();
}

function closeModal() {
  modalBackdrop.classList.add("hidden");
}

addShortcutBtn.addEventListener("click", openModal);
modalCancel.addEventListener("click", closeModal);
modalBackdrop.addEventListener("click", (e) => {
  if (e.target === modalBackdrop) closeModal();
});

shortcutForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const name = shortcutNameInput.value.trim();
  const url = normalizeUrl(shortcutUrlInput.value);
  if (!name || !url) return;

  shortcuts.push({ name, url });
  saveJSON(STORAGE_KEYS.shortcuts, shortcuts);
  renderShortcuts();
  closeModal();
});

// Init
bindSegment("clock-format-group", "clockFormat");
bindSegment("ambient-group", "ambient");
bindSegment("icon-style-group", "iconStyle");
bindSegment("gsearch-group", "googleSearch");
applyPrefs();
renderShortcuts();
setInterval(updateClock, 1000);
