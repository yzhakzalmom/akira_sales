"""Closing analysis dashboard that mirrors the Power BI overview page."""

from __future__ import annotations

import json

import altair as alt
import pandas as pd
import streamlit as st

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


@st.cache_data(show_spinner="Carregando dados de fechamento...")
def _cached_model() -> dict[str, pd.DataFrame]:
    return load_fechamento_model()


def _inject_styles() -> None:
    st.markdown(
        """
        <style>
        .akira-fechamento-header {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 1rem;
            background: #252423;
            color: #ffffff;
            border-radius: 8px;
            padding: 0.65rem 1rem;
            margin-bottom: 0.85rem;
        }
        .akira-fechamento-header img { height: 48px; width: auto; }
        .akira-fechamento-title {
            flex: 1;
            text-align: center;
            font-size: 1.55rem;
            font-weight: 650;
            margin: 0;
            color: #ffffff;
        }
        .akira-kpi-card {
            background: #ffffff;
            border: 1px solid #d0d0d0;
            border-radius: 8px;
            padding: 0.85rem 0.9rem 0.95rem;
            min-height: 112px;
            box-shadow: 0 1px 2px rgba(0,0,0,0.04);
        }
        .akira-kpi-title {
            font-size: 0.92rem;
            font-weight: 650;
            color: #252423;
            margin-bottom: 0.45rem;
        }
        .akira-kpi-value {
            font-size: 1.45rem;
            font-weight: 700;
            color: #12239E;
            line-height: 1.2;
        }
        .akira-kpi-sub {
            margin-top: 0.55rem;
            font-size: 0.82rem;
            color: #605e5c;
        }
        .akira-panel-title {
            font-size: 0.95rem;
            font-weight: 650;
            margin: 0 0 0.45rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _render_header() -> None:
    black_logo = json.dumps(_logo_src(BLACK_LOGO_FILE_NAME))
    white_logo = json.dumps(_logo_src(WHITE_LOGO_FILE_NAME))
    st.html(
        f"""
        <div class="akira-fechamento-header">
            <img id="akira-fechamento-logo" src={white_logo} alt="Akira">
            <p class="akira-fechamento-title">{FECHAMENTO_PAGE_HEADER}</p>
            <div style="width: 48px;"></div>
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


def _kpi_card(title: str, value: str, subtitle: str | None = None) -> None:
    subtitle_html = (
        f'<div class="akira-kpi-sub">{subtitle}</div>' if subtitle else ""
    )
    st.markdown(
        f"""
        <div class="akira-kpi-card">
            <div class="akira-kpi-title">{title}</div>
            <div class="akira-kpi-value">{value}</div>
            {subtitle_html}
        </div>
        """,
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

    st.caption(FECHAMENTO_SLICER_LABEL)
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


def _render_chart(chart_df: pd.DataFrame, selected_dates: list[pd.Timestamp]) -> None:
    st.markdown(
        f'<p class="akira-panel-title">{FECHAMENTO_CHART_TITLE}</p>',
        unsafe_allow_html=True,
    )
    if chart_df.empty:
        st.info("Sem vendas no período selecionado.")
        return

    plot_df = chart_df.copy()
    single_month = plot_df["mes_venda"].nunique() == 1 and plot_df["ano_venda"].nunique() == 1
    if single_month:
        plot_df["eixo"] = plot_df["dia_venda"].astype(int)
        x_field = alt.X("eixo:O", title=None, axis=alt.Axis(labelAngle=0))
    else:
        plot_df["eixo"] = plot_df["data_venda"].dt.strftime("%d/%m")
        x_field = alt.X("eixo:O", title=None, sort=None, axis=alt.Axis(labelAngle=-40))

    plot_df["data_venda"] = plot_df["data_venda"].dt.strftime("%Y-%m-%d")
    selected_iso = {
        pd.Timestamp(value).strftime("%Y-%m-%d") for value in selected_dates
    }
    plot_df["selecionado"] = plot_df["data_venda"].isin(selected_iso)

    click = alt.selection_point(name="day_click", fields=["data_venda"], empty=False)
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
            color=alt.condition(
                alt.datum.selecionado,
                alt.value("#12239E"),
                alt.value("#5B9BD5"),
            ),
            tooltip=[
                alt.Tooltip("data_venda:N", title="Data"),
                alt.Tooltip("valor_vendido:Q", title=FECHAMENTO_CHART_VALUE, format=",.2f"),
            ],
        )
        .add_params(click)
        .properties(height=320)
    )

    st.altair_chart(
        chart,
        width="stretch",
        on_select="rerun",
        selection_mode="day_click",
        key=CHART_KEY,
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
    display[FECHAMENTO_MATRIX_COST] = display["Custo total"].map(format_brl)
    display = display.rename(
        columns={"Produto": FECHAMENTO_MATRIX_PRODUCT, "Custo total": FECHAMENTO_MATRIX_COST}
    )
    st.dataframe(
        display[[FECHAMENTO_MATRIX_PRODUCT, FECHAMENTO_MATRIX_COST]],
        hide_index=True,
        width="stretch",
        height=250,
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
    if "Mês" in display.columns:
        display["Mês"] = display["Mês"].map(
            lambda value: MONTH_LABELS.get(int(value), "") if pd.notna(value) and value != "" else ""
        )
    st.dataframe(
        display,
        hide_index=True,
        width="stretch",
        height=280,
    )


def render_fechamento_dashboard() -> None:
    _inject_styles()
    _render_header()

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

    left, mid, mid_right, right = st.columns([1.05, 1.05, 1.05, 1.15])
    with left:
        _kpi_card(FECHAMENTO_KPI_FAT_BRUTO, format_brl(measures["fat_bruto"]))
        st.write("")
        _kpi_card(
            FECHAMENTO_KPI_CANCEL,
            format_int(measures["qtd_cancel_reembolsos"]),
            subtitle=f"{FECHAMENTO_KPI_CANCEL_VALOR}: {format_brl(measures['total_cancel_reembolsos'])}",
        )
        st.write("")
        _kpi_card(FECHAMENTO_KPI_FAT_BRUTO_NF, format_brl(measures["fat_bruto_nf"]))
        st.write("")
        _kpi_card(FECHAMENTO_KPI_IMPOSTO, format_brl(measures["imposto_estimado"]))
    with mid:
        _kpi_card(FECHAMENTO_KPI_REPASSE, format_brl(measures["repasse_meli"]))
        st.write("")
        _kpi_card(FECHAMENTO_KPI_LUCRO_BRUTO, format_brl(measures["lucro_bruto"]))
        st.write("")
        _kpi_card(FECHAMENTO_KPI_LUCRO_LIQUIDO, format_brl(measures["lucro_liquido"]))
    with mid_right:
        _kpi_card(FECHAMENTO_KPI_FAT_LIQUIDO, format_brl(measures["fat_liquido"]))
        st.write("")
        _kpi_card(FECHAMENTO_KPI_MARGEM, format_pct(measures["margem_lucro"]))
    with right:
        _render_matrix(filtered.products)
        st.write("")
        _render_other_costs(filtered.other_costs)

    st.write("")
    _render_chart(daily_sales_chart_data(filtered.sales_for_chart), selected_dates)
