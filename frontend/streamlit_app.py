"""
SmartSpend — personal finance dashboard
Streamlit UI · FastAPI backend
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import logging

from api_client import ApiError, BuckWiseClient
from error_display import show_error
from styles import CUSTOM_CSS, category_icon, metric_card

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

# --- Page config (must be first Streamlit call) ---
st.set_page_config(
    page_title="SmartSpend",
    page_icon="💜",
    layout="wide",
    initial_sidebar_state="expanded",
)

PURPLE = "#8B5CF6"
CHART_COLORS = ["#8B5CF6", "#2DD4BF", "#F59E0B", "#EC4899", "#EAB308", "#6366F1", "#14B8A6"]

if "page" not in st.session_state:
    st.session_state.page = "Dashboard"
if "period" not in st.session_state:
    st.session_state.period = "month"
if "currency_suffix" not in st.session_state:
    st.session_state.currency_suffix = "kr"


@st.cache_resource
def get_client(_client_version: int = 2) -> BuckWiseClient:
    return BuckWiseClient()


def fmt_money(val, suffix: str | None = None) -> str:
    suf = suffix or st.session_state.get("currency_code", "USD")
    try:
        n = float(val)
        if suf in ("NOK", "SEK", "kr"):
            return f"{n:,.0f} kr".replace(",", " ")
        if suf == "EUR":
            return f"€{n:,.2f}"
        if suf == "GBP":
            return f"£{n:,.2f}"
        if suf == "INR":
            return f"₹{n:,.2f}"
        if suf == "USD":
            return f"${n:,.2f}"
        return f"{n:,.2f} {suf}"
    except (TypeError, ValueError):
        return f"0 {suf}"


def sync_currency_from_settings() -> None:
    try:
        s = fetch_settings()
        st.session_state.currency_code = s.get("currency", "USD")
    except ApiError:
        pass


def invalidate_cache() -> None:
    st.cache_data.clear()


@st.cache_data(ttl=30, show_spinner=False)
def cached_health() -> bool:
    try:
        get_client().health()
        return True
    except ApiError:
        return False


@st.cache_data(ttl=20, show_spinner=False)
def fetch_dashboard(period: str) -> dict:
    return get_client().dashboard(period)


@st.cache_data(ttl=20, show_spinner=False)
def fetch_categories() -> list[dict]:
    return get_client().list_categories()


@st.cache_data(ttl=20, show_spinner=False)
def fetch_expenses_lite() -> list[dict]:
    return get_client().list_expenses(limit=100)


@st.cache_data(ttl=60, show_spinner=False)
def fetch_watches() -> list[dict]:
    return get_client().list_watches()


@st.cache_data(ttl=30, show_spinner=False)
def fetch_advisor(period: str) -> dict:
    return get_client().advisor_report(period)


@st.cache_data(ttl=60, show_spinner=False)
def fetch_settings() -> dict:
    return get_client().get_settings()


@st.cache_data(ttl=300, show_spinner=False)
def fetch_countries() -> list[dict]:
    return get_client().list_countries()


def greeting() -> str:
    h = datetime.now().hour
    if h < 12:
        return "Good morning"
    if h < 17:
        return "Good afternoon"
    return "Good evening"


def _nav_slug(label: str) -> str:
    return label.replace(" ", "_").replace("&", "and")


def _nav_key(label: str) -> str:
    return f"nav_{_nav_slug(label)}"


def _inject_active_nav_css() -> None:
    """Highlight current page in sidebar (uses Streamlit st-key-* widget classes)."""
    slug = _nav_key(st.session_state.page)
    st.markdown(
        f"""
        <style>
        section[data-testid="stSidebar"] div[class*="st-key-{slug}"] button {{
            background-color: rgba(139, 92, 246, 0.22) !important;
            color: #FFFFFF !important;
            border-color: #8B5CF6 !important;
            font-weight: 600 !important;
        }}
        section[data-testid="stSidebar"] div[class*="st-key-{slug}"] button:hover {{
            background-color: rgba(139, 92, 246, 0.35) !important;
            color: #FFFFFF !important;
        }}
        section[data-testid="stSidebar"] div[class*="st-key-{slug}"] button p {{
            color: #FFFFFF !important;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def _nav_button(label: str) -> None:
    if st.button(label, key=_nav_key(label), use_container_width=True):
        st.session_state.page = label
        st.rerun()


def render_sidebar() -> None:
    with st.sidebar:
        st.markdown('<div class="ss-logo">SmartSpend</div>', unsafe_allow_html=True)
        _inject_active_nav_css()

        st.markdown('<p class="ss-nav-label">OVERVIEW</p>', unsafe_allow_html=True)
        for label in ["Dashboard", "Transactions", "Analytics"]:
            _nav_button(label)

        st.markdown('<p class="ss-nav-label">SMART TOOLS</p>', unsafe_allow_html=True)
        for label in ["Deal Finder", "AI Advisor", "Import Data"]:
            _nav_button(label)

        st.markdown('<p class="ss-nav-label">SETTINGS</p>', unsafe_allow_html=True)
        _nav_button("Global Settings")

        try:
            dash = fetch_dashboard("month")
            spent = float(dash["summary"]["total_spend"])
            budget = float(dash["monthly_budget"])
            pct = min(100, int(spent / budget * 100)) if budget > 0 else 0
            st.markdown(
                f"""
                <div class="ss-budget-box">
                    <div class="ss-budget-title">MONTHLY BUDGET</div>
                    <div style="color:#F1F5F9;font-weight:600;">{fmt_money(spent)}</div>
                    <div class="ss-budget-bar"><div class="ss-budget-fill" style="width:{pct}%;"></div></div>
                    <div style="color:#8B949E;font-size:0.8rem;">of {fmt_money(budget)}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        except ApiError:
            pass

        if st.button("Load demo data", use_container_width=True):
            get_client().seed()
            invalidate_cache()
            st.rerun()


@st.fragment
def period_selector() -> str:
    cols = st.columns([1, 1, 1, 2])
    periods = ["week", "month", "year"]
    labels = ["Week", "Month", "Year"]
    for i, (p, lbl) in enumerate(zip(periods, labels)):
        with cols[i]:
            if st.button(
                lbl,
                key=f"period_{p}",
                type="primary" if st.session_state.period == p else "secondary",
                use_container_width=True,
            ):
                st.session_state.period = p
                st.rerun()
    return st.session_state.period


def chart_bar_time_series(ts: list[dict]) -> None:
    if not ts:
        st.caption("No spending data for this period.")
        return
    df = pd.DataFrame(ts)
    df["total"] = df["total"].astype(float)
    fig = go.Figure(
        data=[go.Bar(x=df["label"], y=df["total"], marker_color=PURPLE, marker_line_width=0)]
    )
    fig.update_layout(
        title=None,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#8B949E", size=11),
        height=320,
        margin=dict(l=40, r=20, t=10, b=40),
        xaxis=dict(gridcolor="#21262D", showgrid=False),
        yaxis=dict(gridcolor="#21262D", gridwidth=1),
        bargap=0.35,
    )
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})


def chart_donut_categories(cats: list[dict]) -> None:
    if not cats:
        st.caption("No categories yet.")
        return
    df = pd.DataFrame(cats)
    df["total"] = df["total"].astype(float)
    fig = go.Figure(
        data=[
            go.Pie(
                labels=df["category_name"],
                values=df["total"],
                hole=0.62,
                marker=dict(colors=CHART_COLORS * 3),
                textinfo="none",
            )
        ]
    )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#E2E8F0"),
        height=320,
        margin=dict(l=10, r=10, t=10, b=10),
        showlegend=True,
        legend=dict(orientation="h", y=-0.05, font=dict(size=10)),
    )
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})


def render_category_breakdown(cats: list[dict]) -> None:
    for c in cats[:8]:
        pct = c.get("percentage", 0)
        icon = category_icon(c.get("category_name", ""))
        st.markdown(
            f"""
            <div class="ss-cat-row">
                <div class="ss-cat-icon">{icon}</div>
                <div class="ss-cat-name">{c['category_name']}</div>
                <div class="ss-cat-bar-wrap"><div class="ss-cat-bar" style="width:{pct}%;"></div></div>
                <div class="ss-cat-amt">{fmt_money(c['total'])}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_transactions(rows: list[dict], limit: int = 7) -> None:
    for e in rows[:limit]:
        name = e.get("item_name") or e.get("merchant") or "Expense"
        cat = e.get("category_name") or "—"
        icon = category_icon(cat)
        spent = e.get("spent_on", "")[:10]
        st.markdown(
            f"""
            <div class="ss-txn-row">
                <div class="ss-cat-icon">{icon}</div>
                <div>
                    <div style="color:#F1F5F9;font-weight:500;">{name}</div>
                    <div style="color:#6B7280;font-size:0.75rem;">{cat}</div>
                </div>
                <div class="ss-txn-amt">{fmt_money(e['amount'])}</div>
                <div class="ss-txn-date">{spent}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


@st.fragment
def render_dashboard() -> None:
    period = period_selector()

    try:
        data = fetch_dashboard(period)
    except ApiError as e:
        show_error(e)
        return

    summary = data["summary"]
    income = float(data["monthly_income"])
    budget = float(data["monthly_budget"])
    spent = float(summary["total_spend"])
    net = income - spent
    budget_pct = min(100, int(spent / budget * 100)) if budget > 0 else 0
    vs = summary.get("vs_previous_period_pct")

    hdr_l, hdr_r = st.columns([3, 2])
    with hdr_l:
        st.markdown(f'<p class="ss-greeting">{greeting()} 👋</p>', unsafe_allow_html=True)
        st.markdown(
            '<p class="ss-subgreeting">Here\'s where your money is going this period.</p>',
            unsafe_allow_html=True,
        )
    with hdr_r:
        _, add_col = st.columns([2, 1])
        with add_col:
            if st.button("+ Add", type="primary", use_container_width=True):
                st.session_state.page = "Transactions"
                st.session_state.show_add = True
                st.rerun()

    vs_txt = f"↑ {abs(vs):.1f}% vs last {period}" if vs is not None and vs > 0 else (
        f"↓ {abs(vs):.1f}% vs last {period}" if vs is not None else ""
    )
    vs_cls = "ss-metric-up" if vs and vs > 0 else "ss-metric-down"

    m1, m2, m3, m4 = st.columns(4)
    with m1:
        st.markdown(
            metric_card("TOTAL SPENT", fmt_money(spent), vs_txt, vs_cls),
            unsafe_allow_html=True,
        )
    with m2:
        st.markdown(metric_card("INCOME", fmt_money(income), "This month"), unsafe_allow_html=True)
    with m3:
        st.markdown(
            metric_card("NET SAVINGS", fmt_money(net), "✓ Positive" if net >= 0 else "Negative", "ss-metric-pos"),
            unsafe_allow_html=True,
        )
    with m4:
        st.markdown(
            metric_card(
                "BUDGET USED",
                f"{budget_pct}%",
                f"{fmt_money(spent)} of {fmt_money(budget)}",
                "ss-metric-up" if budget_pct >= 100 else "ss-metric-sub",
            ),
            unsafe_allow_html=True,
        )

    ch1, ch2 = st.columns([1.35, 1])
    with ch1:
        st.markdown('<div class="ss-card"><div class="ss-card-title">Spending Over Time</div>', unsafe_allow_html=True)
        chart_bar_time_series(summary.get("time_series", []))
        st.markdown("</div>", unsafe_allow_html=True)
    with ch2:
        st.markdown('<div class="ss-card"><div class="ss-card-title">By Category</div>', unsafe_allow_html=True)
        chart_donut_categories(summary.get("by_category", []))
        st.markdown("</div>", unsafe_allow_html=True)

    b1, b2 = st.columns([1, 1])
    with b1:
        st.markdown('<div class="ss-card"><div class="ss-card-title">Category Breakdown</div>', unsafe_allow_html=True)
        render_category_breakdown(summary.get("by_category", []))
        st.markdown("</div>", unsafe_allow_html=True)
    with b2:
        st.markdown(
            '<div class="ss-card"><div class="ss-card-title">Recent Transactions '
            '<span style="float:right;font-size:0.8rem;color:#8B5CF6;">View all →</span></div>',
            unsafe_allow_html=True,
        )
        render_transactions(data.get("recent_expenses", []))
        st.markdown("</div>", unsafe_allow_html=True)

    top_cat = summary.get("top_category") or "—"
    sub_n = data.get("subscription_count", 0)
    st.markdown('<div class="ss-card"><div class="ss-card-title">💡 Smart Insights</div>', unsafe_allow_html=True)
    st.markdown(
        f"""
        <span class="ss-insight-pill">Top spend: {top_cat}</span>
        <span class="ss-insight-pill">Month overview</span>
        <span class="ss-insight-pill">Budget tracking</span>
        <span class="ss-insight-pill">Find better deals</span>
        <span class="ss-insight-pill">Export report</span>
        <div class="ss-alert-bar">
            💡 You have {sub_n} subscription expense{'s' if sub_n != 1 else ''}.
            Review which ones you use.
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown("</div>", unsafe_allow_html=True)


def render_transactions_page() -> None:
    st.markdown('<p class="ss-greeting">Transactions</p>', unsafe_allow_html=True)
    show_add = st.session_state.pop("show_add", False)
    tab_add, tab_list = st.tabs(["+ Add expense", "All transactions"])

    try:
        categories = fetch_categories()
    except ApiError as e:
        show_error(e)
        return
    cat_names = [c["name"] for c in categories]

    with tab_add:
        with st.form("add_expense", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            amount = c1.number_input("Amount", min_value=0.01, value=10.0, step=0.01)
            spent_on = c2.date_input("Date", value=date.today())
            quantity = c3.number_input("Quantity", min_value=0.01, value=1.0)
            item_name = st.text_input("Item / merchant")
            category_name = st.selectbox("Category", cat_names) if cat_names else st.text_input("Category")
            notes = st.text_area("Notes", height=68)
            if st.form_submit_button("Save", type="primary"):
                try:
                    get_client().create_expense(
                        {
                            "amount": str(Decimal(str(amount)).quantize(Decimal("0.01"))),
                            "spent_on": spent_on.isoformat(),
                            "quantity": str(Decimal(str(quantity))),
                            "item_name": item_name or None,
                            "category_name": category_name,
                            "notes": notes or None,
                        }
                    )
                    invalidate_cache()
                    st.success("Saved")
                    st.rerun()
                except ApiError as e:
                    show_error(e)

    with tab_list:
        try:
            expenses = fetch_expenses_lite()
        except ApiError as e:
            show_error(e)
            return
        if not expenses:
            st.info("No transactions yet.")
            return
        df = pd.DataFrame(expenses)[
            ["spent_on", "item_name", "category_name", "amount", "merchant"]
        ].sort_values("spent_on", ascending=False)
        st.dataframe(df, use_container_width=True, hide_index=True, height=400)


def render_analytics_page() -> None:
    st.markdown('<p class="ss-greeting">Analytics</p>', unsafe_allow_html=True)
    period = st.session_state.period
    try:
        summary = fetch_dashboard(period)["summary"]
    except ApiError as e:
        show_error(e)
        return
    items = summary.get("by_item", [])
    if items:
        df = pd.DataFrame(items)
        df["total"] = df["total"].astype(float)
        st.dataframe(
            df[["item_name", "total", "unit_price_avg", "transaction_count"]],
            use_container_width=True,
            hide_index=True,
        )


def render_deal_finder() -> None:
    sync_currency_from_settings()
    st.markdown('<p class="ss-greeting">Deal Finder</p>', unsafe_allow_html=True)
    try:
        cfg = fetch_settings()
    except ApiError as e:
        show_error(e)
        return

    st.markdown(
        f'<p class="ss-subgreeting">AI agent scans your <b>last 10 transactions</b> and finds offers in '
        f'<b>{cfg["country_name"]}</b> at the same or lower price than you paid.</p>',
        unsafe_allow_html=True,
    )

    mode_badge = "🤖 LLM agent" if cfg.get("has_api_key") else "⚙️ Fallback (add API key in Global Settings)"
    st.caption(f"Mode: {mode_badge} · Currency: {cfg['currency']} · Locale: {cfg['locale']}")

    c1, c2, c3 = st.columns([2, 1, 1])
    with c1:
        scan = st.button("Scan my last 10 purchases", type="primary", use_container_width=True)
    with c2:
        force = st.checkbox("Force refresh", help="Bypass 1h cache (uses another Gemini call)")
    with c3:
        if not cfg.get("has_api_key"):
            if st.button("Settings", use_container_width=True):
                st.session_state.page = "Global Settings"
                st.rerun()

    if scan:
        with st.spinner("Deal agent is comparing prices (1 batched LLM call)…"):
            try:
                st.session_state.deal_scan = get_client().scan_recent_deals(10, force_refresh=force)
            except ApiError as e:
                show_error(e)

    report = st.session_state.get("deal_scan")
    if not report:
        st.info("Click **Scan my last 10 purchases** to run the deal agent.")
        return

    st.markdown(
        f"""
        <div class="ss-advisor-hero">
            <p style="margin:0;color:#E2E8F0;">{report['summary']}</p>
            <p style="margin:0.5rem 0 0;color:#2DD4BF;font-weight:600;">
                Potential savings: {fmt_money(report['total_potential_savings'], report['currency'])}
            </p>
            <p style="margin:0.35rem 0 0;color:#8B949E;font-size:0.8rem;">
                Agent: {report['agent_mode']} · {report['country_name']} ({report['country_code']})
                · LLM calls: {report.get('llm_calls', 0)}
                {' (cached)' if report.get('llm_cached') else ''}
                {f" · {report['llm_duration_ms']}ms" if report.get('llm_duration_ms') else ''}
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    for match in report.get("results", []):
        paid = match["unit_price"]
        best = match.get("best_deal")
        header = match["item_name"]
        sub = f"{match.get('category_name') or '—'} · paid {fmt_money(paid, match['currency'])} on {match['spent_on']}"
        save_txt = ""
        if best and float(match.get("savings_vs_paid", 0)) > 0:
            save_txt = f' · <span style="color:#2DD4BF;">Save {fmt_money(match["savings_vs_paid"], match["currency"])}</span>'

        st.markdown(
            f"""
            <div class="ss-card" style="margin-top:0.75rem;">
                <div class="ss-insight-title">{header}</div>
                <div class="ss-insight-detail">{sub}{save_txt}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if match.get("agent_note"):
            st.caption(match["agent_note"])

        deals = match.get("matching_deals", [])
        if not deals:
            st.write("No offers at or below your price in this country.")
            continue

        for d in deals:
            st.markdown(
                f"""
                <div class="ss-insight-card kind-save">
                    <div class="ss-insight-title">{d['retailer']} — {d['store_name']}</div>
                    <div class="ss-insight-detail">
                        <b>{fmt_money(d['price'], d['currency'])}</b>
                        {' ✓ at or below your price' if d.get('meets_target') else ''}
                        {(' · ' + d['address_or_region']) if d.get('address_or_region') else ''}
                    </div>
                    <div class="ss-insight-detail" style="margin-top:0.35rem;">
                        <a href="{d['website_url']}" target="_blank" style="color:#A78BFA;">{d['website_url']}</a>
                    </div>
                    {f'<div class="ss-insight-detail" style="margin-top:0.25rem;">{d["notes"]}</div>' if d.get('notes') else ''}
                </div>
                """,
                unsafe_allow_html=True,
            )


def _method_label(method: str) -> str:
    labels = {
        "classic_csv": "📊 CSV parser",
        "classic_excel": "📊 Excel parser",
        "classic_pdf_text": "📄 PDF text",
        "classic_pdf_tables": "📄 PDF tables",
        "classic_pdf_ocr": "📄 PDF + OCR",
        "classic_image_ocr": "🖼️ Image OCR",
        "vision_llm_image": "🤖 AI Vision (image)",
        "vision_llm_pdf": "🤖 AI Vision (PDF)",
        "mixed": "📁 Multiple methods",
    }
    return labels.get(method, method)


def _import_mode_hints() -> dict[str, str]:
    return {
        "auto": "Picks the best path per file — spreadsheets instantly, receipts via OCR or vision.",
        "classic": "Fast, offline parsing with pandas, PDF text, and RapidOCR. No API key needed.",
        "vision": "Best for crumpled receipts and scanned PDFs. Uses your configured LLM vision model.",
    }


def _merge_import_previews(previews: list[dict]) -> dict:
    if len(previews) == 1:
        return previews[0]

    all_rows: list[dict] = []
    all_warnings: list[str] = []
    methods: set[str] = set()
    filenames: list[str] = []
    file_kinds: set[str] = set()
    llm_calls = 0
    llm_cached = False
    llm_duration_ms = 0

    for preview in previews:
        all_rows.extend(preview.get("rows", []))
        for warning in preview.get("warnings", []):
            all_warnings.append(f"{preview['filename']}: {warning}")
        methods.add(preview.get("extraction_method", "unknown"))
        filenames.append(preview["filename"])
        file_kinds.add(preview.get("file_kind", "file"))
        llm_calls += preview.get("llm_calls", 0)
        llm_cached = llm_cached or preview.get("llm_cached", False)
        duration = preview.get("llm_duration_ms")
        if duration:
            llm_duration_ms += duration

    if len(filenames) <= 3:
        filename = ", ".join(filenames)
    else:
        filename = f"{len(filenames)} files"

    return {
        "filename": filename,
        "filenames": filenames,
        "file_kind": "mixed" if len(file_kinds) > 1 else next(iter(file_kinds)),
        "extraction_method": next(iter(methods)) if len(methods) == 1 else "mixed",
        "mode_requested": previews[0].get("mode_requested"),
        "rows": all_rows,
        "warnings": all_warnings,
        "row_count": len(all_rows),
        "llm_calls": llm_calls,
        "llm_cached": llm_cached,
        "llm_duration_ms": llm_duration_ms or None,
    }


def _render_import_preview(preview: dict) -> None:
    llm_sub = ""
    if preview.get("llm_calls", 0) or preview.get("llm_cached"):
        llm_sub = (
            f"LLM calls: {preview.get('llm_calls', 0)}"
            f"{' · cached' if preview.get('llm_cached') else ''}"
        )

    st.markdown(
        f"""
        <div class="ss-import-preview-banner">
            <p class="ss-import-preview-title">Preview ready — review before importing</p>
            <p class="ss-import-preview-meta">
                {_method_label(preview['extraction_method'])} · {preview['filename']}
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    m1, m2, m3 = st.columns(3)
    with m1:
        st.markdown(
            metric_card("TRANSACTIONS", str(preview["row_count"]), "Edit rows below if needed"),
            unsafe_allow_html=True,
        )
    with m2:
        st.markdown(
            metric_card("EXTRACTION", _method_label(preview["extraction_method"]), llm_sub or "No LLM used"),
            unsafe_allow_html=True,
        )
    with m3:
        rows = preview.get("rows", [])
        source_files = sorted({r.get("source_file") for r in rows if r.get("source_file")})
        filenames = preview.get("filenames") or source_files or [preview["filename"]]
        if len(filenames) == 1:
            fname = filenames[0]
            short_name = fname if len(fname) <= 22 else f"{fname[:19]}…"
            source_sub = preview.get("file_kind", "file").upper()
        else:
            short_name = f"{len(filenames)} files"
            source_sub = preview.get("file_kind", "file").upper()
        st.markdown(
            metric_card("SOURCE", short_name, source_sub),
            unsafe_allow_html=True,
        )
        if len(filenames) > 1:
            st.caption(", ".join(filenames))

    for w in preview.get("warnings", []):
        st.caption(f"ℹ️ {w}")

    rows = preview.get("rows", [])
    if not rows:
        return

    df = pd.DataFrame(rows)
    base_cols = ["spent_on", "item_name", "category_name", "amount", "merchant", "source_file", "confidence"]
    show_cols = [c for c in base_cols if c in df.columns]
    if "source_file" in show_cols and df["source_file"].isna().all():
        show_cols.remove("source_file")
    with st.container(border=True):
        st.markdown("**Transaction preview**")
        edited = st.data_editor(
            df[show_cols],
            use_container_width=True,
            hide_index=True,
            num_rows="dynamic",
            key="import_preview_editor",
        )

    _, discard_col, import_col = st.columns([2, 1, 1])
    with discard_col:
        if st.button("Discard", use_container_width=True):
            st.session_state.pop("import_preview", None)
            st.rerun()
    with import_col:
        if st.button("Import all", type="primary", use_container_width=True):
            commit_rows = []
            for _, r in edited.iterrows():
                commit_rows.append(
                    {
                        "amount": str(r["amount"]),
                        "spent_on": str(r["spent_on"])[:10],
                        "item_name": r.get("item_name") or None,
                        "category_name": r.get("category_name")
                        if pd.notna(r.get("category_name"))
                        else None,
                        "merchant": r.get("merchant") if pd.notna(r.get("merchant")) else None,
                        "quantity": "1",
                        "confidence": float(r["confidence"])
                        if pd.notna(r.get("confidence"))
                        else None,
                    }
                )
            try:
                r = get_client().import_commit(
                    {
                        "filename": preview["filename"],
                        "source": preview["extraction_method"],
                        "extraction_method": preview["extraction_method"],
                        "rows": commit_rows,
                    }
                )
                invalidate_cache()
                st.session_state.pop("import_preview", None)
                st.success(r.get("message", "Imported"))
                st.rerun()
            except ApiError as e:
                show_error(e)


def render_import_page() -> None:
    st.markdown('<p class="ss-greeting">Import Data</p>', unsafe_allow_html=True)
    st.markdown(
        '<p class="ss-subgreeting">Upload one or more files, preview extracted transactions, then confirm the import.</p>',
        unsafe_allow_html=True,
    )

    try:
        cfg = fetch_settings()
        has_llm = cfg.get("has_api_key", False)
    except ApiError:
        cfg = {}
        has_llm = False

    if has_llm:
        status_html = (
            f'<span class="ss-import-status ready">● LLM ready · '
            f'{cfg.get("llm_provider", "gemini")} · {cfg.get("country_name", "—")}</span>'
        )
    else:
        status_html = (
            '<span class="ss-import-status warn">● No API key — Classic OCR only '
            "(add one in Global Settings for AI Vision)</span>"
        )
    st.markdown(status_html, unsafe_allow_html=True)

    tab_file, tab_api = st.tabs(["📁 File import", "🔗 API sync"])

    with tab_file:
        settings_col, upload_col = st.columns([1, 2.1], gap="large")

        with settings_col:
            with st.container(border=True):
                st.markdown('<p class="ss-import-panel-title">Extraction mode</p>', unsafe_allow_html=True)
                mode_labels = {
                    "auto": "Auto (recommended)",
                    "classic": "Classic — fast, offline",
                    "vision": "AI Vision — receipts",
                }
                mode = st.selectbox(
                    "Mode",
                    ["auto", "classic", "vision"],
                    format_func=lambda m: mode_labels[m],
                    label_visibility="collapsed",
                    help="Auto picks text/OCR or vision based on file type and your API key.",
                )
                st.markdown(
                    f'<p class="ss-import-hint">{_import_mode_hints()[mode]}</p>',
                    unsafe_allow_html=True,
                )
                if mode == "vision" and not has_llm:
                    st.warning("Add an LLM API key under **Global Settings** to use AI Vision.")

            with st.container(border=True):
                st.markdown('<p class="ss-import-panel-title">Options</p>', unsafe_allow_html=True)
                force_extract = st.checkbox(
                    "Force new LLM extraction",
                    value=False,
                    help="Re-run vision even if this file was processed recently (1h cache).",
                )
                tpl = Path(__file__).resolve().parent.parent / "sample_data" / "expenses_template.csv"
                if tpl.exists():
                    st.download_button(
                        "Download CSV template",
                        tpl.read_bytes(),
                        file_name="expenses_template.csv",
                        mime="text/csv",
                        use_container_width=True,
                    )
                st.caption("Required: **amount**, **date**. Optional: category, item, merchant, notes.")

        with upload_col:
            with st.container(border=True):
                st.markdown('<p class="ss-import-panel-title">Upload files</p>', unsafe_allow_html=True)
                uploaded = st.file_uploader(
                    "Choose files",
                    type=["xlsx", "xls", "csv", "pdf", "png", "jpg", "jpeg", "webp"],
                    accept_multiple_files=True,
                    label_visibility="collapsed",
                    help="Bank export, receipt photos, or invoice PDFs — select multiple at once",
                )
                st.markdown(
                    """
                    <div class="ss-import-formats">
                        <span class="ss-import-format">CSV</span>
                        <span class="ss-import-format">Excel</span>
                        <span class="ss-import-format">PDF</span>
                        <span class="ss-import-format">PNG / JPG</span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                extract_disabled = not uploaded
                if st.button(
                    "Extract & preview",
                    type="primary",
                    use_container_width=True,
                    disabled=extract_disabled,
                ):
                    file_count = len(uploaded)
                    spinner_label = (
                        "Extracting (classic first, vision only if needed)…"
                        if file_count == 1
                        else f"Extracting {file_count} files (classic first, vision only if needed)…"
                    )
                    with st.spinner(spinner_label):
                        try:
                            if file_count == 1:
                                file = uploaded[0]
                                preview = get_client().import_preview(
                                    file.getvalue(),
                                    file.name,
                                    mode,
                                    force_refresh=force_extract,
                                )
                            else:
                                preview = get_client().import_preview_batch(
                                    [(f.getvalue(), f.name) for f in uploaded],
                                    mode,
                                    force_refresh=force_extract,
                                )
                            st.session_state.import_preview = preview
                        except ApiError as e:
                            show_error(e)
                            st.session_state.pop("import_preview", None)

            preview = st.session_state.get("import_preview")
            if preview:
                _render_import_preview(preview)

    with tab_api:
        with st.container(border=True):
            st.markdown(
                '<p class="ss-import-panel-title">Sync from REST API</p>',
                unsafe_allow_html=True,
            )
            st.markdown(
                '<p class="ss-import-hint">Point to a JSON endpoint that returns an array of '
                "transactions. Field names can be mapped below.</p>",
                unsafe_allow_html=True,
            )
            url = st.text_input("JSON API URL", placeholder="https://api.example.com/transactions")
            f1, f2 = st.columns(2)
            with f1:
                amount_field = st.text_input("Amount field", value="amount")
                date_field = st.text_input("Date field", value="date")
            with f2:
                category_field = st.text_input("Category field", value="category")
                item_field = st.text_input("Item field", value="item")
            if st.button("Sync from API", type="primary", use_container_width=True) and url:
                try:
                    r = get_client().import_api(
                        {
                            "url": url,
                            "headers": {},
                            "amount_field": amount_field,
                            "date_field": date_field,
                            "category_field": category_field,
                            "item_field": item_field,
                        }
                    )
                    invalidate_cache()
                    st.success(r.get("message"))
                    st.rerun()
                except ApiError as e:
                    show_error(e)


def render_global_settings() -> None:
    st.markdown('<p class="ss-greeting">Global Settings</p>', unsafe_allow_html=True)
    st.markdown(
        '<p class="ss-subgreeting">Country, currency, and LLM provider power the Deal Finder agent.</p>',
        unsafe_allow_html=True,
    )

    try:
        cfg = fetch_settings()
        countries = fetch_countries()
    except ApiError as e:
        show_error(e)
        return

    tab_locale, tab_llm, tab_budget = st.tabs(["🌍 Country & locale", "🤖 Deal agent (LLM)", "💰 Budget"])

    with tab_locale:
        codes = [c["code"] for c in countries]
        names = {c["code"]: f"{c['name']} ({c['currency']})" for c in countries}
        idx = codes.index(cfg["country_code"]) if cfg["country_code"] in codes else 0
        chosen = st.selectbox(
            "Country",
            codes,
            index=idx,
            format_func=lambda c: names.get(c, c),
        )
        st.write(f"**Locale:** {cfg['locale']} · **Currency:** {cfg['currency']}")

    with tab_llm:
        provider = st.selectbox(
            "LLM provider",
            ["gemini", "openai", "anthropic", "none"],
            index=["gemini", "openai", "anthropic", "none"].index(cfg.get("llm_provider", "gemini")),
            help="Gemini: use your Google AI Studio API key",
        )
        model = st.text_input(
            "Model (optional)",
            value=cfg.get("llm_model") or "",
            placeholder="gemini-3.5-flash",
            help="Default for Gemini: gemini-3.5-flash",
        )
        if cfg.get("has_api_key"):
            st.success(f"API key configured {cfg.get('api_key_preview', '')}")
        else:
            st.warning("No API key — Deal Finder uses localized fallback retailers.")
        new_key = st.text_input(
            "API key",
            type="password",
            placeholder="Paste Gemini / OpenAI / Anthropic key",
            help="Stored locally in your SQLite database. Never sent to the Streamlit server.",
        )
        st.caption(
            "Gemini: [Google AI Studio](https://aistudio.google.com/apikey) · "
            "Or set GOOGLE_API_KEY / OPENAI_API_KEY in backend `.env`"
        )

    with tab_budget:
        budget = st.number_input("Monthly budget", value=float(cfg["monthly_budget"]), min_value=0.0)
        income = st.number_input("Monthly income", value=float(cfg["monthly_income"]), min_value=0.0)

    if st.button("Save settings", type="primary", use_container_width=True):
        payload: dict = {
            "country_code": chosen,
            "monthly_budget": str(Decimal(str(budget)).quantize(Decimal("0.01"))),
            "monthly_income": str(Decimal(str(income)).quantize(Decimal("0.01"))),
            "llm_provider": provider,
            "llm_model": model or None,
        }
        if new_key.strip():
            payload["llm_api_key"] = new_key.strip()
        try:
            updated = get_client().update_settings(payload)
            invalidate_cache()
            st.session_state.currency_code = updated["currency"]
            st.success(f"Saved — deals will target {updated['country_name']} ({updated['currency']})")
            st.rerun()
        except ApiError as e:
            show_error(e)


def _advisor_kind_icon(kind: str) -> str:
    return {
        "warning": "⚠️",
        "save": "💰",
        "success": "✅",
        "tip": "💡",
        "review": "🔍",
    }.get(kind, "📌")


def _render_insight_card(insight: dict) -> None:
    kind = insight.get("kind", "tip")
    metric = ""
    if insight.get("metric_label") and insight.get("metric_value"):
        metric = (
            f'<span class="ss-insight-metric">{insight["metric_label"]}: '
            f'{insight["metric_value"]}</span>'
        )
    impact = insight.get("impact_amount")
    impact_html = ""
    if impact and float(impact) > 0 and kind in ("save", "warning", "review"):
        impact_html = f' · <span style="color:#2DD4BF;">~{fmt_money(impact)} impact</span>'
    st.markdown(
        f"""
        <div class="ss-insight-card kind-{kind}">
            <div class="ss-insight-title">{_advisor_kind_icon(kind)} {insight['title']}</div>
            <div class="ss-insight-detail">{insight['detail']}{impact_html}</div>
            {metric}
        </div>
        """,
        unsafe_allow_html=True,
    )
    cta = insight.get("cta_label")
    page = insight.get("cta_page")
    if cta and page:
        if st.button(cta, key=f"cta_{insight['id']}", use_container_width=True):
            st.session_state.page = page
            st.rerun()


def render_ai_advisor() -> None:
    period = st.session_state.period
    pcols = st.columns([3, 2])
    with pcols[0]:
        st.markdown('<p class="ss-greeting">AI Advisor</p>', unsafe_allow_html=True)
        st.markdown(
            '<p class="ss-subgreeting">Deep analysis of your spending patterns, trends, and savings opportunities.</p>',
            unsafe_allow_html=True,
        )
    with pcols[1]:
        period = st.selectbox(
            "Analyze period",
            ["week", "month", "year"],
            index=["week", "month", "year"].index(period),
            format_func=lambda x: x.capitalize(),
            key="advisor_period",
        )
        st.session_state.period = period

    try:
        report = fetch_advisor(period)
    except ApiError as e:
        show_error(e)
        return

    mode = report.get("analysis_mode", "computed")
    tx_count = report.get("data_points_analyzed", 0)
    mode_label = "LLM-enhanced narrative" if mode == "llm_enhanced" else "Computed from your transactions"
    st.caption(
        f"{mode_label} · {tx_count} transactions · "
        f"{report.get('start_date', '')} → {report.get('end_date', '')}"
    )

    score = report["health_score"]
    label = report["health_label"]
    score_color = "#4ADE80" if score >= 70 else "#F59E0B" if score >= 45 else "#F87171"

    hero_l, hero_r = st.columns([1, 3])
    with hero_l:
        st.markdown(
            f"""
            <div class="ss-score-ring" style="border-color:{score_color};">
                <div class="ss-score-num">{score}</div>
                <div class="ss-score-label">{label}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with hero_r:
        st.markdown(
            f"""
            <div class="ss-advisor-hero">
                <h3 style="margin:0;color:#F8FAFC;font-size:1.2rem;">{report['headline']}</h3>
                <p style="color:#8B949E;margin:0.6rem 0 0;line-height:1.5;">{report['summary']}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    deep = report.get("deep_analytics") or {}
    m1, m2, m3, m4 = st.columns(4)
    with m1:
        st.markdown(metric_card("SPENT", fmt_money(report["total_spent"])), unsafe_allow_html=True)
    with m2:
        avg_tx = deep.get("avg_transaction")
        sub = f"Median {fmt_money(deep.get('median_transaction', 0))}" if avg_tx else "Of income"
        st.markdown(
            metric_card(
                "AVG TRANSACTION",
                fmt_money(avg_tx) if avg_tx else f"{report['savings_rate_pct']}%",
                sub if avg_tx else "Savings rate",
            ),
            unsafe_allow_html=True,
        )
    with m3:
        burn = (deep.get("burn_rate") or {}) if deep else {}
        burn_val = burn.get("daily_avg_spend")
        st.markdown(
            metric_card(
                "DAILY BURN",
                fmt_money(burn_val) if burn_val else f"{report['budget_used_pct']:.0f}%",
                "Per day avg" if burn_val else "Budget used",
            ),
            unsafe_allow_html=True,
        )
    with m4:
        st.markdown(
            f"""
            <div class="ss-metric-card">
                <div class="ss-metric-label">POTENTIAL SAVINGS</div>
                <div class="ss-potential-save">{fmt_money(report['potential_monthly_savings'])}</div>
                <div class="ss-metric-sub">From quantified insights</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    tab_analysis, tab_insights, tab_wins = st.tabs(
        ["📊 Analysis", "📋 Insights", "⚡ Actions"]
    )

    with tab_analysis:
        ch1, ch2 = st.columns([1.35, 1])
        with ch1:
            st.markdown('<div class="ss-card"><div class="ss-card-title">Spending Over Time</div>', unsafe_allow_html=True)
            ts = report.get("time_series") or []
            chart_bar_time_series([{"label": p["label"], "total": p["total"]} for p in ts])
            st.markdown("</div>", unsafe_allow_html=True)
        with ch2:
            st.markdown('<div class="ss-card"><div class="ss-card-title">By Category</div>', unsafe_allow_html=True)
            cats = report.get("by_category") or []
            chart_donut_categories(cats)
            st.markdown("</div>", unsafe_allow_html=True)

        st.markdown('<div class="ss-card"><div class="ss-card-title">Category Trends vs Previous Period</div>', unsafe_allow_html=True)
        trends = deep.get("category_trends") or []
        if trends:
            trend_df = pd.DataFrame(trends)
            trend_df["current_total"] = trend_df["current_total"].astype(float)
            trend_df["previous_total"] = trend_df["previous_total"].astype(float)
            display = trend_df[
                ["category_name", "current_total", "previous_total", "change_pct", "current_share_pct"]
            ].rename(
                columns={
                    "category_name": "Category",
                    "current_total": "This period",
                    "previous_total": "Previous",
                    "change_pct": "Change %",
                    "current_share_pct": "Share %",
                }
            )
            st.dataframe(display, use_container_width=True, hide_index=True)
        else:
            st.caption("Not enough history for category trend comparison.")
        st.markdown("</div>", unsafe_allow_html=True)

        a1, a2 = st.columns(2)
        with a1:
            st.markdown('<div class="ss-card"><div class="ss-card-title">Top Merchants</div>', unsafe_allow_html=True)
            merchants = deep.get("top_merchants") or []
            if merchants:
                mdf = pd.DataFrame(merchants)
                mdf["total"] = mdf["total"].astype(float)
                st.dataframe(
                    mdf[["merchant", "total", "transaction_count", "share_pct"]].rename(
                        columns={
                            "merchant": "Merchant",
                            "total": "Spent",
                            "transaction_count": "Visits",
                            "share_pct": "Share %",
                        }
                    ),
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.caption("No merchant data — add merchant names when logging expenses.")
            st.markdown("</div>", unsafe_allow_html=True)
        with a2:
            st.markdown('<div class="ss-card"><div class="ss-card-title">Unusual Transactions</div>', unsafe_allow_html=True)
            outliers = deep.get("outliers") or []
            if outliers:
                odf = pd.DataFrame(outliers)
                odf["amount"] = odf["amount"].astype(float)
                st.dataframe(
                    odf[["spent_on", "amount", "merchant", "item_name", "vs_period_avg"]].rename(
                        columns={
                            "spent_on": "Date",
                            "amount": "Amount",
                            "merchant": "Merchant",
                            "item_name": "Item",
                            "vs_period_avg": "vs avg %",
                        }
                    ),
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.caption("No outlier transactions detected in this period.")
            st.markdown("</div>", unsafe_allow_html=True)

        if deep:
            pattern = deep.get("spending_pattern")
            burn = deep.get("burn_rate")
            if pattern or burn:
                st.markdown('<div class="ss-card"><div class="ss-card-title">Behavior & Forecast</div>', unsafe_allow_html=True)
                bc1, bc2, bc3, bc4 = st.columns(4)
                if pattern:
                    with bc1:
                        st.metric("Weekday spend", fmt_money(pattern.get("weekday_total", 0)))
                    with bc2:
                        st.metric("Weekend spend", fmt_money(pattern.get("weekend_total", 0)))
                    premium = pattern.get("weekend_premium_pct")
                    with bc3:
                        st.metric(
                            "Weekend premium",
                            f"+{premium:.0f}%" if premium is not None else "—",
                        )
                if burn:
                    with bc4:
                        runway = burn.get("budget_runway_days")
                        st.metric(
                            "Budget runway",
                            f"{runway} days" if runway is not None else "—",
                        )
                    proj = burn.get("projected_period_total")
                    if proj:
                        st.caption(
                            f"Projected period total: **{fmt_money(proj)}** "
                            f"({burn.get('days_elapsed', 0)} days elapsed, "
                            f"{burn.get('days_remaining', 0)} remaining)"
                        )
                st.markdown("</div>", unsafe_allow_html=True)

    with tab_insights:
        st.caption("Ranked by impact — each insight is computed from your actual transaction data.")
        for ins in report.get("insights", []):
            _render_insight_card(ins)

    with tab_wins:
        st.markdown('<div class="ss-card">', unsafe_allow_html=True)
        for i, win in enumerate(report.get("quick_wins", []), 1):
            st.markdown(f'<div class="ss-quick-win">{i}. {win}</div>', unsafe_allow_html=True)
        st.markdown("</div>", unsafe_allow_html=True)
        c1, c2 = st.columns(2)
        with c1:
            if st.button("Open Deal Finder", type="primary", use_container_width=True):
                st.session_state.page = "Deal Finder"
                st.rerun()
        with c2:
            if st.button("View Analytics", use_container_width=True):
                st.session_state.page = "Analytics"
                st.rerun()


def main() -> None:
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
    if "currency_code" not in st.session_state:
        sync_currency_from_settings()

    if not cached_health():
        st.error("API offline — start the backend on port 8000.")
        st.code("cd backend\n$env:PYTHONPATH = (Get-Location).Path\nuvicorn app.main:app --reload", language="powershell")
        st.stop()

    render_sidebar()
    page = st.session_state.page

    if page == "Dashboard":
        render_dashboard()
    elif page == "Transactions":
        render_transactions_page()
    elif page == "Analytics":
        render_analytics_page()
    elif page == "Deal Finder":
        render_deal_finder()
    elif page == "AI Advisor":
        render_ai_advisor()
    elif page == "Import Data":
        render_import_page()
    elif page == "Global Settings":
        render_global_settings()
    else:
        render_dashboard()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        show_error(e)
