"""Power BI closing measures and relationships reproduced in pandas."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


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

    selected_periods = set()
    if not filtered_sales.empty:
        periods = filtered_sales[["ano_venda", "mes_venda"]].dropna()
        selected_periods = {
            (int(year), int(month))
            for year, month in zip(periods["ano_venda"], periods["mes_venda"])
        }
    if other_costs.empty or not selected_periods:
        filtered_costs = other_costs.iloc[0:0].copy()
    else:
        cost_years = pd.to_numeric(other_costs["ano"], errors="coerce")
        cost_months = pd.to_numeric(other_costs["mes"], errors="coerce")
        in_period = [
            pd.notna(year) and pd.notna(month) and (int(year), int(month)) in selected_periods
            for year, month in zip(cost_years, cost_months)
        ]
        filtered_costs = other_costs[in_period].copy()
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


def _fat_bruto_nf(sales: pd.DataFrame) -> float:
    fat_bruto = _sum(sales, "receita_por_produto")
    total_cancel_reembolsos = _sum(sales, "cancelamentos_reembolsos") * (-1)
    return fat_bruto - total_cancel_reembolsos


def _estimated_tax(sales: pd.DataFrame) -> float:
    required = {"ano_venda", "mes_venda", "aliquota_imposto"}
    if sales.empty or not required.issubset(sales.columns):
        return 0.0

    monthly_tax = 0.0
    grouped = sales.groupby(["ano_venda", "mes_venda"], dropna=False)
    for _, month_sales in grouped:
        aliquota = pd.to_numeric(
            month_sales["aliquota_imposto"], errors="coerce"
        ).fillna(0)
        rate = float(aliquota.iloc[0]) if not aliquota.empty else 0.0
        monthly_tax += _fat_bruto_nf(month_sales) * rate
    return monthly_tax


def _profit(
    fat_liquido: float,
    total_custos_prod: float,
    outros_custos: float,
    day_filtered: bool,
    day_ratio: float,
) -> float:
    lucro_estatico = fat_liquido - total_custos_prod - outros_custos
    lucro_dinamico = fat_liquido - total_custos_prod - (outros_custos * day_ratio)
    return lucro_dinamico if day_filtered else lucro_estatico


def _other_costs_for_net_profit(other_costs: pd.DataFrame) -> pd.DataFrame:
    if other_costs.empty:
        return other_costs.copy()
    if "incluir_no_lucro" not in other_costs.columns:
        return other_costs.copy()
    included = other_costs["incluir_no_lucro"].fillna(True).astype(bool)
    return other_costs[included].copy()


def compute_measures(
    filtered: FilteredModel,
    all_sales: pd.DataFrame,
) -> dict[str, float | None]:
    sales = filtered.sales
    fat_bruto = _sum(sales, "receita_por_produto")
    total_cancel_reembolsos = _sum(sales, "cancelamentos_reembolsos") * (-1)
    repasse_meli = _sum(sales, "total_vendas")
    fat_bruto_nf = _fat_bruto_nf(sales)
    imposto_estimado = _estimated_tax(sales)
    fat_liquido = repasse_meli - imposto_estimado
    total_outros_custos = _sum(filtered.other_costs, "custo")
    total_outros_custos_lucro = _sum(
        _other_costs_for_net_profit(filtered.other_costs), "custo"
    )
    total_custos_prod = _sum(filtered.products, "custo_producao")

    qtd_dias_selecionados = (
        int(sales["data_venda"].nunique()) if not sales.empty else 0
    )
    qtd_dias = int(all_sales["data_venda"].nunique()) if not all_sales.empty else 0
    day_ratio = _divide(qtd_dias_selecionados, qtd_dias) or 0.0
    lucro_bruto = _profit(
        fat_liquido,
        total_custos_prod,
        total_outros_custos_lucro,
        filtered.day_filtered,
        day_ratio,
    )
    lucro_liquido = _profit(
        fat_liquido,
        total_custos_prod,
        total_outros_custos,
        filtered.day_filtered,
        day_ratio,
    )
    lucro_estatico = fat_liquido - total_custos_prod - total_outros_custos
    lucro_dinamico = fat_liquido - total_custos_prod - (total_outros_custos * day_ratio)
    lucro = lucro_liquido
    margem_lucro = _divide(lucro_bruto, fat_bruto_nf)
    margem_lucro_liquido = _divide(lucro_liquido, fat_bruto_nf)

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
        "total_outros_custos_lucro": total_outros_custos_lucro,
        "total_custos_prod": total_custos_prod,
        "lucro_estatico": lucro_estatico,
        "lucro_dinamico": lucro_dinamico,
        "lucro": lucro,
        "lucro_bruto": lucro_bruto,
        "lucro_liquido": lucro_liquido,
        "margem_lucro": margem_lucro,
        "margem_lucro_liquido": margem_lucro_liquido,
        "qtd_cancel_reembolsos": qtd_cancel_reembolsos,
        "qtd_vendas": qtd_vendas,
        "qtd_dias_selecionados": qtd_dias_selecionados,
        "qtd_dias": qtd_dias,
        "pct_cancel_reembolsos": pct_cancel_reembolsos,
    }


def production_cost_matrix(products: pd.DataFrame) -> pd.DataFrame:
    columns = ["Produto", "Quantidade", "Custo total"]
    if products.empty:
        return pd.DataFrame(columns=columns)

    grouped = products.copy()
    if "unidades_vendidas" not in grouped.columns:
        grouped["unidades_vendidas"] = 0
    grouped["unidades_vendidas"] = pd.to_numeric(
        grouped["unidades_vendidas"], errors="coerce"
    ).fillna(0)
    grouped["custo_producao"] = pd.to_numeric(
        grouped["custo_producao"], errors="coerce"
    ).fillna(0)

    matrix = (
        grouped.groupby("categoria_produto", dropna=False, as_index=False)
        .agg(Quantidade=("unidades_vendidas", "sum"), **{"Custo total": ("custo_producao", "sum")})
        .rename(columns={"categoria_produto": "Produto"})
        .sort_values("Custo total", ascending=False)
        .reset_index(drop=True)
    )
    matrix["Quantidade"] = matrix["Quantidade"].round().astype(int)
    total = pd.DataFrame(
        [
            {
                "Produto": "Total",
                "Quantidade": int(matrix["Quantidade"].sum()),
                "Custo total": float(matrix["Custo total"].sum()),
            }
        ]
    )
    return pd.concat([matrix, total], ignore_index=True)[columns]


def other_costs_table(other_costs: pd.DataFrame) -> pd.DataFrame:
    if other_costs.empty or "custo" not in other_costs.columns:
        return pd.DataFrame(columns=["Descrição", "Custo"])

    table = other_costs.copy()
    description_column = "descricao" if "descricao" in table.columns else table.columns[0]
    table["Descrição"] = table[description_column].fillna("").astype(str)
    table["Custo"] = pd.to_numeric(table["custo"], errors="coerce").fillna(0)
    table = (
        table.groupby("Descrição", as_index=False, dropna=False)["Custo"]
        .sum()
        .sort_values("Custo", ascending=False)
        .reset_index(drop=True)
    )
    total = pd.DataFrame([{"Descrição": "Total", "Custo": float(table["Custo"].sum())}])
    return pd.concat([table, total], ignore_index=True)


def daily_sales_chart_data(sales: pd.DataFrame) -> pd.DataFrame:
    if sales.empty:
        return pd.DataFrame(
            columns=["data_venda", "ano_venda", "mes_venda", "dia_venda", "valor_vendido"]
        )

    grouped = (
        sales.groupby(["data_venda", "ano_venda", "mes_venda", "dia_venda"], as_index=False)[
            "receita_por_produto"
        ]
        .sum()
        .rename(columns={"receita_por_produto": "valor_vendido"})
        .sort_values("data_venda")
        .reset_index(drop=True)
    )
    return grouped
