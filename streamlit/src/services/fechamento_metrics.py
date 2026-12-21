"""Power BI closing measures and relationships reproduced in pandas."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

TAX_RATE = 0.11


@dataclass
class FilterContext:
    years: list[int]
    quarters: list[int]
    months: list[int]
    selected_dates: list[pd.Timestamp]


@dataclass
class FilteredModel:
    sales: pd.DataFrame
    products: pd.DataFrame
    other_costs: pd.DataFrame
    sales_for_chart: pd.DataFrame
    day_filtered: bool


def _as_dates(values: list[pd.Timestamp] | None) -> list[pd.Timestamp]:
    if not values:
        return []
    dates = []
    for value in values:
        parsed = pd.to_datetime(value, errors="coerce")
        if pd.notna(parsed):
            dates.append(pd.Timestamp(parsed).normalize())
    return dates


def apply_slicer(
    sales: pd.DataFrame,
    years: list[int] | None = None,
    quarters: list[int] | None = None,
    months: list[int] | None = None,
) -> pd.DataFrame:
    filtered = sales
    if years:
        filtered = filtered[filtered["ano_venda"].isin(years)]
    if quarters:
        filtered = filtered[filtered["trimestre"].isin(quarters)]
    if months:
        filtered = filtered[filtered["mes_venda"].isin(months)]
    return filtered.copy()


def apply_relationships(
    sales: pd.DataFrame,
    products: pd.DataFrame,
    other_costs: pd.DataFrame,
    filtered_sales: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    sale_ids = set(filtered_sales["id_venda"].astype(str))
    if products.empty:
        filtered_products = products.copy()
    else:
        filtered_products = products[products["id_venda"].astype(str).isin(sale_ids)].copy()

    selected_months = set(
        pd.to_numeric(filtered_sales["mes_venda"], errors="coerce").dropna().astype(int)
    )
    if other_costs.empty or not selected_months:
        filtered_costs = other_costs.iloc[0:0].copy()
    else:
        filtered_costs = other_costs[other_costs["mes"].isin(selected_months)].copy()
    return filtered_products, filtered_costs


def filter_model(
    sales: pd.DataFrame,
    products: pd.DataFrame,
    other_costs: pd.DataFrame,
    context: FilterContext,
) -> FilteredModel:
    sales_for_chart = apply_slicer(sales, context.years, context.quarters, context.months)
    selected_dates = _as_dates(context.selected_dates)
    day_filtered = bool(selected_dates)

    filtered_sales = sales_for_chart
    if day_filtered:
        filtered_sales = sales_for_chart[
            sales_for_chart["data_venda"].isin(selected_dates)
        ].copy()

    filtered_products, filtered_costs = apply_relationships(
        sales, products, other_costs, filtered_sales
    )
    return FilteredModel(
        sales=filtered_sales,
        products=filtered_products,
        other_costs=filtered_costs,
        sales_for_chart=sales_for_chart,
        day_filtered=day_filtered,
    )


def _sum(df: pd.DataFrame, column: str) -> float:
    if df.empty or column not in df.columns:
        return 0.0
    return float(pd.to_numeric(df[column], errors="coerce").fillna(0).sum())


def _divide(numerator: float, denominator: float) -> float | None:
    if denominator == 0:
        return None
    return numerator / denominator


def compute_measures(
    filtered: FilteredModel,
    all_sales: pd.DataFrame,
) -> dict[str, float | None]:
    sales = filtered.sales
    fat_bruto = _sum(sales, "receita_por_produto")
    total_cancel_reembolsos = _sum(sales, "cancelamentos_reembolsos") * (-1)
    repasse_meli = _sum(sales, "total_vendas")
    fat_bruto_nf = fat_bruto - total_cancel_reembolsos
    imposto_estimado = TAX_RATE * fat_bruto_nf
    fat_liquido = repasse_meli - imposto_estimado
    total_outros_custos = _sum(filtered.other_costs, "custo")
    total_custos_prod = _sum(filtered.products, "custo_producao")
    lucro_estatico = fat_liquido - total_custos_prod - total_outros_custos

    qtd_dias_selecionados = (
        int(sales["data_venda"].nunique()) if not sales.empty else 0
    )
    qtd_dias = int(all_sales["data_venda"].nunique()) if not all_sales.empty else 0
    day_ratio = _divide(qtd_dias_selecionados, qtd_dias) or 0.0
    lucro_dinamico = fat_liquido - total_custos_prod - (total_outros_custos * day_ratio)
    lucro = lucro_dinamico if filtered.day_filtered else lucro_estatico
    margem_lucro = _divide(lucro, fat_bruto_nf)

    if sales.empty:
        qtd_cancel_reembolsos = 0
        qtd_vendas = 0
    else:
        qtd_cancel_reembolsos = int((sales["cancelamentos_reembolsos"] != 0).sum())
        qtd_vendas = int((sales["total_vendas"] > 0).sum())

    pct_cancel_reembolsos = _divide(
        qtd_cancel_reembolsos, qtd_cancel_reembolsos + qtd_vendas
    )

    return {
        "fat_bruto": fat_bruto,
        "total_cancel_reembolsos": total_cancel_reembolsos,
        "repasse_meli": repasse_meli,
        "fat_bruto_nf": fat_bruto_nf,
        "imposto_estimado": imposto_estimado,
        "fat_liquido": fat_liquido,
        "total_outros_custos": total_outros_custos,
        "total_custos_prod": total_custos_prod,
        "lucro_estatico": lucro_estatico,
        "lucro_dinamico": lucro_dinamico,
        "lucro": lucro,
        "margem_lucro": margem_lucro,
        "qtd_cancel_reembolsos": qtd_cancel_reembolsos,
        "qtd_vendas": qtd_vendas,
        "qtd_dias_selecionados": qtd_dias_selecionados,
        "qtd_dias": qtd_dias,
        "pct_cancel_reembolsos": pct_cancel_reembolsos,
    }


def production_cost_matrix(products: pd.DataFrame) -> pd.DataFrame:
    if products.empty:
        return pd.DataFrame(columns=["Produto", "Custo total"])

    matrix = (
        products.groupby("categoria_produto", dropna=False, as_index=False)["custo_producao"]
        .sum()
        .rename(columns={"categoria_produto": "Produto", "custo_producao": "Custo total"})
        .sort_values("Custo total", ascending=False)
        .reset_index(drop=True)
    )
    total = pd.DataFrame(
        [{"Produto": "Total", "Custo total": float(matrix["Custo total"].sum())}]
    )
    return pd.concat([matrix, total], ignore_index=True)


def other_costs_table(other_costs: pd.DataFrame) -> pd.DataFrame:
    if other_costs.empty or "custo" not in other_costs.columns:
        return pd.DataFrame(columns=["Descrição", "Custo"])

    table = other_costs.copy()
    description_column = "descricao" if "descricao" in table.columns else table.columns[0]
    table["Descrição"] = table[description_column].fillna("").astype(str)
    table["Custo"] = pd.to_numeric(table["custo"], errors="coerce").fillna(0)
    columns = ["Descrição", "Custo"]
    if "mes" in table.columns and table["mes"].nunique(dropna=True) > 1:
        table["Mês"] = table["mes"]
        columns = ["Descrição", "Mês", "Custo"]

    table = table[columns].sort_values("Custo", ascending=False).reset_index(drop=True)
    total = {column: "" for column in columns}
    total["Descrição"] = "Total"
    total["Custo"] = float(table["Custo"].sum())
    return pd.concat([table, pd.DataFrame([total])], ignore_index=True)


def daily_sales_chart_data(sales: pd.DataFrame) -> pd.DataFrame:
    if sales.empty:
        return pd.DataFrame(
            columns=["data_venda", "ano_venda", "mes_venda", "dia_venda", "valor_vendido"]
        )

    grouped = (
        sales.groupby(["data_venda", "ano_venda", "mes_venda", "dia_venda"], as_index=False)[
            "total_vendas"
        ]
        .sum()
        .rename(columns={"total_vendas": "valor_vendido"})
        .sort_values("data_venda")
        .reset_index(drop=True)
    )
    return grouped
