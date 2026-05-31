"""SmartSpend UI — dark mode, purple accent, accessible hover/focus states."""

CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

:root {
    --ss-bg: #0E1117;
    --ss-surface: #161B22;
    --ss-surface-2: #1C2128;
    --ss-elevated: #21262D;
    --ss-elevated-hover: #2D333B;
    --ss-border: #30363D;
    --ss-border-focus: #8B5CF6;
    --ss-text: #F1F5F9;
    --ss-text-muted: #8B949E;
    --ss-text-dim: #6B7280;
    --ss-purple: #8B5CF6;
    --ss-purple-hover: #7C3AED;
    --ss-purple-active: #6D28D9;
    --ss-purple-soft: rgba(139, 92, 246, 0.22);
    --ss-on-purple: #FFFFFF;
    --ss-danger: #F87171;
    --ss-success: #4ADE80;
}

html, body, [class*="css"] {
    font-family: 'Inter', system-ui, sans-serif;
    color: var(--ss-text);
}

.stApp {
    background: var(--ss-bg);
    color: var(--ss-text);
}

/* ─── Sidebar ─── */
section[data-testid="stSidebar"] {
    background: var(--ss-surface);
    border-right: 1px solid var(--ss-border);
}

section[data-testid="stSidebar"] .stMarkdown,
section[data-testid="stSidebar"] label,
section[data-testid="stSidebar"] p {
    color: var(--ss-text);
}

.ss-logo {
    font-size: 1.35rem;
    font-weight: 700;
    color: var(--ss-on-purple);
    padding: 0.5rem 0.75rem 1.25rem;
    letter-spacing: -0.02em;
}

.ss-nav-label {
    font-size: 0.65rem;
    font-weight: 600;
    color: var(--ss-text-dim);
    letter-spacing: 0.08em;
    padding: 1rem 0.75rem 0.35rem;
    margin: 0;
}

/* Sidebar nav buttons — default, hover, focus, active */
section[data-testid="stSidebar"] .stButton > button {
    background-color: transparent !important;
    color: var(--ss-text) !important;
    border: 1px solid transparent !important;
    border-radius: 10px !important;
    font-weight: 500 !important;
    transition: background-color 0.15s ease, color 0.15s ease, border-color 0.15s ease !important;
}

section[data-testid="stSidebar"] .stButton > button p,
section[data-testid="stSidebar"] .stButton > button span,
section[data-testid="stSidebar"] .stButton > button div {
    color: inherit !important;
}

section[data-testid="stSidebar"] .stButton > button:hover {
    background-color: var(--ss-elevated-hover) !important;
    color: var(--ss-on-purple) !important;
    border-color: var(--ss-border) !important;
}

section[data-testid="stSidebar"] .stButton > button:focus-visible {
    background-color: var(--ss-elevated-hover) !important;
    color: var(--ss-on-purple) !important;
    border-color: var(--ss-border-focus) !important;
    box-shadow: 0 0 0 2px var(--ss-purple-soft) !important;
    outline: none !important;
}

section[data-testid="stSidebar"] .stButton > button:active {
    background-color: var(--ss-purple-soft) !important;
    color: var(--ss-on-purple) !important;
    border-color: var(--ss-border-focus) !important;
}

.ss-budget-box {
    background: var(--ss-surface-2);
    border: 1px solid var(--ss-border);
    border-radius: 12px;
    padding: 1rem;
    margin: 1.5rem 0.75rem 1rem;
}

.ss-budget-title {
    font-size: 0.65rem;
    font-weight: 600;
    color: var(--ss-text-muted);
    letter-spacing: 0.06em;
    margin-bottom: 0.5rem;
}

.ss-budget-bar {
    height: 8px;
    background: var(--ss-elevated);
    border-radius: 4px;
    overflow: hidden;
    margin: 0.5rem 0;
}

.ss-budget-fill {
    height: 100%;
    border-radius: 4px;
    background: linear-gradient(90deg, #F97316, #EF4444);
}

/* ─── Main area buttons ─── */
.stButton > button {
    border-radius: 10px !important;
    font-weight: 500 !important;
    transition: background-color 0.15s ease, color 0.15s ease, border-color 0.15s ease, box-shadow 0.15s ease !important;
}

.stButton > button p,
.stButton > button span,
.stButton > button div {
    color: inherit !important;
}

/* Secondary (period toggles, etc.) */
.stButton > button[kind="secondary"] {
    background-color: var(--ss-elevated) !important;
    color: var(--ss-text) !important;
    border: 1px solid var(--ss-border) !important;
}

.stButton > button[kind="secondary"]:hover {
    background-color: var(--ss-elevated-hover) !important;
    color: var(--ss-on-purple) !important;
    border-color: var(--ss-border-focus) !important;
}

.stButton > button[kind="secondary"]:focus-visible {
    background-color: var(--ss-elevated-hover) !important;
    color: var(--ss-on-purple) !important;
    border-color: var(--ss-border-focus) !important;
    box-shadow: 0 0 0 2px var(--ss-purple-soft) !important;
    outline: none !important;
}

.stButton > button[kind="secondary"]:active {
    background-color: var(--ss-purple-soft) !important;
    color: var(--ss-on-purple) !important;
}

/* Primary (+ Add, Save, etc.) */
.stButton > button[kind="primary"] {
    background-color: var(--ss-purple) !important;
    color: var(--ss-on-purple) !important;
    border: 1px solid var(--ss-purple) !important;
}

.stButton > button[kind="primary"]:hover {
    background-color: var(--ss-purple-hover) !important;
    border-color: var(--ss-purple-hover) !important;
    color: var(--ss-on-purple) !important;
}

.stButton > button[kind="primary"]:focus-visible {
    background-color: var(--ss-purple-hover) !important;
    color: var(--ss-on-purple) !important;
    box-shadow: 0 0 0 3px var(--ss-purple-soft) !important;
    outline: none !important;
}

.stButton > button[kind="primary"]:active {
    background-color: var(--ss-purple-active) !important;
    border-color: var(--ss-purple-active) !important;
    color: var(--ss-on-purple) !important;
}

/* Default/tertiary buttons in main content */
.stButton > button:not([kind="primary"]):not([kind="secondary"]) {
    background-color: var(--ss-elevated) !important;
    color: var(--ss-text) !important;
    border: 1px solid var(--ss-border) !important;
}

.stButton > button:not([kind="primary"]):not([kind="secondary"]):hover {
    background-color: var(--ss-elevated-hover) !important;
    color: var(--ss-on-purple) !important;
    border-color: var(--ss-border-focus) !important;
}

/* ─── Tabs ─── */
.stTabs [data-baseweb="tab-list"] {
    gap: 6px;
    background: transparent;
    border-bottom: 1px solid var(--ss-border);
}

.stTabs [data-baseweb="tab"] {
    background-color: var(--ss-elevated) !important;
    color: var(--ss-text-muted) !important;
    border-radius: 8px 8px 0 0 !important;
    border: 1px solid transparent !important;
    padding: 0.5rem 1rem !important;
}

.stTabs [data-baseweb="tab"]:hover {
    background-color: var(--ss-elevated-hover) !important;
    color: var(--ss-text) !important;
}

.stTabs [data-baseweb="tab"][aria-selected="true"] {
    background-color: var(--ss-purple-soft) !important;
    color: var(--ss-on-purple) !important;
    border-color: var(--ss-border-focus) !important;
    border-bottom-color: transparent !important;
}

.stTabs [data-baseweb="tab"] p,
.stTabs [data-baseweb="tab"] span {
    color: inherit !important;
}

/* ─── Inputs ─── */
.stTextInput input,
.stTextArea textarea,
.stNumberInput input,
div[data-baseweb="select"] > div {
    background-color: var(--ss-elevated) !important;
    color: var(--ss-text) !important;
    border-color: var(--ss-border) !important;
    border-radius: 8px !important;
}

.stTextInput input:hover,
.stTextArea textarea:hover,
.stNumberInput input:hover {
    border-color: var(--ss-border-focus) !important;
}

.stTextInput input:focus,
.stTextArea textarea:focus,
.stNumberInput input:focus {
    border-color: var(--ss-border-focus) !important;
    box-shadow: 0 0 0 2px var(--ss-purple-soft) !important;
}

.stTextInput label,
.stTextArea label,
.stNumberInput label,
.stSelectbox label,
.stDateInput label {
    color: var(--ss-text-muted) !important;
}

/* Select dropdown menu */
div[data-baseweb="popover"] li {
    background-color: var(--ss-surface) !important;
    color: var(--ss-text) !important;
}

div[data-baseweb="popover"] li:hover,
div[data-baseweb="popover"] li[aria-selected="true"] {
    background-color: var(--ss-purple-soft) !important;
    color: var(--ss-on-purple) !important;
}

/* ─── Dataframes ─── */
[data-testid="stDataFrame"] {
    border: 1px solid var(--ss-border);
    border-radius: 10px;
}

[data-testid="stDataFrame"] div {
    color: var(--ss-text);
}

/* ─── Cards & content ─── */
.ss-metric-card {
    background: var(--ss-surface);
    border: 1px solid var(--ss-border);
    border-radius: 14px;
    padding: 1.15rem 1.25rem;
    min-height: 100px;
}

.ss-metric-label {
    font-size: 0.7rem;
    font-weight: 600;
    color: var(--ss-text-muted);
    letter-spacing: 0.05em;
    text-transform: uppercase;
}

.ss-metric-value {
    font-size: 1.65rem;
    font-weight: 700;
    color: var(--ss-text);
    margin: 0.35rem 0;
}

.ss-metric-sub { font-size: 0.8rem; color: var(--ss-text-muted); }
.ss-metric-up { color: var(--ss-danger); font-size: 0.8rem; }
.ss-metric-down { color: var(--ss-success); font-size: 0.8rem; }
.ss-metric-pos { color: var(--ss-success); font-size: 0.8rem; }

.ss-card {
    background: var(--ss-surface);
    border: 1px solid var(--ss-border);
    border-radius: 14px;
    padding: 1.25rem;
    margin-bottom: 1rem;
}

.ss-card-title {
    font-size: 0.95rem;
    font-weight: 600;
    color: var(--ss-text);
    margin-bottom: 1rem;
}

.ss-cat-row {
    display: flex;
    align-items: center;
    gap: 0.75rem;
    padding: 0.55rem 0.5rem;
    margin: 0 -0.5rem;
    border-bottom: 1px solid var(--ss-border);
    border-radius: 8px;
    transition: background-color 0.15s ease;
}

.ss-cat-row:hover {
    background-color: var(--ss-elevated-hover);
}

.ss-cat-icon {
    width: 36px;
    height: 36px;
    border-radius: 10px;
    background: var(--ss-elevated);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 1.1rem;
    flex-shrink: 0;
}

.ss-cat-name { flex: 1; color: var(--ss-text); font-weight: 500; font-size: 0.9rem; }
.ss-cat-amt { color: var(--ss-text); font-weight: 600; font-size: 0.9rem; white-space: nowrap; }

.ss-cat-bar-wrap {
    flex: 2;
    height: 6px;
    background: var(--ss-elevated);
    border-radius: 3px;
    overflow: hidden;
}

.ss-cat-bar {
    height: 100%;
    background: var(--ss-purple);
    border-radius: 3px;
}

.ss-txn-row {
    display: flex;
    align-items: center;
    gap: 0.75rem;
    padding: 0.65rem 0.5rem;
    margin: 0 -0.5rem;
    border-bottom: 1px solid var(--ss-border);
    border-radius: 8px;
    transition: background-color 0.15s ease;
}

.ss-txn-row:hover {
    background-color: var(--ss-elevated-hover);
}

.ss-txn-row:hover .ss-txn-amt { color: #FCA5A5; }
.ss-txn-row:hover .ss-cat-name,
.ss-txn-row:hover div[style*="color:#F1F5F9"] {
    color: var(--ss-text) !important;
}

.ss-txn-amt { color: var(--ss-danger); font-weight: 600; margin-left: auto; }
.ss-txn-date { color: var(--ss-text-dim); font-size: 0.75rem; min-width: 70px; text-align: right; }

.ss-insight-pill {
    display: inline-block;
    padding: 0.4rem 0.9rem;
    margin: 0.25rem 0.35rem 0.25rem 0;
    border-radius: 999px;
    background: var(--ss-elevated);
    border: 1px solid var(--ss-border);
    color: var(--ss-text);
    font-size: 0.8rem;
    cursor: default;
    transition: background-color 0.15s ease, color 0.15s ease, border-color 0.15s ease;
}

.ss-insight-pill:hover {
    background: var(--ss-elevated-hover);
    color: var(--ss-on-purple);
    border-color: var(--ss-border-focus);
}

.ss-alert-bar {
    background: rgba(45, 212, 191, 0.15);
    border: 1px solid rgba(45, 212, 191, 0.35);
    border-radius: 12px;
    padding: 0.9rem 1.25rem;
    color: #99F6E4;
    font-size: 0.9rem;
    margin-top: 0.75rem;
}

.ss-greeting {
    font-size: 1.75rem;
    font-weight: 700;
    color: var(--ss-text);
    margin: 0;
}

.ss-subgreeting {
    color: var(--ss-text-muted);
    font-size: 0.95rem;
    margin: 0.25rem 0 0 0;
}

/* ─── AI Advisor ─── */
.ss-advisor-hero {
    background: linear-gradient(135deg, rgba(139, 92, 246, 0.2) 0%, rgba(109, 40, 217, 0.08) 100%);
    border: 1px solid rgba(139, 92, 246, 0.35);
    border-radius: 16px;
    padding: 1.5rem 1.75rem;
    margin-bottom: 1.25rem;
}

.ss-score-ring {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    width: 110px;
    height: 110px;
    border-radius: 50%;
    border: 4px solid var(--ss-purple);
    background: var(--ss-surface-2);
    flex-shrink: 0;
}

.ss-score-num {
    font-size: 2rem;
    font-weight: 700;
    color: var(--ss-text);
    line-height: 1;
}

.ss-score-label {
    font-size: 0.7rem;
    color: var(--ss-text-muted);
    text-transform: uppercase;
    letter-spacing: 0.05em;
    margin-top: 0.25rem;
}

.ss-insight-card {
    background: var(--ss-surface);
    border: 1px solid var(--ss-border);
    border-radius: 12px;
    padding: 1rem 1.15rem;
    margin-bottom: 0.65rem;
    border-left: 4px solid var(--ss-border);
}

.ss-insight-card.kind-warning { border-left-color: #F97316; }
.ss-insight-card.kind-save { border-left-color: #2DD4BF; }
.ss-insight-card.kind-success { border-left-color: #4ADE80; }
.ss-insight-card.kind-tip { border-left-color: #8B5CF6; }
.ss-insight-card.kind-review { border-left-color: #60A5FA; }

.ss-insight-title {
    font-weight: 600;
    color: var(--ss-text);
    font-size: 0.95rem;
    margin-bottom: 0.35rem;
}

.ss-insight-detail {
    color: var(--ss-text-muted);
    font-size: 0.85rem;
    line-height: 1.45;
}

.ss-insight-metric {
    display: inline-block;
    margin-top: 0.5rem;
    padding: 0.2rem 0.55rem;
    border-radius: 6px;
    background: var(--ss-elevated);
    color: var(--ss-text);
    font-size: 0.75rem;
    font-weight: 600;
}

.ss-quick-win {
    padding: 0.5rem 0;
    color: var(--ss-text);
    font-size: 0.9rem;
    border-bottom: 1px solid var(--ss-border);
}

.ss-quick-win:last-child { border-bottom: none; }

.ss-potential-save {
    font-size: 1.5rem;
    font-weight: 700;
    color: #2DD4BF;
}

.stPlotlyChart { margin: 0; }

/* ─── Import page ─── */
.ss-import-panel {
    background: var(--ss-surface);
    border: 1px solid var(--ss-border);
    border-radius: 14px;
    padding: 1.15rem 1.25rem;
    margin-bottom: 0.85rem;
}

.ss-import-panel-title {
    font-size: 0.7rem;
    font-weight: 600;
    color: var(--ss-text-muted);
    letter-spacing: 0.06em;
    text-transform: uppercase;
    margin: 0 0 0.85rem 0;
}

.ss-import-status {
    display: inline-flex;
    align-items: center;
    gap: 0.4rem;
    padding: 0.35rem 0.75rem;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 500;
    margin-bottom: 1rem;
}

.ss-import-status.ready {
    background: rgba(74, 222, 128, 0.12);
    border: 1px solid rgba(74, 222, 128, 0.35);
    color: #86EFAC;
}

.ss-import-status.warn {
    background: rgba(249, 115, 22, 0.12);
    border: 1px solid rgba(249, 115, 22, 0.35);
    color: #FDBA74;
}

.ss-import-hint {
    color: var(--ss-text-muted);
    font-size: 0.82rem;
    line-height: 1.45;
    margin: 0.5rem 0 0 0;
}

.ss-import-formats {
    display: flex;
    flex-wrap: wrap;
    gap: 0.35rem;
    margin-top: 0.65rem;
}

.ss-import-format {
    padding: 0.2rem 0.55rem;
    border-radius: 6px;
    background: var(--ss-elevated);
    border: 1px solid var(--ss-border);
    color: var(--ss-text-muted);
    font-size: 0.72rem;
    font-weight: 500;
}

.ss-import-preview-banner {
    background: linear-gradient(135deg, rgba(139, 92, 246, 0.18) 0%, rgba(109, 40, 217, 0.06) 100%);
    border: 1px solid rgba(139, 92, 246, 0.3);
    border-radius: 12px;
    padding: 1rem 1.25rem;
    margin-bottom: 1rem;
}

.ss-import-preview-title {
    font-size: 0.95rem;
    font-weight: 600;
    color: var(--ss-text);
    margin: 0 0 0.25rem 0;
}

.ss-import-preview-meta {
    color: var(--ss-text-muted);
    font-size: 0.82rem;
    margin: 0;
}

/* Alerts */
.stAlert > div {
    color: var(--ss-text) !important;
}

#MainMenu, footer, header[data-testid="stHeader"] {
    visibility: hidden;
    height: 0;
}
</style>
"""

CATEGORY_ICONS = {
    "Housing": "🏠",
    "Groceries": "🛒",
    "Transport": "🚗",
    "Shopping": "🛍️",
    "Food & Dining": "🍽️",
    "Dining": "🍽️",
    "Entertainment": "🎬",
    "Subscriptions": "📱",
    "Health": "💊",
    "Utilities": "💡",
    "Uncategorized": "📦",
}


def metric_card(label: str, value: str, sub: str = "", sub_class: str = "ss-metric-sub") -> str:
    sub_html = f'<div class="{sub_class}">{sub}</div>' if sub else ""
    return f"""
    <div class="ss-metric-card">
        <div class="ss-metric-label">{label}</div>
        <div class="ss-metric-value">{value}</div>
        {sub_html}
    </div>
    """


def category_icon(name: str) -> str:
    return CATEGORY_ICONS.get(name, CATEGORY_ICONS.get(name.split()[0] if name else "", "📦"))
