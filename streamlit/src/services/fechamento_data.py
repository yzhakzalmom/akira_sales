"""Load and normalize gold-layer closing data for the dashboard."""

from __future__ import annotations

import re
from typing import Iterable

import pandas as pd

from services.read_data import adls_client, read_tabular
from utils.constants import (
    ADLS_CATEGORY_OTHER_COSTS,
    ADLS_CATEGORY_PRODUCTS_PER_SALE,
    ADLS_CATEGORY_SALES,
    ADLS_CATEGORY_TAXES,
    ADLS_LAYER_CONFIG,
    ADLS_LAYER_GOLD,
    TAXES_COL_NUM_MES,
    TAXES_COL_PCT,
    TAXES_COL_YEAR,
)
from utils.helpers import get_months

SALES_NUMERIC_COLS = [
    "unidades_vendidas",
    "receita_por_produto",
    "tarifas_impostos_venda",
    "receita_envio",
    "tarifa_envio",
    "custo_envio",
    "diff_custo_envio",
    "cancelamentos_reembolsos",
    "total_vendas",
    "preco_unitario_anuncio",
    "reclamacao_encerrada",
]
PRODUCTS_NUMERIC_COLS = ["unidades_vendidas", "custo_producao"]
OTHER_COSTS_NUMERIC_COLS = ["custo"]

_MONTH_NAME_TO_NUMBER = get_months()
_PARTITION_RE = re.compile(
    r"^(?:.+/)?(?P<year>\d{4})/(?P<month>\d{1,2})(?:/|$)"
)
_YEAR_RE = re.compile(r"^(?:.+/)?(?P<year>\d{4})(?:/|$)")


def parse_br_number(value) -> float:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return 0.0
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)

    text = str(value).strip()
    if text == "" or text.lower() in {"nan", "none", "<na>"}:
        return 0.0

    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".")
    elif "," in text:
        text = text.replace(",", ".")

    try:
        return float(text)
    except ValueError:
        return 0.0


def coerce_numeric_columns(df: pd.DataFrame, columns: Iterable[str]) -> pd.DataFrame:
    result = df.copy()
    for column in columns:
        if column in result.columns:
            result[column] = result[column].map(parse_br_number)
    return result


def parse_sale_datetime(value):
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return pd.NaT
    if isinstance(value, pd.Timestamp):
        return value.normalize()
    if hasattr(value, "year") and hasattr(value, "month") and hasattr(value, "day"):
        return pd.Timestamp(value).normalize()

    text = str(value).strip()
    if not text:
        return pd.NaT

    iso_parsed = pd.to_datetime(text, errors="coerce", dayfirst=False)
    if pd.notna(iso_parsed) and re.match(r"^\d{4}-\d{2}-\d{2}", text):
        return pd.Timestamp(iso_parsed).normalize()

    dayfirst_parsed = pd.to_datetime(text, errors="coerce", dayfirst=True)
    if pd.notna(dayfirst_parsed) and re.search(r"\d", text) and " de " not in text.lower():
        return pd.Timestamp(dayfirst_parsed).normalize()

    parts = re.split(r"\bde\b", text.lower())
    if len(parts) >= 3:
        day_text = re.sub(r"\D", "", parts[0])
        month_name = parts[1].strip()
        year_text = re.sub(r"\D", "", parts[2])[:4]
        month_number = _MONTH_NAME_TO_NUMBER.get(month_name)
        if day_text and month_number and len(year_text) == 4:
            parsed = pd.to_datetime(
                f"{int(day_text):02d}-{month_number}-{year_text}",
                format="%d-%m-%Y",
                errors="coerce",
            )
            if pd.notna(parsed):
                return pd.Timestamp(parsed).normalize()

    if pd.notna(dayfirst_parsed):
        return pd.Timestamp(dayfirst_parsed).normalize()
    return pd.NaT


def normalize_month_number(value) -> int | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        month = int(value)
        return month if 1 <= month <= 12 else None

    text = str(value).strip().lower()
    if not text:
        return None
    if text in _MONTH_NAME_TO_NUMBER:
        return int(_MONTH_NAME_TO_NUMBER[text])
    digits = re.sub(r"\D", "", text)
    if digits:
        month = int(digits)
        return month if 1 <= month <= 12 else None
    return None


def list_layer_paths(prefix: str) -> list[str]:
    try:
        return adls_client.list(prefix)
    except Exception as exc:
        message = str(exc).lower()
        if "not found" in message or "does not exist" in message or "notfound" in message:
            return []
        raise


def list_gold_partitions(category: str) -> list[tuple[str, str]]:
    prefix = f"{ADLS_LAYER_GOLD}/{category}"
    paths = list_layer_paths(prefix)

    partitions: set[tuple[str, str]] = set()
    for path in paths:
        relative = path[len(prefix) :].lstrip("/") if path.startswith(prefix) else path
        match = _PARTITION_RE.match(relative) or _PARTITION_RE.match(path)
        if not match:
            continue
        year = match.group("year")
        month = match.group("month").zfill(2)
        partitions.add((year, month))
    return sorted(partitions)


def list_config_years(category: str) -> list[str]:
    prefix = f"{ADLS_LAYER_CONFIG}/{category}"
    years: set[str] = set()
    for path in list_layer_paths(prefix):
        relative = path[len(prefix) :].lstrip("/") if path.startswith(prefix) else path
        match = _YEAR_RE.match(relative) or _YEAR_RE.match(path)
        if match:
            years.add(match.group("year"))
    return sorted(years)


def _read_partition(category: str, year: str, month: str) -> pd.DataFrame | None:
    try:
        return read_tabular(ADLS_LAYER_GOLD, category, year, month)
    except FileNotFoundError:
        return None


def _concat_partitions(category: str, partitions: list[tuple[str, str]]) -> pd.DataFrame:
    frames = []
    for year, month in partitions:
        frame = _read_partition(category, year, month)
        if frame is not None and not frame.empty:
            frames.append(frame)
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def prepare_sales(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df

    sales = coerce_numeric_columns(df, SALES_NUMERIC_COLS)
    sales["id_venda"] = sales["id_venda"].astype(str)
    sales["data_venda"] = sales["data_venda"].map(parse_sale_datetime)
    sales = sales[sales["data_venda"].notna()].copy()
    sales["ano_venda"] = sales["data_venda"].dt.year.astype(int)
    sales["mes_venda"] = sales["data_venda"].dt.month.astype(int)
    sales["trimestre"] = sales["data_venda"].dt.quarter.astype(int)
    sales["dia_venda"] = sales["data_venda"].dt.day.astype(int)
    sales["cancelamentos_reembolsos"] = sales["cancelamentos_reembolsos"].fillna(0)
    sales["total_vendas"] = sales["total_vendas"].fillna(0)
    sales["receita_por_produto"] = sales["receita_por_produto"].fillna(0)
    return sales.reset_index(drop=True)


def prepare_products(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(
            columns=["id_venda", "unidades_vendidas", "categoria_produto", "custo_producao"]
        )

    products = coerce_numeric_columns(df, PRODUCTS_NUMERIC_COLS)
    products["id_venda"] = products["id_venda"].astype(str)
    products["categoria_produto"] = products["categoria_produto"].astype(str)
    products["custo_producao"] = products["custo_producao"].fillna(0)
    return products.reset_index(drop=True)


def prepare_taxes(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=["ano", "mes", "aliquota_imposto"])

    taxes = df.copy()
    year_column = TAXES_COL_YEAR if TAXES_COL_YEAR in taxes.columns else "ano"
    month_column = TAXES_COL_NUM_MES if TAXES_COL_NUM_MES in taxes.columns else "num_mes"
    pct_column = TAXES_COL_PCT if TAXES_COL_PCT in taxes.columns else "Imposto (%)"

    prepared = pd.DataFrame(
        {
            "ano": pd.to_numeric(taxes[year_column], errors="coerce"),
            "mes": taxes[month_column].map(normalize_month_number),
            "aliquota_imposto": taxes[pct_column].map(parse_br_number) / 100.0,
        }
    )
    prepared = prepared.dropna(subset=["ano", "mes"]).copy()
    prepared["ano"] = prepared["ano"].astype(int)
    prepared["mes"] = prepared["mes"].astype(int)
    return prepared.drop_duplicates(["ano", "mes"], keep="last").reset_index(drop=True)


def attach_tax_rates(sales: pd.DataFrame, taxes: pd.DataFrame) -> pd.DataFrame:
    if sales.empty:
        result = sales.copy()
        result["aliquota_imposto"] = pd.Series(dtype=float)
        return result

    rated = sales.merge(
        taxes,
        left_on=["ano_venda", "mes_venda"],
        right_on=["ano", "mes"],
        how="left",
    )
    rated["aliquota_imposto"] = rated["aliquota_imposto"].fillna(0.0)
    return rated.drop(columns=["ano", "mes"], errors="ignore").reset_index(drop=True)


def load_taxes() -> pd.DataFrame:
    frames = []
    for year in list_config_years(ADLS_CATEGORY_TAXES):
        try:
            frame = read_tabular(ADLS_LAYER_CONFIG, ADLS_CATEGORY_TAXES, year, None)
        except FileNotFoundError:
            continue
        if frame is not None and not frame.empty:
            frames.append(frame)
    if not frames:
        return prepare_taxes(pd.DataFrame())
    return prepare_taxes(pd.concat(frames, ignore_index=True))


def _incluir_no_lucro(value) -> bool:
    # Months before the flag existed have no column or empty values.
    # Those costs stay in both profits, as if the flag were True.
    if value is False:
        return False
    if value is True or value is None or (isinstance(value, float) and pd.isna(value)):
        return True
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return bool(value)
    return str(value).strip().lower() not in {"false", "0", "nao", "não", "no"}


def prepare_other_costs(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=["descricao", "custo", "mes", "ano", "incluir_no_lucro"])

    costs = df.copy()
    costs.columns = [str(column).strip().lower() for column in costs.columns]
    rename_map = {
        "descrição": "descricao",
        "mês": "mes",
        "incluir no lucro": "incluir_no_lucro",
    }
    costs = costs.rename(columns=rename_map)
    costs = coerce_numeric_columns(costs, OTHER_COSTS_NUMERIC_COLS)
    costs["mes"] = costs["mes"].map(normalize_month_number)
    if "ano" in costs.columns:
        costs["ano"] = pd.to_numeric(costs["ano"], errors="coerce")
    costs["custo"] = costs["custo"].fillna(0)
    if "incluir_no_lucro" in costs.columns:
        costs["incluir_no_lucro"] = costs["incluir_no_lucro"].map(_incluir_no_lucro)
    else:
        costs["incluir_no_lucro"] = True
    return costs.reset_index(drop=True)


def load_fechamento_model() -> dict[str, pd.DataFrame]:
    sales_partitions = list_gold_partitions(ADLS_CATEGORY_SALES)
    products_partitions = list_gold_partitions(ADLS_CATEGORY_PRODUCTS_PER_SALE)
    costs_partitions = list_gold_partitions(ADLS_CATEGORY_OTHER_COSTS)

    sales = prepare_sales(_concat_partitions(ADLS_CATEGORY_SALES, sales_partitions))
    taxes = load_taxes()
    sales = attach_tax_rates(sales, taxes)
    products = prepare_products(
        _concat_partitions(ADLS_CATEGORY_PRODUCTS_PER_SALE, products_partitions)
    )
    other_costs = prepare_other_costs(
        _concat_partitions(ADLS_CATEGORY_OTHER_COSTS, costs_partitions)
    )
    return {
        "sales": sales,
        "products": products,
        "other_costs": other_costs,
        "taxes": taxes,
    }
