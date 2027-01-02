from utils.helpers import get_months, get_years
from utils.constants import *
from datetime import datetime


def _default_closing_period() -> tuple[int, int]:
    """Return the previous calendar month, wrapping January back to December."""
    today = datetime.now()
    if today.month == 1:
        return 12, today.year - 1
    return today.month - 1, today.year


# key: unique id that must be different for each selectbox
def render_date_input(container, key: str, has_month: bool = True) -> tuple | str:

    # Create date input using columns
    month_col, year_col, _ = container.columns(DATE_INPUT_COLUMN_LAYOUT, gap=DATE_INPUT_COLUMN_GAP)
    default_month, default_year = _default_closing_period()

    # Render month input if parameter has_month is selected
    if has_month:
        # Render month column
        with month_col:
            # Render month selectbox
            months = get_months()
            month_names = list(months.keys())
            chosen_month = container.selectbox(
                DATE_INPUT_MONTH_LABEL,
                month_names,
                key=f'{MONTH_KEY_PREFIX}{key}',
                index=default_month - 1,
            )

    # Render year column
    with year_col:
        # Rendem year selectbox
        years_list = get_years()
        year_index = 0
        if has_month:
            year_labels = [str(year) for year in years_list]
            default_year_label = str(default_year)
            if default_year_label in year_labels:
                year_index = year_labels.index(default_year_label)
        chosen_year = container.selectbox(
            DATE_INPUT_YEAR_LABEL,
            years_list,
            key=f'{YEAR_KEY_PREFIX}{key}',
            index=year_index,
        )

    # Return month and year if has_month is selected
    if has_month:
        return months[chosen_month], chosen_year
    
    # Return only the year if has_month is not selected
    return chosen_year