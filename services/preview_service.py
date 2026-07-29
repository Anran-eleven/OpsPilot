from __future__ import annotations

import math

import pandas as pd

from services.mapping_service import suggest_mapping


def _json_value(value):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    return str(value)


def _infer_type(series):
    values = series.astype(str).str.strip()
    non_empty = values[values.ne("")]
    if non_empty.empty:
        return "empty"
    numeric = pd.to_numeric(non_empty, errors="coerce").notna().mean()
    if numeric >= 0.8:
        return "number"
    dates = pd.to_datetime(non_empty, errors="coerce", format="mixed").notna().mean()
    if dates >= 0.8:
        return "date"
    return "text"


def build_preview(parsed):
    dataframe = parsed.dataframe
    columns = []
    for name in dataframe.columns:
        series = dataframe[name]
        samples = [value for value in series.astype(str).str.strip().unique() if value][:3]
        columns.append(
            {
                "name": name,
                "inferredType": _infer_type(series),
                "sampleValues": samples,
                "emptyCount": int(series.astype(str).str.strip().eq("").sum()),
                "uniqueCount": int(series.nunique(dropna=True)),
            }
        )
    preview_rows = [
        {column: _json_value(value) for column, value in row.items()}
        for row in dataframe.head(20).to_dict(orient="records")
    ]
    suggestions = suggest_mapping(dataframe.columns.tolist())
    missing_suggestions = [field for field in ("date", "orderId", "amount") if not suggestions[field]]
    warnings = []
    if missing_suggestions:
        warnings.append(
            {
                "code": "MAPPING_CONFIRMATION_REQUIRED",
                "message": "部分必需字段未自动匹配，请手动选择",
                "fields": missing_suggestions,
            }
        )
    return {
        "file": {
            "name": parsed.filename,
            "size": parsed.size,
            "encoding": parsed.encoding,
            "rowCount": len(dataframe),
            "columnCount": len(dataframe.columns),
        },
        "columns": columns,
        "previewRows": preview_rows,
        "mappingSuggestions": suggestions,
        "warnings": warnings,
    }

