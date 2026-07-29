from __future__ import annotations

import csv
import io
from dataclasses import dataclass

import pandas as pd
from pandas.errors import EmptyDataError, ParserError

from services.errors import OpsPilotError


ENCODINGS = ("utf-8-sig", "utf-8", "gb18030")


@dataclass
class ParsedCsv:
    dataframe: pd.DataFrame
    encoding: str
    size: int
    filename: str


def parse_csv_bytes(content: bytes, filename: str, max_size_mb: int, max_rows: int):
    if not filename:
        raise OpsPilotError("FILE_REQUIRED", "请选择要上传的 CSV 文件")
    if not filename.lower().endswith(".csv"):
        raise OpsPilotError("INVALID_FILE_TYPE", "仅支持 .csv 文件")
    if not content:
        raise OpsPilotError("EMPTY_FILE", "CSV 文件为空")
    if len(content) > max_size_mb * 1024 * 1024:
        raise OpsPilotError("FILE_TOO_LARGE", f"文件不能超过 {max_size_mb}MB", 413)

    decoded = None
    used_encoding = None
    for encoding in ENCODINGS:
        try:
            decoded = content.decode(encoding)
            used_encoding = encoding
            break
        except UnicodeDecodeError:
            continue
    if decoded is None:
        raise OpsPilotError("UNSUPPORTED_ENCODING", "无法识别文件编码，请使用 UTF-8 或 GB18030")

    try:
        raw_columns = [str(column).strip() for column in next(csv.reader(io.StringIO(decoded)))]
    except (StopIteration, csv.Error) as exc:
        raise OpsPilotError("INVALID_CSV_STRUCTURE", "CSV 结构无法解析，请检查分隔符和引号") from exc
    if not raw_columns or any(not column for column in raw_columns):
        raise OpsPilotError("INVALID_CSV_STRUCTURE", "CSV 包含空列名")
    duplicate_raw_columns = sorted({column for column in raw_columns if raw_columns.count(column) > 1})
    if duplicate_raw_columns:
        raise OpsPilotError(
            "DUPLICATE_COLUMNS",
            "CSV 包含重复列名",
            details={"columns": duplicate_raw_columns},
        )

    try:
        dataframe = pd.read_csv(io.StringIO(decoded), dtype=str, keep_default_na=False)
    except EmptyDataError as exc:
        raise OpsPilotError("EMPTY_FILE", "CSV 文件没有可读取的表头或数据") from exc
    except (ParserError, UnicodeError) as exc:
        raise OpsPilotError("INVALID_CSV_STRUCTURE", "CSV 结构无法解析，请检查分隔符和引号") from exc

    dataframe.columns = [str(column).strip() for column in dataframe.columns]
    if not len(dataframe.columns) or any(not column for column in dataframe.columns):
        raise OpsPilotError("INVALID_CSV_STRUCTURE", "CSV 包含空列名")
    if dataframe.columns.duplicated().any():
        duplicates = dataframe.columns[dataframe.columns.duplicated()].tolist()
        raise OpsPilotError(
            "DUPLICATE_COLUMNS", "CSV 包含重复列名", details={"columns": duplicates}
        )
    if dataframe.empty:
        raise OpsPilotError("EMPTY_FILE", "CSV 文件没有数据行")
    if len(dataframe) > max_rows:
        raise OpsPilotError(
            "ROW_LIMIT_EXCEEDED",
            f"CSV 最多支持 {max_rows:,} 行",
            413,
            {"rowCount": len(dataframe), "maxRows": max_rows},
        )
    return ParsedCsv(dataframe, used_encoding, len(content), filename)
