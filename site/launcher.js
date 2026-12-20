(() => {
const FALLBACK_APPS = [
  {
    id: "design",
    name: "Radian Design",
    tagline: "Visual DESIGN.md Studio",
    url: "https://design.radian.web.id",
    badge: "Open Source",
    icon_svg:
      "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64' fill='none'><defs><linearGradient id='rd-g' x1='8' y1='8' x2='56' y2='56' gradientUnits='userSpaceOnUse'><stop offset='0%' stop-color='#086AD8'/><stop offset='100%' stop-color='#38BDF8'/></linearGradient></defs><rect width='64' height='64' rx='16' fill='url(#rd-g)'/><circle cx='32' cy='32' r='16' stroke='#FFFFFF' stroke-width='4.5' stroke-dasharray='76 24' stroke-linecap='round'/><circle cx='32' cy='32' r='5' fill='#FFFFFF'/></svg>",
  },
  {
    id: "skill",
    name: "Radian Skill",
    tagline: "AI Agent Skills Registry",
    url: "https://skill.radian.web.id",
    badge: "Official",
    icon_svg:
      "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64' fill='none'><defs><linearGradient id='rs-g' x1='8' y1='8' x2='56' y2='56' gradientUnits='userSpaceOnUse'><stop offset='0%' stop-color='#059669'/><stop offset='100%' stop-color='#34D399'/></linearGradient></defs><rect width='64' height='64' rx='16' fill='url(#rs-g)'/><path d='M35 14L20 35h12l-3 15 15-21H32l3-15z' fill='#FFFFFF' stroke='#FFFFFF' stroke-width='1.5' stroke-linejoin='round'/></svg>",
  },
  {
    id: "kit",
    name: "Radian Kit",
    tagline: "Local-First Project Composer",
    url: "https://kit.radian.web.id",
    badge: "Open Source",
    icon_svg:
      "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64' fill='none'><defs><linearGradient id='rk-g' x1='8' y1='8' x2='56' y2='56' gradientUnits='userSpaceOnUse'><stop offset='0%' stop-color='#C2410C'/><stop offset='100%' stop-color='#FB923C'/></linearGradient></defs><rect width='64' height='64' rx='16' fill='url(#rk-g)'/><rect x='15' y='33' width='15' height='15' rx='4' fill='#FFFFFF'/><rect x='34' y='33' width='15' height='15' rx='4' fill='#FFFFFF'/><rect x='15' y='14' width='15' height='15' rx='4' fill='#FFFFFF'/><rect x='37' y='11' width='15' height='15' rx='4' fill='#FFFFFF' fill-opacity='0.6'/><path d='M41.5 29.5l-3 3' stroke='#FFFFFF' stroke-width='2.5' stroke-linecap='round'/></svg>",
  },
];

const CACHE_KEY = "radian_apps_cache_v1";

class RadianAppLauncher extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._open = false;
    this._apps = FALLBACK_APPS;
    this._onDocClick = this._onDocClick.bind(this);
    this._onKeyDown = this._onKeyDown.bind(this);
  }

  connectedCallback() {
    this._loadApps();
    this._render();
    document.addEventListener("click", this._onDocClick);
    document.addEventListener("keydown", this._onKeyDown);
  }

  disconnectedCallback() {
    document.removeEventListener("click", this._onDocClick);
    document.removeEventListener("keydown", this._onKeyDown);
  }

  async _loadApps() {
    try {
      const cached = localStorage.getItem(CACHE_KEY);
      if (cached) {
        const parsed = JSON.parse(cached);
        if (Array.isArray(parsed?.apps) && parsed.apps.length) {
          this._apps = parsed.apps;
          this._renderList();
        }
      }
    } catch (_) {}

    const src = this.getAttribute("src") || "./apps.json";
    try {
      const resp = await fetch(src, { cache: "no-cache" });
      if (!resp.ok) return;
      const data = await resp.json();
      if (Array.isArray(data?.apps) && data.apps.length) {
        this._apps = data.apps;
        try {
          localStorage.setItem(CACHE_KEY, JSON.stringify({ apps: data.apps, ts: Date.now() }));
        } catch (_) {}
        this._renderList();
      }
    } catch (_) {}
  }

  _onDocClick(e) {
    if (!this._open) return;
    const path = e.composedPath();
    if (!path.includes(this)) {
      this._setOpen(false);
    }
  }

  _onKeyDown(e) {
    if (e.key === "Escape" && this._open) {
      this._setOpen(false);
    }
  }

  _setOpen(next) {
    this._open = next;
    const panel = this.shadowRoot.querySelector(".panel");
    const btn = this.shadowRoot.querySelector(".trigger");
    if (panel) panel.classList.toggle("hidden", !this._open);
    if (btn) btn.setAttribute("aria-expanded", String(this._open));
  }

  _renderList() {
    const grid = this.shadowRoot.querySelector(".grid");
    if (!grid) return;
    const current = this.getAttribute("current") || "";
    grid.innerHTML = this._apps
      .map((app) => {
        const isCurrent = app.id === current;
        return `
          <a class="app-tile ${isCurrent ? "is-current" : ""}" href="${app.url}" target="${isCurrent ? "_self" : "_blank"}" rel="noopener">
            <span class="app-icon">${app.icon_svg || ""}</span>
            <span class="app-name">${app.name}</span>
            <span class="app-tag">${isCurrent ? "Active" : app.badge || ""}</span>
          </a>
        `;
      })
      .join("");
  }

  _render() {
    this.shadowRoot.innerHTML = `
      <style>
        :host {
          position: relative;
          display: inline-flex;
          align-items: center;
          font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        }
        .trigger {
          width: 38px;
          height: 38px;
          border-radius: 999px;
          border: 1px solid transparent;
          background: transparent;
          color: #334155;
          display: inline-flex;
          align-items: center;
          justify-content: center;
          cursor: pointer;
          transition: background 0.15s ease, color 0.15s ease;
        }
        .trigger:hover,
        .trigger[aria-expanded="true"] {
          background: #F1F5F9;
          color: #0F172A;
        }
        .panel {
          position: absolute;
          top: calc(100% + 10px);
          right: 0;
          width: 296px;
          background: #FFFFFF;
          border: 1px solid #E2E8F0;
          border-radius: 18px;
          padding: 14px;
          box-shadow: 0 20px 44px rgba(15, 23, 42, 0.16);
          z-index: 9999;
        }
        .panel.hidden {
          display: none;
        }
        .panel-head {
          display: flex;
          align-items: center;
          justify-content: space-between;
          padding: 2px 6px 10px;
          border-bottom: 1px solid #F1F5F9;
          margin-bottom: 10px;
        }
        .panel-title {
          font-size: 13px;
          font-weight: 700;
          color: #0F172A;
        }
        .panel-sub {
          font-size: 11px;
          font-weight: 600;
          color: #086AD8;
          background: #EFF6FF;
          padding: 2px 8px;
          border-radius: 999px;
        }
        .grid {
          display: grid;
          grid-template-columns: repeat(2, 1fr);
          gap: 8px;
        }
        .app-tile {
          display: flex;
          flex-direction: column;
          align-items: center;
          text-align: center;
          gap: 6px;
          padding: 12px 8px;
          border-radius: 12px;
          border: 1px solid transparent;
          text-decoration: none;
          color: #0F172A;
          transition: background 0.15s ease, border-color 0.15s ease, transform 0.12s ease;
        }
        .app-tile:hover {
          background: #F8FAFC;
          border-color: #E2E8F0;
          transform: translateY(-1px);
        }
        .app-tile.is-current {
          background: #EFF6FF;
          border-color: #BFDBFE;
        }
        .app-icon {
          width: 44px;
          height: 44px;
          display: inline-flex;
          align-items: center;
          justify-content: center;
        }
        .app-icon svg {
          width: 44px;
          height: 44px;
          display: block;
          border-radius: 12px;
        }
        .app-name {
          font-size: 13px;
          font-weight: 700;
          line-height: 1.2;
        }
        .app-tag {
          font-size: 11px;
          color: #64748B;
          font-weight: 500;
        }
        .app-tile.is-current .app-tag {
          color: #086AD8;
          font-weight: 700;
        }
      </style>

      <button class="trigger" type="button" aria-label="Radian Apps" aria-expanded="false" title="Radian Apps">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
          <circle cx="5" cy="5" r="2"/><circle cx="12" cy="5" r="2"/><circle cx="19" cy="5" r="2"/>
          <circle cx="5" cy="12" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="19" cy="12" r="2"/>
          <circle cx="5" cy="19" r="2"/><circle cx="12" cy="19" r="2"/><circle cx="19" cy="19" r="2"/>
        </svg>
      </button>

      <div class="panel hidden" role="menu" aria-label="Radian Official Apps">
        <div class="panel-head">
          <span class="panel-title">Radian Apps</span>
          <span class="panel-sub">Ecosystem</span>
        </div>
        <div class="grid"></div>
      </div>
    `;

    this.shadowRoot.querySelector(".trigger").addEventListener("click", (e) => {
      e.stopPropagation();
      this._setOpen(!this._open);
    });
    this._renderList();
  }
}

if (!customElements.get("radian-app-launcher")) {
  customElements.define("radian-app-launcher", RadianAppLauncher);
}
})();
