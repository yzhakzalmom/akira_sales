"""Closing analysis dashboard that mirrors the Power BI overview page."""

from __future__ import annotations

import html
import json
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from services.fechamento_data import load_fechamento_model
from services.fechamento_metrics import (
    FilterContext,
    apply_slicer,
    compute_measures,
    daily_sales_chart_data,
    filter_model,
    other_costs_table,
    production_cost_matrix,
)
from utils.constants import *
from utils.helpers import get_asset_file_path, get_months, image_to_base64

MONTH_LABELS = {int(number): name.capitalize() for name, number in get_months().items()}
QUARTER_LABELS = {1: "T1", 2: "T2", 3: "T3", 4: "T4"}
DAY_SELECT_KEY = "fechamento_selected_dates"
CHART_KEY = "fechamento_daily_chart"
CHART_VIEW_KEY = "fechamento_chart_view"
CHART_VIEW_LAST_KEY = "fechamento_chart_view_last"
KPI_CARD_HEIGHT = 128
KPI_ROW_GAP = 12
KPI_TABLE_HEIGHT = KPI_CARD_HEIGHT * 2 + KPI_ROW_GAP
KPI_OTHER_COSTS_HEIGHT = KPI_TABLE_HEIGHT
KPI_CHART_HEIGHT = 240
TABLE_TOTAL_HEIGHT = 35
CHART_DAY_WIDTH = 40
CHART_SCROLL_MIN_WIDTH = 1400
PROD_TABLE_COLUMN_PARTS = (2, 3, 4)
PROD_TABLE_WIDTH_KEY = "fechamento_prod_table_width"
_PROD_WIDTH_COMPONENT = components.declare_component(
    "akira_prod_table_width",
    path=str(Path(__file__).with_name("prod_table_width")),
)


def _logo_src(file_name: str) -> str:
    logo_path = get_asset_file_path(ASSET_TYPE_ICONS, file_name)
    return "data:image/png;base64," + image_to_base64(logo_path)


def format_brl(value: float | None) -> str:
    if value is None or pd.isna(value):
        return "R$ 0,00"
    number = float(value)
    if abs(number) < 0.005:
        number = 0.0
    formatted = f"{number:,.2f}"
    return "R$ " + formatted.replace(",", "X").replace(".", ",").replace("X", ".")


def format_pct(value: float | None) -> str:
    if value is None or pd.isna(value):
        return "0,00%"
    formatted = f"{float(value) * 100:,.2f}"
    return formatted.replace(",", "X").replace(".", ",").replace("X", ".") + "%"


def format_int(value: float | None) -> str:
    if value is None or pd.isna(value):
        return "0"
    return f"{int(value):,}".replace(",", ".")


def _split_total_row(display: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series | None]:
    if display.empty or str(display.iloc[-1, 0]) != "Total":
        return display, None
    return display.iloc[:-1].reset_index(drop=True), display.iloc[-1]


def _split_width(total: int, parts: tuple[int, ...]) -> list[int]:
    weight = sum(parts)
    widths = [max(1, int(total * part / weight)) for part in parts]
    widths[-1] = max(1, total - sum(widths[:-1]))
    return widths


def _production_table_width() -> int | None:
    measured = _PROD_WIDTH_COMPONENT(
        default=None,
        key="fechamento_prod_table_width_measure",
    )
    if isinstance(measured, (int, float)) and measured >= 90:
        st.session_state[PROD_TABLE_WIDTH_KEY] = int(measured)
    stored = st.session_state.get(PROD_TABLE_WIDTH_KEY)
    if isinstance(stored, int) and stored >= 90:
        return stored
    return None


def _cost_table_column_config(
    columns: list[str],
    widths: list[int] | None = None,
) -> dict:
    if widths is None:
        widths = [1] * len(columns)
    return {
        column: st.column_config.TextColumn(column, width=width)
        for column, width in zip(columns, widths)
    }


def _render_pinned_total(
    total: pd.Series | None,
    columns: list[str],
    grid_template: str | None = None,
) -> None:
    if total is None:
        return
    cells = "".join(
        f'<div class="akira-table-total-cell">{html.escape(str(total[column]))}</div>'
        for column in columns
    )
    template = grid_template or f"repeat({len(columns)}, minmax(0, 1fr))"
    st.markdown(
        (
            f'<div class="akira-table-total" style="grid-template-columns: {template};">'
            f"{cells}</div>"
        ),
        unsafe_allow_html=True,
    )


def _render_cost_table(
    display: pd.DataFrame,
    columns: list[str],
    height: int,
    widths: list[int] | None = None,
    grid_template: str | None = None,
) -> None:
    body, total = _split_total_row(display)
    st.dataframe(
        body,
        hide_index=True,
        width="stretch",
        height=height - TABLE_TOTAL_HEIGHT,
        column_config=_cost_table_column_config(columns, widths),
    )
    _render_pinned_total(total, columns, grid_template)


@st.cache_data(show_spinner="Carregando dados de fechamento...")
def _cached_model() -> dict[str, pd.DataFrame]:
    return load_fechamento_model()


def _inject_styles() -> None:
    st.markdown(
        f"""
        <style>
        :root {{
            --akira-kpi-h: {KPI_CARD_HEIGHT}px;
            --akira-row-gap: {KPI_ROW_GAP}px;
            --akira-table-h: {KPI_TABLE_HEIGHT}px;
            --akira-chart-h: {KPI_CHART_HEIGHT}px;
            --akira-kpi-title: 1rem;
            --akira-kpi-value: 1.2rem;
            --akira-kpi-pair-label: 0.875rem;
            --akira-panel-title: 0.875rem;
            --akira-table-total-h: {TABLE_TOTAL_HEIGHT}px;
            --akira-font: "Segoe UI", sans-serif;
            --akira-font-semibold: "Segoe UI Semibold", "Segoe UI", sans-serif;
            --akira-font-bold: "Segoe UI Bold", "Segoe UI", sans-serif;
        }}
        .stApp,
        [data-testid="stAppViewContainer"],
        [data-testid="stMain"],
        [data-testid="stMain"] p,
        [data-testid="stMain"] span,
        [data-testid="stMain"] label,
        [data-testid="stMain"] button,
        [data-testid="stMain"] input,
        [data-testid="stDataFrame"],
        [data-testid="stVegaLiteChart"] {{
            font-family: var(--akira-font) !important;
        }}
        [data-testid="stMain"] .akira-fechamento-title,
        [data-testid="stMain"] .akira-kpi-title,
        [data-testid="stMain"] .akira-panel-title,
        [data-testid="stMain"] [data-testid="stWidgetLabel"] p {{
            font-family: var(--akira-font-semibold) !important;
            font-weight: 600 !important;
        }}
        [data-testid="stMain"] .akira-table-total {{
            font-family: var(--akira-font-bold) !important;
            font-weight: 700 !important;
        }}
        iframe[title="components.fechamento_dashboard.akira_prod_table_width"] {{
            display: none !important;
            height: 0 !important;
        }}
        [data-testid="stMainBlockContainer"] {{
            padding-top: 4.5rem !important;
            padding-bottom: 0.8rem !important;
            max-width: 100% !important;
        }}
        [data-testid="stMain"] [data-testid="stVerticalBlock"] {{
            gap: 0.35rem;
        }}
        [data-testid="stMain"] [data-testid="stHorizontalBlock"] [data-testid="stVerticalBlock"] {{
            gap: 0 !important;
        }}
        .akira-fechamento-header {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 1rem;
            background: #252423;
            color: #ffffff;
            border-radius: 8px;
            padding: 0.585rem 1rem;
            margin-bottom: 0.7rem;
        }}
        .akira-fechamento-header img {{ height: 43px; width: auto; }}
        .akira-fechamento-title {{
            flex: 1;
            text-align: center;
            font-family: var(--akira-font-semibold);
            font-size: 1.395rem;
            font-weight: 600;
            margin: 0;
            color: #ffffff;
        }}
        .akira-kpi-card {{
            background: #ffffff;
            border: 1px solid #d0d0d0;
            border-radius: 8px;
            padding: 0.55rem 0.8rem;
            height: var(--akira-kpi-h);
            min-height: var(--akira-kpi-h);
            box-sizing: border-box;
            box-shadow: 0 1px 2px rgba(0,0,0,0.04);
            display: flex;
            flex-direction: column;
            justify-content: space-evenly;
            overflow: visible;
            position: relative;
        }}
        .akira-kpi-card[data-tooltip]:hover::after {{
            content: attr(data-tooltip);
            position: absolute;
            left: 0.6rem;
            right: 0.6rem;
            bottom: calc(100% + 6px);
            z-index: 20;
            background: #252423;
            color: #ffffff;
            font-family: var(--akira-font);
            font-size: 0.78rem;
            font-weight: 400;
            line-height: 1.3;
            padding: 0.4rem 0.55rem;
            border-radius: 6px;
            box-shadow: 0 4px 12px rgba(0,0,0,0.18);
            white-space: pre-line;
        }}
        .akira-kpi-title {{
            font-family: var(--akira-font-semibold);
            font-size: var(--akira-kpi-title);
            font-weight: 600;
            color: #252423;
            margin-bottom: 0.08rem;
            min-height: 0;
            line-height: 1.15;
        }}
        .akira-kpi-value {{
            font-family: var(--akira-font);
            font-size: var(--akira-kpi-value);
            font-weight: 400;
            color: #12239E;
            line-height: 1.15;
        }}
        .akira-panel-title {{
            font-family: var(--akira-font-semibold);
            font-size: var(--akira-panel-title);
            font-weight: 600;
            line-height: 1.25;
            margin: 0 0 0.28rem;
            min-height: 1.25em;
        }}
        .akira-row-gap {{
            height: var(--akira-row-gap);
        }}
        .akira-section-gap {{
            height: 0.7rem;
        }}
        .akira-title-spacer {{
            height: var(--akira-title-block, calc(var(--akira-panel-title) * 1.25 + 0.28rem));
        }}
        div[data-testid="stElementContainer"]:has(.akira-panel-title),
        div[data-testid="stMarkdown"]:has(.akira-panel-title),
        div[data-testid="stMarkdown"]:has(.akira-panel-title) > div,
        div[data-testid="stMarkdownContainer"]:has(.akira-panel-title) {{
            height: auto !important;
            min-height: calc(var(--akira-panel-title) * 1.25 + 0.28rem) !important;
            margin: 0 !important;
            overflow: visible !important;
        }}
        div[data-testid="stElementContainer"]:has(.akira-kpi-card),
        div[data-testid="stMarkdown"]:has(.akira-kpi-card),
        div[data-testid="stMarkdown"]:has(.akira-kpi-card) > div,
        div[data-testid="stMarkdownContainer"]:has(.akira-kpi-card) {{
            height: var(--akira-kpi-h) !important;
            min-height: var(--akira-kpi-h) !important;
            margin: 0 !important;
            overflow: visible !important;
        }}
        div[data-testid="stElementContainer"]:has(.akira-row-gap),
        div[data-testid="stMarkdown"]:has(.akira-row-gap),
        div[data-testid="stMarkdown"]:has(.akira-row-gap) > div,
        div[data-testid="stMarkdownContainer"]:has(.akira-row-gap) {{
            height: var(--akira-row-gap) !important;
            min-height: var(--akira-row-gap) !important;
            margin: 0 !important;
            padding: 0 !important;
        }}
        div[data-testid="stElementContainer"]:has(.akira-section-gap),
        div[data-testid="stMarkdown"]:has(.akira-section-gap),
        div[data-testid="stMarkdown"]:has(.akira-section-gap) > div,
        div[data-testid="stMarkdownContainer"]:has(.akira-section-gap) {{
            height: 0.7rem !important;
            min-height: 0.7rem !important;
            margin: 0 !important;
            padding: 0 !important;
        }}
        div[data-testid="stElementContainer"]:has(.akira-title-spacer),
        div[data-testid="stMarkdown"]:has(.akira-title-spacer),
        div[data-testid="stMarkdown"]:has(.akira-title-spacer) > div,
        div[data-testid="stMarkdownContainer"]:has(.akira-title-spacer) {{
            height: var(--akira-title-block, calc(var(--akira-panel-title) * 1.25 + 0.28rem)) !important;
            min-height: var(--akira-title-block, calc(var(--akira-panel-title) * 1.25 + 0.28rem)) !important;
            margin: 0 !important;
            padding: 0 !important;
        }}
        .akira-kpi-pair {{
            display: flex;
            align-items: baseline;
            justify-content: space-between;
            gap: 0.5rem;
            margin-top: 0.08rem;
        }}
        .akira-kpi-pair-label {{
            font-family: var(--akira-font);
            font-size: var(--akira-kpi-pair-label);
            font-weight: 400;
            color: #6b6b6b;
            line-height: 1.15;
        }}
        .akira-kpi-pair .akira-kpi-value {{
            text-align: right;
        }}
        [data-testid="stMain"] [data-testid="stWidgetLabel"] p {{
            font-family: var(--akira-font-semibold) !important;
            font-size: 0.8rem !important;
            font-weight: 600 !important;
        }}
        [data-testid="stMain"] [data-testid="stMultiSelect"] {{
            margin-bottom: 0 !important;
        }}
        [data-testid="stMain"] [data-testid="stMultiSelect"] [data-baseweb="select"] > div {{
            min-height: 32px !important;
        }}
        [data-testid="stMain"] [data-testid="stMultiSelect"] [data-baseweb="tag"] {{
            height: 22px !important;
            font-size: 0.78rem !important;
            background-color: #12239E !important;
            color: #ffffff !important;
        }}
        [data-testid="stMain"] [data-testid="stMultiSelect"] [data-baseweb="tag"] span,
        [data-testid="stMain"] [data-testid="stMultiSelect"] [data-baseweb="tag"] svg {{
            color: #ffffff !important;
            fill: #ffffff !important;
        }}
        div[data-testid="stElementContainer"]:has([data-testid="stDataFrame"]):not(:has([aria-label="Close fullscreen"])),
        div[data-testid="stElementContainer"]:has([data-testid="stDataFrame"]):not(:has([aria-label="Close fullscreen"])) [data-testid="stDataFrame"],
        div[data-testid="stElementContainer"]:has([data-testid="stDataFrame"]):not(:has([aria-label="Close fullscreen"])) [data-testid="stDataFrameResizable"] {{
            height: calc(var(--akira-table-h) - var(--akira-table-total-h)) !important;
            min-height: calc(var(--akira-table-h) - var(--akira-table-total-h)) !important;
            margin: 0 !important;
        }}
        div[data-testid="stElementContainer"]:has([aria-label="Close fullscreen"]) [data-testid="stDataFrame"],
        div[data-testid="stElementContainer"]:has([aria-label="Close fullscreen"]) [data-testid="stDataFrameResizable"] {{
            height: calc(100vh - 6rem) !important;
            min-height: calc(100vh - 6rem) !important;
        }}
        .akira-table-total {{
            display: grid;
            align-items: center;
            height: var(--akira-table-total-h);
            min-height: var(--akira-table-total-h);
            box-sizing: border-box;
            padding: 0 0.55rem;
            background: #0e1117;
            color: #fafafa;
            border: 1px solid rgba(250, 250, 250, 0.2);
            border-radius: 8px;
            font-family: var(--akira-font-bold);
            font-size: 0.875rem;
            font-weight: 700;
        }}
        .akira-table-total-cell {{
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
            padding: 0 0.55rem;
        }}
        div[data-testid="stElementContainer"]:has(.akira-table-total),
        div[data-testid="stMarkdown"]:has(.akira-table-total),
        div[data-testid="stMarkdown"]:has(.akira-table-total) > div,
        div[data-testid="stMarkdownContainer"]:has(.akira-table-total) {{
            height: var(--akira-table-total-h) !important;
            min-height: var(--akira-table-total-h) !important;
            margin: 0 !important;
            overflow: visible !important;
        }}
        .akira-kpi-gap {{
            height: var(--akira-kpi-gap, 12px);
        }}
        div[data-testid="stElementContainer"]:has(.akira-kpi-gap),
        div[data-testid="stMarkdown"]:has(.akira-kpi-gap),
        div[data-testid="stMarkdown"]:has(.akira-kpi-gap) > div,
        div[data-testid="stMarkdownContainer"]:has(.akira-kpi-gap) {{
            height: var(--akira-kpi-gap, 12px) !important;
            min-height: var(--akira-kpi-gap, 12px) !important;
            margin: 0 !important;
            padding: 0 !important;
        }}
        .akira-chart-toolbar {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 0.75rem;
            min-height: 2rem;
        }}
        div[data-testid="stHorizontalBlock"]:has(.akira-chart-toolbar) {{
            align-items: center !important;
        }}
        div[data-testid="stElementContainer"]:has([data-testid="stSegmentedControl"]),
        div[data-testid="stElementContainer"]:has([data-testid="stButtonGroup"]) {{
            display: flex !important;
            justify-content: flex-end !important;
        }}
        html[data-akira-theme="dark"] [data-testid="stButtonGroup"] button[data-testid="stBaseButton-segmented_controlActive"],
        html:not([data-akira-theme="light"]) [data-testid="stButtonGroup"] button[data-testid="stBaseButton-segmented_controlActive"] {{
            background: #4f4f4f !important;
            background-color: #4f4f4f !important;
            color: #ffffff !important;
            border: 1px solid #ffffff !important;
            box-shadow: none !important;
        }}
        html[data-akira-theme="dark"] [data-testid="stButtonGroup"] button[data-testid="stBaseButton-segmented_controlActive"] p,
        html:not([data-akira-theme="light"]) [data-testid="stButtonGroup"] button[data-testid="stBaseButton-segmented_controlActive"] p {{
            color: #ffffff !important;
        }}
        html[data-akira-theme="light"] [data-testid="stButtonGroup"] button[data-testid="stBaseButton-segmented_controlActive"] {{
            background: #d0d0d0 !important;
            background-color: #d0d0d0 !important;
            color: #111111 !important;
            border: 1px solid #111111 !important;
            box-shadow: none !important;
        }}
        html[data-akira-theme="light"] [data-testid="stButtonGroup"] button[data-testid="stBaseButton-segmented_controlActive"] p {{
            color: #111111 !important;
        }}
        [data-testid="stVegaLiteChart"] {{
            height: auto !important;
            max-height: none !important;
            width: 100% !important;
            overflow-x: auto !important;
            overflow-y: hidden !important;
        }}
        body:not(:has(#akira-chart-wide)) [data-testid="stVegaLiteChart"] .chart-wrapper,
        body:not(:has(#akira-chart-wide)) [data-testid="stVegaLiteChart"] svg.marks {{
            height: var(--akira-chart-h) !important;
            max-height: var(--akira-chart-h) !important;
            width: 100% !important;
        }}
        body:has(#akira-chart-wide) [data-testid="stVegaLiteChart"] {{
            width: 100% !important;
        }}
        body:has(#akira-chart-wide) [data-testid="stVegaLiteChart"] .chart-wrapper,
        body:has(#akira-chart-wide) [data-testid="stVegaLiteChart"] svg.marks {{
            width: var(--akira-chart-native-w) !important;
            height: var(--akira-chart-native-h) !important;
            max-width: none !important;
            max-height: none !important;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def _sync_total_footer_theme() -> None:
    st.html(
        """
        <script>
        (() => {
            const apply = () => {
                const app = document.querySelector(".stApp");
                if (!app) return;
                const style = getComputedStyle(app);
                const match = style.backgroundColor.match(/[\\d.]+/g);
                if (match) {
                    const [red, green, blue] = match.slice(0, 3).map(Number);
                    const dark = (0.2126 * red) + (0.7152 * green) + (0.0722 * blue) < 140;
                    document.documentElement.setAttribute("data-akira-theme", dark ? "dark" : "light");
                }
                document.querySelectorAll(".akira-table-total").forEach((el) => {
                    el.style.background = style.backgroundColor;
                    el.style.color = style.color;
                });
            };
            apply();
            setTimeout(apply, 80);
            const app = document.querySelector(".stApp");
            if (app && !window.__akiraThemeObserver) {
                window.__akiraThemeObserver = new MutationObserver(apply);
                window.__akiraThemeObserver.observe(app, {
                    attributes: true,
                    attributeFilter: ["class", "style"],
                });
            }
        })();
        </script>
        """,
        unsafe_allow_javascript=True,
    )


def _align_kpis_to_tables() -> None:
    st.html(
        """
        <script>
        (() => {
            const apply = () => {
                const tables = [...document.querySelectorAll('[data-testid="stDataFrame"]')];
                const totals = [...document.querySelectorAll(".akira-table-total")];
                const columns = [...document.querySelectorAll('[data-testid="stHorizontalBlock"]')]
                    .map((block) => [...block.querySelectorAll(":scope > [data-testid='stColumn'], :scope > div")])
                    .find((cols) => cols.length === 3 && cols[0].querySelectorAll(".akira-kpi-card").length === 4);
                if (tables.length < 2 || totals.length < 2 || !columns) return;
                const title = [...document.querySelectorAll(".akira-panel-title")]
                    .find((el) => el.textContent.trim() === "Indicadores");
                const titleWrap = title && title.closest('[data-testid="stElementContainer"]');
                if (titleWrap) {
                    document.documentElement.style.setProperty(
                        "--akira-title-block",
                        titleWrap.getBoundingClientRect().height + "px"
                    );
                }
                const top = tables[0].getBoundingClientRect().top;
                const bottom = totals[1].getBoundingClientRect().bottom;
                columns.slice(0, 2).forEach((column) => {
                    const cards = [...column.querySelectorAll(".akira-kpi-card")];
                    const gaps = [...column.querySelectorAll(".akira-kpi-gap")];
                    if (cards.length !== 4 || gaps.length !== 3) return;
                    const cardsHeight = cards.reduce((sum, card) => sum + card.getBoundingClientRect().height, 0);
                    const gap = Math.max(8, (bottom - top - cardsHeight) / 3);
                    document.documentElement.style.setProperty("--akira-kpi-gap", gap + "px");
                });
            };
            apply();
            const observer = new MutationObserver(apply);
            observer.observe(document.body, { childList: true, subtree: true });
            setTimeout(apply, 80);
            setTimeout(apply, 250);
            setTimeout(apply, 800);
            setTimeout(apply, 1600);
            setTimeout(() => observer.disconnect(), 15000);
            window.addEventListener("resize", apply);
        })();
        </script>
        """,
        unsafe_allow_javascript=True,
    )


def _render_header() -> None:
    black_logo = json.dumps(_logo_src(BLACK_LOGO_FILE_NAME))
    white_logo = json.dumps(_logo_src(WHITE_LOGO_FILE_NAME))
    st.html(
        f"""
        <div class="akira-fechamento-header">
            <img id="akira-fechamento-logo" src={white_logo} alt="Akira">
            <p class="akira-fechamento-title">{FECHAMENTO_PAGE_HEADER}</p>
            <div style="width: 43px;"></div>
        </div>
        <script>
        (() => {{
            const blackSrc = {black_logo};
            const whiteSrc = {white_logo};
            const img = document.getElementById("akira-fechamento-logo");
            if (img) img.src = whiteSrc;
        }})();
        </script>
        """,
        unsafe_allow_javascript=True,
    )


def _tooltip_attr(description: str) -> str:
    return html.escape(description, quote=True).replace("\n", "&#10;")


def _pair_rows(details: list[tuple[str, str]]) -> str:
    return "".join(
        (
            '<div class="akira-kpi-pair">'
            f'<span class="akira-kpi-pair-label">{html.escape(label)}</span>'
            f'<span class="akira-kpi-value">{html.escape(value)}</span>'
            "</div>"
        )
        for label, value in details
    )


def _kpi_card(
    title: str,
    value: str,
    description: str,
    details: list[tuple[str, str]] | None = None,
) -> None:
    details_html = _pair_rows(details or [])
    value_html = (
        f'<div class="akira-kpi-value">{html.escape(value)}</div>' if value else ""
    )
    st.markdown(
        (
            f'<div class="akira-kpi-card" data-tooltip="{_tooltip_attr(description)}">'
            f'<div class="akira-kpi-title">{html.escape(title)}</div>'
            f"{value_html}{details_html}</div>"
        ),
        unsafe_allow_html=True,
    )


def _spacer(css_class: str) -> None:
    st.markdown(f'<div class="{css_class}"></div>', unsafe_allow_html=True)


def _kpi_pair_card(
    title: str,
    description: str,
    primary_label: str,
    primary_value: str,
    secondary_label: str,
    secondary_value: str,
) -> None:
    st.markdown(
        (
            f'<div class="akira-kpi-card akira-kpi-card-pair" data-tooltip="{_tooltip_attr(description)}">'
            f'<div class="akira-kpi-title">{html.escape(title)}</div>'
            f"{_pair_rows([(primary_label, primary_value), (secondary_label, secondary_value)])}</div>"
        ),
        unsafe_allow_html=True,
    )


def _available_filters(sales: pd.DataFrame) -> tuple[list[int], list[int], list[int]]:
    years = sorted(sales["ano_venda"].dropna().astype(int).unique().tolist())
    quarters = sorted(sales["trimestre"].dropna().astype(int).unique().tolist())
    months = sorted(sales["mes_venda"].dropna().astype(int).unique().tolist())
    return years, quarters, months


def _default_selection(sales: pd.DataFrame) -> tuple[list[int], list[int], list[int]]:
    latest = sales["data_venda"].max()
    year = int(latest.year)
    month = int(latest.month)
    quarter = int(latest.quarter)
    return [year], [quarter], [month]


def _render_slicer(sales: pd.DataFrame) -> FilterContext:
    years, _, _ = _available_filters(sales)
    default_years, default_quarters, default_months = _default_selection(sales)

    year_col, quarter_col, month_col = st.columns(3)
    with year_col:
        selected_years = st.multiselect(
            FECHAMENTO_YEAR_LABEL,
            options=years,
            default=default_years,
            key="fechamento_years",
        )

    year_scope = sales[sales["ano_venda"].isin(selected_years)] if selected_years else sales
    quarter_options = sorted(year_scope["trimestre"].dropna().astype(int).unique().tolist())
    with quarter_col:
        selected_quarters = st.multiselect(
            FECHAMENTO_QUARTER_LABEL,
            options=quarter_options,
            default=[q for q in default_quarters if q in quarter_options] or quarter_options,
            format_func=lambda value: QUARTER_LABELS.get(value, str(value)),
            key="fechamento_quarters",
        )

    quarter_scope = (
        year_scope[year_scope["trimestre"].isin(selected_quarters)]
        if selected_quarters
        else year_scope
    )
    month_options = sorted(quarter_scope["mes_venda"].dropna().astype(int).unique().tolist())
    with month_col:
        selected_months = st.multiselect(
            FECHAMENTO_MONTH_LABEL,
            options=month_options,
            default=[m for m in default_months if m in month_options] or month_options,
            format_func=lambda value: MONTH_LABELS.get(value, str(value)),
            key="fechamento_months",
        )

    selected_dates = st.session_state.get(DAY_SELECT_KEY, [])
    return FilterContext(
        years=selected_years,
        quarters=selected_quarters,
        months=selected_months,
        selected_dates=selected_dates,
    )


def _extract_selected_dates(event) -> list[pd.Timestamp]:
    if event is None:
        return []
    if isinstance(event, dict):
        selection = event.get("selection", event)
    else:
        selection = getattr(event, "selection", None) or {}
    payload = None
    if isinstance(selection, dict):
        payload = selection.get("day_click") or selection.get("points") or selection
    points = []
    if isinstance(payload, dict):
        points = payload.get("data_venda") or payload.get("points") or []
        if isinstance(points, dict):
            points = [points]
    elif isinstance(payload, list):
        points = payload

    dates = []
    for point in points:
        raw = point.get("data_venda") if isinstance(point, dict) else point
        parsed = pd.to_datetime(raw, errors="coerce")
        if pd.notna(parsed):
            dates.append(pd.Timestamp(parsed).normalize())
    return dates


def _sync_chart_selection() -> list[pd.Timestamp]:
    clicked_dates = _extract_selected_dates(st.session_state.get(CHART_KEY))
    if clicked_dates:
        st.session_state[DAY_SELECT_KEY] = clicked_dates
    return [
        pd.Timestamp(value).normalize()
        for value in st.session_state.get(DAY_SELECT_KEY, [])
    ]


def _lock_chart_view() -> None:
    current = st.session_state.get(CHART_VIEW_KEY)
    if current not in (
        FECHAMENTO_CHART_VIEW_GENERAL,
        FECHAMENTO_CHART_VIEW_DETAILED,
    ):
        st.session_state[CHART_VIEW_KEY] = st.session_state.get(
            CHART_VIEW_LAST_KEY,
            FECHAMENTO_CHART_VIEW_GENERAL,
        )


def _chart_view() -> str:
    if CHART_VIEW_KEY not in st.session_state:
        st.session_state[CHART_VIEW_KEY] = FECHAMENTO_CHART_VIEW_GENERAL
    title_col, control_col = st.columns([3, 1])
    with title_col:
        st.markdown(
            f'<div class="akira-chart-toolbar"><p class="akira-panel-title">{FECHAMENTO_CHART_TITLE}</p></div>',
            unsafe_allow_html=True,
        )
    with control_col:
        selected = st.segmented_control(
            "Visualização do gráfico",
            options=[
                FECHAMENTO_CHART_VIEW_GENERAL,
                FECHAMENTO_CHART_VIEW_DETAILED,
            ],
            key=CHART_VIEW_KEY,
            on_change=_lock_chart_view,
            label_visibility="collapsed",
            width="content",
        )
    if selected not in (
        FECHAMENTO_CHART_VIEW_GENERAL,
        FECHAMENTO_CHART_VIEW_DETAILED,
    ):
        selected = st.session_state.get(
            CHART_VIEW_LAST_KEY,
            FECHAMENTO_CHART_VIEW_GENERAL,
        )
    st.session_state[CHART_VIEW_LAST_KEY] = selected
    return selected


def _render_chart(chart_df: pd.DataFrame, selected_dates: list[pd.Timestamp]) -> None:
    chart_view = _chart_view()
    if chart_df.empty:
        st.info("Sem vendas no período selecionado.")
        return

    plot_df = chart_df.copy()
    plot_df["eixo"] = plot_df["data_venda"].dt.strftime("%d/%m/%y")
    n_days = len(plot_df)
    chart_width = n_days * CHART_DAY_WIDTH
    detailed = chart_view == FECHAMENTO_CHART_VIEW_DETAILED
    needs_scroll = detailed and chart_width > CHART_SCROLL_MIN_WIDTH
    x_field = alt.X(
        "eixo:O",
        title=None,
        sort=None,
        axis=alt.Axis(
            labelAngle=-90 if needs_scroll else -40,
            labelOverlap=False if needs_scroll else "parity",
            labelLimit=80,
        ),
    )

    plot_df["data_venda"] = plot_df["data_venda"].dt.strftime("%Y-%m-%d")
    plot_df["valor_vendido_brl"] = plot_df["valor_vendido"].map(format_brl)
    selected_iso = {
        pd.Timestamp(value).strftime("%Y-%m-%d") for value in selected_dates
    }
    plot_df["selecionado"] = plot_df["data_venda"].isin(selected_iso)

    click = alt.selection_point(name="day_click", fields=["data_venda"], empty=False)
    if selected_iso:
        bar_color = alt.condition(
            "datum.selecionado",
            alt.value("#12239E"),
            alt.value("#B5B5B5"),
        )
        bar_opacity = alt.condition(
            "datum.selecionado",
            alt.value(1),
            alt.value(0.45),
        )
    else:
        bar_color = alt.value("#12239E")
        bar_opacity = alt.value(1)
    chart = (
        alt.Chart(plot_df)
        .mark_bar()
        .encode(
            x=x_field,
            y=alt.Y(
                "valor_vendido:Q",
                title=None,
                axis=alt.Axis(format="~s"),
            ),
            color=bar_color,
            opacity=bar_opacity,
            tooltip=[
                alt.Tooltip("eixo:N", title="Data"),
                alt.Tooltip("valor_vendido_brl:N", title=FECHAMENTO_CHART_VALUE),
            ],
        )
        .add_params(click)
        .properties(height=KPI_CHART_HEIGHT)
        .configure_axis(labelFont="Segoe UI", titleFont="Segoe UI")
    )
    if needs_scroll:
        chart = chart.properties(
            width=alt.Step(CHART_DAY_WIDTH),
            autosize=alt.AutoSizeParams(type="pad", contains="padding"),
        )

    st.altair_chart(
        chart,
        width="content" if needs_scroll else "stretch",
        on_select="rerun",
        selection_mode="day_click",
        key=CHART_KEY,
    )
    if needs_scroll:
        fallback_w = n_days * CHART_DAY_WIDTH + 80
        fallback_h = KPI_CHART_HEIGHT + 90
        st.markdown(
            f"""
            <div id="akira-chart-wide" hidden></div>
            <style>
            :root {{
                --akira-chart-native-w: {fallback_w}px;
                --akira-chart-native-h: {fallback_h}px;
            }}
            </style>
            """,
            unsafe_allow_html=True,
        )
    st.html(
        """
        <script>
        (() => {
            const clearNode = (node) => {
                if (!node) return;
                node.style.removeProperty("width");
                node.style.removeProperty("height");
                node.style.removeProperty("max-width");
                node.style.removeProperty("max-height");
            };
            const apply = () => {
                const wide = document.getElementById("akira-chart-wide");
                document.querySelectorAll('[data-testid="stVegaLiteChart"]').forEach((el) => {
                    const svg = el.querySelector("svg.marks");
                    const wrap = el.querySelector(".chart-wrapper");
                    if (!wide || !svg) {
                        el.classList.remove("akira-chart-scroll");
                        clearNode(svg);
                        clearNode(wrap);
                        return;
                    }
                    const nativeW = parseFloat(svg.getAttribute("width") || "0");
                    const nativeH = parseFloat(svg.getAttribute("height") || "0");
                    if (!nativeW || !nativeH) return;
                    el.classList.add("akira-chart-scroll");
                    document.documentElement.style.setProperty("--akira-chart-native-w", nativeW + "px");
                    document.documentElement.style.setProperty("--akira-chart-native-h", nativeH + "px");
                    [svg, wrap].forEach((node) => {
                        if (!node) return;
                        node.style.setProperty("width", nativeW + "px", "important");
                        node.style.setProperty("height", nativeH + "px", "important");
                        node.style.setProperty("max-width", "none", "important");
                        node.style.setProperty("max-height", "none", "important");
                    });
                });
            };
            window.__akiraChartScroll = apply;
            apply();
            if (!window.__akiraChartScrollObserver) {
                window.__akiraChartScrollObserver = new MutationObserver(() => {
                    if (window.__akiraChartScroll) window.__akiraChartScroll();
                });
                window.__akiraChartScrollObserver.observe(document.body, {
                    childList: true,
                    subtree: true,
                    attributes: true,
                    attributeFilter: ["width", "height", "viewBox"],
                });
            }
            [80, 250, 800, 1600, 3000].forEach((ms) => setTimeout(apply, ms));
        })();
        </script>
        """,
        unsafe_allow_javascript=True,
    )


def _render_matrix(products: pd.DataFrame) -> None:
    st.markdown(
        f'<p class="akira-panel-title">{FECHAMENTO_MATRIX_TITLE}</p>',
        unsafe_allow_html=True,
    )
    matrix = production_cost_matrix(products)
    if matrix.empty:
        st.caption("Sem custos de produção no período.")
        return

    display = matrix.copy()
    display[FECHAMENTO_MATRIX_QTY] = display["Quantidade"].map(format_int)
    display[FECHAMENTO_MATRIX_COST] = display["Custo total"].map(format_brl)
    display = display.rename(
        columns={
            "Produto": FECHAMENTO_MATRIX_PRODUCT,
            "Quantidade": FECHAMENTO_MATRIX_QTY,
            "Custo total": FECHAMENTO_MATRIX_COST,
        }
    )
    display = display[
        [FECHAMENTO_MATRIX_PRODUCT, FECHAMENTO_MATRIX_QTY, FECHAMENTO_MATRIX_COST]
    ]
    table_width = _production_table_width()
    _render_cost_table(
        display,
        [FECHAMENTO_MATRIX_PRODUCT, FECHAMENTO_MATRIX_QTY, FECHAMENTO_MATRIX_COST],
        KPI_TABLE_HEIGHT,
        widths=(
            _split_width(table_width, PROD_TABLE_COLUMN_PARTS)
            if table_width
            else None
        ),
        grid_template="minmax(0, 2fr) minmax(0, 3fr) minmax(0, 4fr)",
    )


def _render_other_costs(other_costs: pd.DataFrame) -> None:
    st.markdown(
        f'<p class="akira-panel-title">{FECHAMENTO_OTHER_COSTS_TITLE}</p>',
        unsafe_allow_html=True,
    )
    table = other_costs_table(other_costs)
    if table.empty:
        st.caption(FECHAMENTO_OTHER_COSTS_EMPTY)
        return

    display = table.copy()
    display["Custo"] = display["Custo"].map(format_brl)
    _render_cost_table(display, ["Descrição", "Custo"], KPI_OTHER_COSTS_HEIGHT)


def render_fechamento_dashboard() -> None:
    _inject_styles()
    _render_header()
    _sync_total_footer_theme()

    try:
        model = _cached_model()
    except Exception as exc:
        st.error(f"{FECHAMENTO_LOAD_ERROR} ({exc})")
        return

    sales = model["sales"]
    products = model["products"]
    other_costs = model["other_costs"]
    if sales.empty:
        st.warning(FECHAMENTO_EMPTY_DATA)
        return

    context = _render_slicer(sales)
    selected_dates = _sync_chart_selection()
    scoped_sales = apply_slicer(sales, context.years, context.quarters, context.months)
    valid_dates = set(scoped_sales["data_venda"].tolist()) if not scoped_sales.empty else set()
    selected_dates = [value for value in selected_dates if value in valid_dates]
    st.session_state[DAY_SELECT_KEY] = selected_dates
    if selected_dates:
        info_col, button_col = st.columns([4, 1])
        labels = ", ".join(date.strftime("%d/%m/%Y") for date in selected_dates)
        info_col.caption(f"{FECHAMENTO_SELECTED_DAY}: {labels}")
        if button_col.button(FECHAMENTO_CLEAR_DAY_LABEL, key="fechamento_clear_day"):
            st.session_state[DAY_SELECT_KEY] = []
            st.session_state.pop(CHART_KEY, None)
            st.rerun()

    context.selected_dates = selected_dates
    filtered = filter_model(sales, products, other_costs, context)
    measures = compute_measures(filtered, sales)

    left, mid, right = st.columns(3)
    with left:
        st.markdown(
            f'<p class="akira-panel-title">{FECHAMENTO_KPI_SECTION_TITLE}</p>',
            unsafe_allow_html=True,
        )
        _kpi_card(
            FECHAMENTO_KPI_FAT_BRUTO,
            "",
            FECHAMENTO_KPI_DESC_FAT_BRUTO,
            details=[
                (FECHAMENTO_KPI_VALOR, format_brl(measures["fat_bruto"])),
                (FECHAMENTO_KPI_VENDAS, format_int(measures["qtd_vendas"])),
            ],
        )
        _spacer("akira-kpi-gap")
        _kpi_card(
            FECHAMENTO_KPI_CANCEL,
            "",
            FECHAMENTO_KPI_DESC_CANCEL,
            details=[
                (FECHAMENTO_KPI_CANCEL_QTD, format_int(measures["qtd_cancel_reembolsos"])),
                (FECHAMENTO_KPI_CANCEL_VALOR, format_brl(measures["total_cancel_reembolsos"])),
                (FECHAMENTO_KPI_CANCEL_PCT, format_pct(measures["pct_cancel_reembolsos"])),
            ],
        )
        _spacer("akira-kpi-gap")
        _kpi_card(
            FECHAMENTO_KPI_FAT_BRUTO_NF,
            format_brl(measures["fat_bruto_nf"]),
            FECHAMENTO_KPI_DESC_FAT_BRUTO_NF,
        )
        _spacer("akira-kpi-gap")
        _kpi_card(
            FECHAMENTO_KPI_IMPOSTO,
            format_brl(measures["imposto_estimado"]),
            FECHAMENTO_KPI_DESC_IMPOSTO,
        )
    with mid:
        _spacer("akira-title-spacer")
        _kpi_card(
            FECHAMENTO_KPI_REPASSE,
            format_brl(measures["repasse_meli"]),
            FECHAMENTO_KPI_DESC_REPASSE,
        )
        _spacer("akira-kpi-gap")
        _kpi_card(
            FECHAMENTO_KPI_FAT_LIQUIDO,
            format_brl(measures["fat_liquido"]),
            FECHAMENTO_KPI_DESC_FAT_LIQUIDO,
        )
        _spacer("akira-kpi-gap")
        _kpi_pair_card(
            FECHAMENTO_KPI_LUCRO,
            FECHAMENTO_KPI_DESC_LUCRO,
            FECHAMENTO_KPI_BRUTO,
            format_brl(measures["lucro_bruto"]),
            FECHAMENTO_KPI_LIQUIDO,
            format_brl(measures["lucro_liquido"]),
        )
        _spacer("akira-kpi-gap")
        _kpi_pair_card(
            FECHAMENTO_KPI_MARGEM,
            FECHAMENTO_KPI_DESC_MARGEM,
            FECHAMENTO_KPI_BRUTO,
            format_pct(measures["margem_lucro"]),
            FECHAMENTO_KPI_LIQUIDO,
            format_pct(measures["margem_lucro_liquido"]),
        )
    with right:
        _render_matrix(filtered.products)
        _spacer("akira-section-gap")
        _render_other_costs(filtered.other_costs)

    _spacer("akira-section-gap")
    _render_chart(
        daily_sales_chart_data(filtered.sales_for_chart),
        selected_dates,
    )
    _align_kpis_to_tables()
