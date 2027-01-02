from __future__ import annotations

import os
import pandas as pd
from io import BytesIO
from openpyxl import load_workbook
from .ADLSClient import ADLSClient
from utils.helpers import get_asset_file_path
from utils.constants import *

# Create ADLS connection object
adls_client = ADLSClient()

# Get env variables
ADLS_CONTAINER = os.getenv('ADLS_CONTAINER')

# ===== FROM ST_WEB =====
# Read text file from assets folder
def get_asset_text(text_file_name: str) -> str:
    
    # Find text path
    text_path = get_asset_file_path(ASSET_TYPE_TEXTS, f'{text_file_name}{TEXT_FILE_EXTENSION}')

    # Read sales uploader text
    with open(text_path, 'r', encoding='utf-8') as f:
        # Read file content into text variable
        text = f.read()

    # Return the text content
    return text

# Get the name of a folder's only file
def get_filename_from_folder(path:str) -> str:

    # # Return the first file name in the folder
    # for file_info in dbutils.fs.ls(path):
    #     return file_info.name
    pass

# Return df bytes by saving in memory without saving in disk
def get_df_bytes(df: pd.DataFrame) -> bytes:

    # Save df to buffer to get df bytes
    buffer = BytesIO()
    # Convert DataFrame to parquet format in memory
    df.to_parquet(buffer, index=False)
    # Get bytes from buffer
    df_bytes = buffer.getvalue()

    # Return the bytes
    return BytesIO(df_bytes)

# Convert openpyxl workbook to BytesIO object
def get_sheet_bytes(wb: openpyxl.workbook.workbook.Workbook) -> bytes:

    # Save sheet to buffer to get sheet bytes
    buffer = BytesIO()
    # Save workbook to buffer
    wb.save(buffer)
    # Get bytes from buffer
    sheet_bytes = buffer.getvalue()
    # After using the workbook, it is necessary to close it
    wb.close()

    # Return BytesIO object with sheet bytes
    return BytesIO(sheet_bytes)

# ===== FROM ST_WEB =====
# Read Excel sheet from ADLS layer and return as openpyxl workbook
def read_sheet(layer: str, year: str, month: str):

    # Construct the file path using layer, year, and month
    path = f'{layer}/{ADLS_CATEGORY_SALES}/{year}/{month}'

    # Read the Excel file from ADLS as bytes
    sheet_bytes = adls_client.read_folder(path)

    # Return the openpyxl workbook
    return load_workbook(sheet_bytes)

def _is_parquet_file(path) -> bool:
    if path.is_directory or not path.content_length:
        return False
    name = path.name.rsplit("/", 1)[-1]
    return name.endswith(TABULAR_STD_EXTENSION) and not name.startswith("_")


def _read_parquet_folder(folder_path: str) -> pd.DataFrame:
    files = [
        path
        for path in adls_client.fs_client.get_paths(path=folder_path)
        if _is_parquet_file(path)
    ]
    named_files = [
        path
        for path in files
        if not path.name.rsplit("/", 1)[-1].startswith("part-")
    ]
    chosen_files = named_files or files
    if not chosen_files:
        raise FileNotFoundError(f'{MSG_FILE_NOT_FOUND} {folder_path}')

    # Spark leaves part files beside the parquet saved by the app.
    # The named parquet is the complete dataset for that folder.
    if named_files:
        chosen_files = [max(named_files, key=lambda path: path.content_length)]

    frames = [
        pd.read_parquet(adls_client.read(path.name))
        for path in chosen_files
    ]
    if len(frames) == 1:
        return frames[0]
    return pd.concat(frames, ignore_index=True)


# ===== FROM ST_WEB =====
# Read tabular file from ADLS layer and return as DataFrame
def read_tabular(layer: str, category: str, year: str = None, month: str = None):

    # Construct the file path using layer, category, year, and month
    if year is None:
        path = f'{layer}/{category}'
    else:
        path_month = f'{layer}/{category}/{year}/{month}'
        path_monthless = f'{layer}/{category}/{year}'
        path = path_monthless if not month else path_month

    return _read_parquet_folder(path)