"""Closing analysis page.

Recreates the Power BI Overview Financeiro dashboard with gold-layer data.
"""

from components.fechamento_dashboard import render_fechamento_dashboard


def render() -> None:
    render_fechamento_dashboard()
