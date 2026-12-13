"""Build the public data payload for nazarenolecis.com.

The payload is intentionally compact: every Banca d'Italia time series is stored
once with a small point schema, plus curated latest snapshots for public use.
"""

from pathlib import Path

import pandas as pd

from config import PROCESSED_DIR
from io_utils import utc_now_string, write_json
from normalization_utils import normalize_column_name, parse_date_like, parse_italian_number, read_csv_if_exists


PUBLIC_DIR = PROCESSED_DIR / "public"
PUBLIC_PAYLOAD_FILE = PUBLIC_DIR / "debito-pubblico.json"

TOTAL_DEBT_CODE = "FPI_FP.M.IT.S13.MGD.SBI3.101.112.FAV.EUR.EDP"
DEBT_TO_GDP_CODE = "FPI_FP.A.IT.S13.MGD.888.101.112.FAV.PGDP.EDP"

AVERAGE_LIFE_CODE = "FPI_FP.M.IT.S13.MGD10.SBI3.101.112.FAV.AA.EDP"
EU_LOANS_CODE = "FPI_FP.M.IT.S1311.F42.S212.101.112.FAV.EUR.EDP"
STRUCTURE = "debt_by_original_maturity_currency_residency"

DATASET_FILES = {
    "debt_by_instrument": "debt_by_instrument.csv",
    "debt_by_holder": "debt_by_holder.csv",
    "debt_by_subsector": "debt_by_subsector.csv",
    "debt_deposits_and_liquid_assets": "debt_deposits_and_liquid_assets.csv",
    "debt_by_residual_maturity": "debt_by_residual_maturity.csv",
    "debt_by_original_maturity_currency_residency": "debt_by_original_maturity_currency_residency.csv",
    "central_government_debt_by_original_maturity_currency_residency": "central_government_debt_by_original_maturity_currency_residency.csv",
    "public_sector_borrowing_requirement_by_instrument": "public_sector_borrowing_requirement_by_instrument.csv",
    "debt_fiscal_indicators": "debt_fiscal_indicators.csv",
}

SECTION_LABELS = {
    "debt_by_instrument": "Debito per strumenti",
    "debt_by_holder": "Debito per detentori",
    "debt_by_subsector": "Debito per sottosettori",
    "debt_deposits_and_liquid_assets": "Debito, depositi e liquidita",
    "debt_by_residual_maturity": "Debito per vita residua",
    "debt_by_original_maturity_currency_residency": "Scadenza originaria, valuta e residenza",
    "central_government_debt_by_original_maturity_currency_residency": "Amministrazioni centrali",
    "public_sector_borrowing_requirement_by_instrument": "Fabbisogno per strumenti",
    "debt_fiscal_indicators": "Indicatori in percentuale del PIL",
}

COMPOSITION_CODES = {
    "debt_by_instrument": [
        "FPI_FP.M.IT.S13.F2.SBI3.101.112.FAV.EUR.EDP",
        EU_LOANS_CODE,  # F2 comprende già la raccolta postale F2PO.
        "FPI_FP.M.IT.S13.F31.SBI3.101.112.FAV.EUR.EDP",
        "FPI_FP.M.IT.S13.F32.SBI3.101.112.FAV.EUR.EDP",
        "FPI_FP.M.IT.S13.F4.SBI2.101.112.FAV.EUR.EDP",
        "FPI_FP.M.IT.S13.F4.SBI51.101.112.FAV.EUR.EDP",
    ],
    "debt_by_holder": [
        "FPI_FP.M.IT.S13.MGD.S121.101.112.FAV.EUR.EDP",
        "FPI_FP.M.IT.S13.MGD.S12BI1.101.112.FAV.EUR.EDP",
        "FPI_FP.M.IT.S13.MGD.S12BI2.101.112.FAV.EUR.EDP",
        "FPI_FP.M.IT.S13.MGD.S2.101.112.FAV.EUR.EDP",
        "FPI_FP.M.IT.S13.MGD.SBI1.101.112.FAV.EUR.EDP",
    ],
    "debt_by_residual_maturity": [
        "FPI_FP.M.IT.S13.MGD05.SBI3.101.112.FAV.EUR.EDP",
        "FPI_FP.M.IT.S13.MGD06.SBI3.101.112.FAV.EUR.EDP",
        "FPI_FP.M.IT.S13.MGD07.SBI3.101.112.FAV.EUR.EDP",
    ],
    "debt_by_subsector": [
        "FPI_FP.M.IT.S1311.MGD.SBI3.101.112.FAV.EUR.EDP",
        "FPI_FP.M.IT.S1313.MGD.SBI3.101.112.FAV.EUR.EDP",
        "FPI_FP.M.IT.S1314.MGD.SBI3.101.112.FAV.EUR.EDP",
    ],
}

EXTRA_COMPOSITIONS = {
    "debt_by_original_term": ("Scadenza originaria", [
        ("MGD14.SBI3", "Fino a 1 anno"), ("MGD01.SBI3", "Oltre 1 anno"),
    ]),
    "debt_by_currency": ("Valuta del debito", [
        ("MGD11.SBI3", "Euro"), ("MGD04.SBI3", "Altre valute"),
    ]),
    "debt_by_residency": ("Residenza dei creditori", [
        ("MGD.SBI122", "Residenti"), ("MGD.S2", "Non residenti"),
    ]),
}
COMPOSITION_LABELS = {
    EU_LOANS_CODE: "Prestiti delle istituzioni europee",
    "FPI_FP.M.IT.S1311.MGD.SBI3.101.112.FAV.EUR.EDP": "Amministrazioni centrali",
    "FPI_FP.M.IT.S1313.MGD.SBI3.101.112.FAV.EUR.EDP": "Amministrazioni locali",
    "FPI_FP.M.IT.S1314.MGD.SBI3.101.112.FAV.EUR.EDP": "Enti di previdenza e assistenza",
    "FPI_FP.M.IT.S13.F4.SBI2.101.112.FAV.EUR.EDP": "Altre passività",
    "FPI_FP.M.IT.S13.F4.SBI51.101.112.FAV.EUR.EDP": "Prestiti di banche e fondi monetari",
    "FPI_FP.M.IT.S13.MGD.S12BI1.101.112.FAV.EUR.EDP": "Altre istituzioni finanziarie monetarie",
}
for key, (title, items) in EXTRA_COMPOSITIONS.items():
    COMPOSITION_CODES[key] = []
    for part, label in items:
        code = f"FPI_FP.M.IT.S13.{part}.101.112.FAV.EUR.EDP"
        COMPOSITION_CODES[key].append(code)
        COMPOSITION_LABELS[code] = label


FOCUS_CODES = {
    "debt_deposits_and_liquid_assets": [
        TOTAL_DEBT_CODE,
        "FPI_FP.M.IT.S13.MGD03.SBI3.101.112.FAV.EUR.EDP",
    ],
    "debt_by_original_maturity_currency_residency": [
        "FPI_FP.M.IT.S13.MGD01.SBI3.101.112.FAV.EUR.EDP",
        "FPI_FP.M.IT.S13.MGD14.SBI3.101.112.FAV.EUR.EDP",
        "FPI_FP.M.IT.S13.MGD11.SBI3.101.112.FAV.EUR.EDP",
        "FPI_FP.M.IT.S13.MGD04.SBI3.101.112.FAV.EUR.EDP",
        "FPI_FP.M.IT.S13.MGD12.SBI3.101.112.FAV.EUR.EDP",
        "FPI_FP.M.IT.S13.MGD13.SBI3.101.112.FAV.EUR.EDP",
    ],
    "central_government_debt_by_original_maturity_currency_residency": [
        "FPI_FP.M.IT.S1311.MGD.SBI3.101.112.FAV.EUR.EDP",
        "FPI_FP.M.IT.S1311.MGD01.SBI4.101.112.FAV.EUR.EDP",
        "FPI_FP.M.IT.S1311.MGD04.SBI4.101.112.FAV.EUR.EDP",
        "FPI_FP.M.IT.S1311.MGD11.SBI4.101.112.FAV.EUR.EDP",
        "FPI_FP.M.IT.S1311.MGD12.SBI4.101.112.FAV.EUR.EDP",
        "FPI_FP.M.IT.S1311.MGD13.SBI4.101.112.FAV.EUR.EDP",
        "FPI_FP.M.IT.S1311.MGD14.SBI4.101.112.FAV.EUR.EDP",
    ],
}

SOURCE_COLUMNS = {
    "source_institution",
    "source_database",
    "source_publication_code",
    "source_publication_name",
    "source_table_code",
    "source_table_name",
    "source_file_kind",
    "source_zip_member",
    "source_url",
    "downloaded_at_utc",
    "source_encoding",
    "source_delimiter",
    "source_header_row",
    "standard_source",
    "standard_table_code",
    "standard_table_name",
    "standard_unit",
    "standard_date_source_column",
    "standard_value_source_column",
    "date",
    "value_mln_eur",
}


def fix_text(value):
    """Repair frequent mojibake from official CSV exports when possible."""
    text = "" if value is None else str(value)
    if any(marker in text for marker in ["Ã", "â", "Â"]):
        try:
            return text.encode("latin1").decode("utf-8")
        except UnicodeError:
            return text
    return text


def compact_label(value):
    """Shorten repetitive official labels for chart legends."""
    text = fix_text(value)
    prefixes = [
        "Amministrazioni pubbliche: ",
        "Amministrazioni Centrali: ",
        "Amministrazioni centrali: ",
    ]
    for prefix in prefixes:
        if text.startswith(prefix):
            text = text[len(prefix):]
    replacements = {
        "debito lordo": "Debito lordo",
        "titoli a medio e a lungo termine": "Titoli medio-lungo termine",
        "titoli a breve termine": "Titoli breve termine",
        "monete e depositi passivi in valuta nazionale": "Monete e depositi",
        "prestiti di banche e fondi monetari": "Prestiti banche e fondi monetari",
        "altre passivita": "Altre passivita",
        "altre passività": "Altre passivita",
        "debito lordo detenuto da ": "",
        "Debito lordo detenuto da ": "",
        "debito lordo con vita residua ": "",
        "Debito lordo con vita residua ": "",
        "altre istituzioni finanziarie monetarie": "Istituzioni finanziarie monetarie",
        "Altre istituzioni finanziarie monetarie": "Istituzioni finanziarie monetarie",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    text = text.strip(" -")
    if text:
        return text[0].upper() + text[1:]
    return text


def final_path(file_name):
    return PROCESSED_DIR / "final" / file_name


def legend_file():
    files = sorted((PROCESSED_DIR / "bankitalia" / "metadata" / "legend").glob("*.csv"))
    return files[0] if files else PROCESSED_DIR / "bankitalia" / "fpi_all_metadata.csv"


def load_legend_labels():
    legend = read_csv_if_exists(legend_file())
    if legend.empty or "Codice" not in legend.columns or "Descrizione" not in legend.columns:
        return {}, {}
    labels = {}
    official_by_column = {}
    for _, row in legend.iterrows():
        code = str(row.get("Codice", ""))
        description = str(row.get("Descrizione", ""))
        if code.startswith("FPI_FP."):
            label = fix_text(description)
            normalized = normalize_column_name(code)
            labels[code] = label
            labels[normalized] = label
            official_by_column[normalized] = code
    return labels, official_by_column


def series_columns(df):
    return [
        column
        for column in df.columns
        if (str(column).startswith("FPI_FP.") or str(column).startswith("fpi_fp_")) and column not in SOURCE_COLUMNS
    ]


def row_date(row):
    value = row.get("DATA_OSS") or row.get("data_oss") or row.get("date") or row.get("time_period")
    return parse_bds_date(value)


def parse_bds_date(value):
    """Parse BDS dates without triggering pandas warnings on YYYY/MM/DD."""
    text = "" if value is None else str(value).strip()
    if len(text) == 10 and text[4] in ["/", "-"] and text[7] in ["/", "-"]:
        return f"{text[0:4]}-{text[5:7]}-{text[8:10]}"
    if len(text) == 7 and text[4] in ["/", "-"]:
        return f"{text[0:4]}-{text[5:7]}-01"
    if len(text) == 4 and text.isdigit():
        return f"{text}-01-01"
    return parse_date_like(text)


def value_record(value):
    number = parse_italian_number(value)
    if number is None:
        return None
    return round(float(number), 3)


def point_from_row(row, column):
    date = row_date(row)
    value_mln = value_record(row.get(column))
    return point_from_value(date, value_mln)


def point_from_value(date, value_mln):
    if not date or value_mln is None:
        return None
    return [
        date,
        value_mln,
        round(value_mln / 1000, 6),
    ]


def sort_points(points):
    return sorted(points, key=lambda point: point[0])


def latest_point(points):
    ordered = sort_points(points)
    return ordered[-1] if ordered else None


def point_at_date(record, date):
    for point in record.get("points", []):
        if point[0] == date:
            return point
    return None


def latest_common_date(records):
    date_sets = []
    for record in records:
        if record:
            date_sets.append({point[0] for point in record.get("points", []) if point and point[0]})
    if not date_sets:
        return None
    common = set.intersection(*date_sets)
    return max(common) if common else None


def build_series_records(dataset, table_code, df, labels, official_by_column):
    records = []
    dates = [row_date(row) for _, row in df.iterrows()]
    for column in series_columns(df):
        official_id = official_by_column.get(column, column)
        points = []
        for date, value in zip(dates, df[column].tolist()):
            point = point_from_value(date, value_record(value))
            if point is not None:
                points.append(point)
        points = sort_points(points)
        latest = latest_point(points)
        if latest is None:
            continue
        records.append({
            "dataset": dataset,
            "section_label": SECTION_LABELS.get(dataset, dataset),
            "table_code": table_code,
            "series_id": official_id,
            "source_column": column,
            "label": compact_label(labels.get(column, labels.get(official_id, official_id))),
            "official_label": labels.get(column, labels.get(official_id, official_id)),
            "point_schema": ["date", "value_mln_eur", "value_bln_eur"],
            "points": points,
            "latest_date": latest[0],
            "latest_value_mln_eur": latest[1],
            "latest_value_bln_eur": latest[2],
        })
    return records


def find_record(records, series_id):
    for record in records:
        if record.get("series_id") == series_id:
            return record
    return None


def section_latest(records, codes):
    latest_records = []
    for code in codes:
        record = find_record(records, code)
        if record is None:
            continue
        latest_records.append({
            "series_id": code,
            "label": record["label"],
            "official_label": record["official_label"],
            "date": record["latest_date"],
            "value_mln_eur": record["latest_value_mln_eur"],
            "value_bln_eur": record["latest_value_bln_eur"],
        })
    return latest_records


def latest_composition(records, dataset):
    codes = COMPOSITION_CODES.get(dataset, [])
    if not codes:
        return []
    selected = [find_record(records, code) for code in codes]
    stock = find_record(records, TOTAL_DEBT_CODE)
    if not stock or not all(selected):
        raise ValueError(f"{dataset}: manca una componente o lo stock di riferimento")
    date = latest_common_date(selected + [stock])
    if not date:
        raise ValueError(f"{dataset}: nessuna data comune")
    total = point_at_date(stock, date)[1]
    if total <= 0:
        raise ValueError(f"{dataset}: denominatore non positivo")

    rows = []
    for code, record in zip(codes, selected):
        point = point_at_date(record, date)
        rows.append({
            "series_id": code,
            "label": COMPOSITION_LABELS.get(code, record["label"]),
            "official_label": record["official_label"],
            "date": date,
            "value_mln_eur": point[1],
            "value_bln_eur": point[2],
            "share_percent": round(point[1] / total * 100, 5),
        })
    # Gli importi BDS sono arrotondati a un decimo di milione per voce.
    gap = sum(row["value_mln_eur"] for row in rows) - total
    if abs(gap) > (len(rows) + 1) * 0.05 + 1e-6:
        raise ValueError(f"{dataset}: differenza di {gap:.3f} milioni al {date}")
    return sorted(rows, key=lambda row: row["value_mln_eur"], reverse=True)


def add_structure_sections(sections, series):
    records = [r for r in series if r["dataset"] == STRUCTURE]
    for key, (title, _) in EXTRA_COMPOSITIONS.items():
        rows = latest_composition(records, key)
        sections[key] = {
            "label": title, "table_code": "TCCE0350", "series": COMPOSITION_CODES[key],
            "composition": rows, "latest": rows,
        }


def normalize_units(record):
    """Le serie non monetarie della BDS non vanno divise per mille."""
    code = record["series_id"].split(".")[-2]
    field = {"PGDP": "value_percent_gdp", "PT": "value_percent", "AA": "value_years"}.get(code)
    if field:
        record["point_schema"] = ["date", field]
        record["points"] = [point[:2] for point in record["points"]]
        record["latest_" + field] = record.pop("latest_value_mln_eur")
        record.pop("latest_value_bln_eur", None)
    return record


def load_bankitalia_sections(labels, official_by_column):
    all_series = []
    sections = {}
    for dataset, file_name in DATASET_FILES.items():
        df = read_csv_if_exists(final_path(file_name))
        if df.empty:
            if dataset in COMPOSITION_CODES or dataset == STRUCTURE:
                raise ValueError(f"{dataset}: manca la tavola BDS")
            sections[dataset] = {
                "label": SECTION_LABELS.get(dataset, dataset),
                "series": [],
                "latest": [],
                "composition": [],
            }
            continue
        table_code = str(df["source_table_code"].iloc[0]) if "source_table_code" in df.columns else ""
        records = build_series_records(dataset, table_code, df, labels, official_by_column)
        all_series.extend(records)
        focus_codes = FOCUS_CODES.get(dataset, [])
        composition = latest_composition(records, dataset)
        sections[dataset] = {
            "label": SECTION_LABELS.get(dataset, dataset),
            "table_code": table_code,
            "series": [record["series_id"] for record in records],
            "latest": composition or section_latest(records, focus_codes),
            "composition": composition,
        }
    add_structure_sections(sections, all_series)
    return [normalize_units(r) for r in all_series], sections


def build_debt_main_series(series):
    total = find_record(series, TOTAL_DEBT_CODE)
    debt_to_gdp = find_record(series, DEBT_TO_GDP_CODE)
    return {
        "total_debt": total,
        "debt_to_gdp": debt_to_gdp,
        "average_residual_life": find_record(series, AVERAGE_LIFE_CODE),
    }


def latest_security_yield(security_yields, series_key):
    for series in security_yields.get("series", []):
        if series.get("id") == series_key:
            return series.get("latest")
    return None


def build_kpis(main_series, rates, debt_cost, security_yields, maturity_profile):
    total = main_series.get("total_debt")
    debt_to_gdp = main_series.get("debt_to_gdp")
    latest_rate = latest_security_yield(security_yields, "btp_10y")
    debt_cost_latest = debt_cost.get("measures", {}).get("nominal", {}).get("latest") if debt_cost else None
    life = main_series.get("average_residual_life")
    kpis = []
    if total:
        kpis.append({
            "id": "total_debt",
            "label": "Debito pubblico",
            "value": total["latest_value_bln_eur"],
            "unit": "mld euro",
            "date": total["latest_date"],
        })
    if debt_to_gdp:
        kpis.append({
            "id": "debt_to_gdp",
            "label": "Debito/PIL",
            "value": debt_to_gdp["latest_value_percent_gdp"],
            "unit": "% PIL",
            "date": debt_to_gdp["latest_date"],
        })
    if life:
        kpis.append({
            "id": "average_residual_life",
            "label": "Vita residua del debito",
            "value": life["latest_value_years"],
            "unit": "anni",
            "date": life["latest_date"],
        })
    if latest_rate:
        kpis.append({
            "id": "btp_10y_yield",
            "label": "BTP 10 anni",
            "value": latest_rate["value"],
            "unit": "%",
            "date": latest_rate["date"],
        })
    if debt_cost_latest:
        kpis.append({
            "id": "debt_cost",
            "label": "Interessi passivi",
            "value": debt_cost_latest["value_bln_eur"],
            "unit": "mld euro",
            "date": debt_cost_latest["date"],
        })
    return kpis


def latest_dict(points):
    ordered = sort_points(points)
    if not ordered:
        return None
    point = ordered[-1]
    return {
        "date": point[0],
        "value": point[1],
        "value_bln_eur": point[2] if len(point) > 2 else None,
    }


def build_interest_rates():
    df = read_csv_if_exists(PROCESSED_DIR / "eurostat" / "italy_long_term_government_bond_yield.csv")
    if df.empty:
        return []
    rows = []
    for _, row in df.iterrows():
        value = value_record(row.get("value"))
        time_value = str(row.get("time", ""))
        if value is None or not time_value:
            continue
        date = f"{time_value}-01" if len(time_value) == 7 else parse_date_like(time_value)
        rows.append({
            "date": date,
            "value": value,
            "source": "Eurostat",
            "rate_type": "long_term_government_bond_yield",
        })
    return sorted(rows, key=lambda row: row["date"])


def build_security_yields():
    df = read_csv_if_exists(PROCESSED_DIR / "final" / "security_issuance_yields.csv")
    if df.empty:
        return {}

    series = []
    preferred_order = ["btp_10y", "bot_12m", "btp_5y", "btp_20y"]
    grouped = {series_key: group for series_key, group in df.groupby("series_key", sort=False)}
    ordered_keys = [key for key in preferred_order if key in grouped]
    ordered_keys.extend([key for key in grouped if key not in preferred_order])
    for series_key in ordered_keys:
        group = grouped[series_key]
        points = []
        for _, row in group.iterrows():
            date = row.get("date")
            value = value_record(row.get("value_percent"))
            if date and value is not None:
                points.append([date, value])
        points = sort_points(points)
        latest = latest_dict(points)
        first = group.iloc[0].to_dict()
        series.append({
            "id": series_key,
            "series_id": first.get("series_id"),
            "label": first.get("label"),
            "official_label": first.get("official_label"),
            "instrument": first.get("instrument"),
            "maturity": first.get("maturity"),
            "rate_kind": first.get("rate_kind"),
            "unit": "%",
            "latest": latest,
            "points": points,
        })

    return {
        "source": "Banca d'Italia",
        "database": "Base Dati Statistica",
        "dataset": "RTIT0100",
        "label": "Rendimenti dei titoli all'emissione",
        "description": "Tassi/rendimenti lordi mensili per BOT 12 mesi e BTP a 5, 10 e 20 anni.",
        "series": series,
    }


def build_debt_cost():
    df = read_csv_if_exists(PROCESSED_DIR / "final" / "debt_interest_cost.csv")
    if df.empty:
        return {}

    nominal_points = []
    percent_points = []
    for _, row in df.iterrows():
        date = row.get("date")
        measure = row.get("cost_measure")
        if not date:
            continue
        if measure == "nominal_mln_eur":
            value_mln = value_record(row.get("value_mln_eur")) or value_record(row.get("value"))
            if value_mln is not None:
                nominal_points.append(point_from_value(date, value_mln))
        if measure == "percent_gdp":
            value = value_record(row.get("value_percent_gdp")) or value_record(row.get("value"))
            if value is not None:
                percent_points.append([date, value])

    nominal_points = [point for point in nominal_points if point is not None]
    percent_points = [point for point in percent_points if point is not None]
    nominal_points = sort_points(nominal_points)
    percent_points = sort_points(percent_points)

    return {
        "source": "Eurostat",
        "dataset": "gov_10a_main",
        "na_item": "D41PAY",
        "sector": "S13",
        "label": "Costo del debito pubblico",
        "description": "Interessi passivi delle Amministrazioni pubbliche.",
        "measures": {
            "nominal": {
                "label": "Valori nominali",
                "unit": "mld euro",
                "point_schema": ["date", "value_mln_eur", "value_bln_eur"],
                "points": nominal_points,
                "latest": latest_dict(nominal_points),
            },
            "percent_gdp": {
                "label": "Percentuale del PIL",
                "unit": "% PIL",
                "point_schema": ["date", "value_percent_gdp"],
                "points": percent_points,
                "latest": latest_dict(percent_points),
            },
        },
    }


def amount_record(value):
    number = parse_italian_number(value)
    if number is None:
        return None
    return round(float(number), 3)


def residual_years(maturity_date, snapshot_date):
    maturity = pd.to_datetime(maturity_date, errors="coerce")
    snapshot = pd.to_datetime(snapshot_date, errors="coerce")
    if pd.isna(maturity) or pd.isna(snapshot):
        return None
    days = (maturity - snapshot).days
    return max(0, days / 365.25)


def maturity_share(amount, total):
    return round(amount / total * 100, 3) if total else None


def weighted_average_residual_years(df, snapshot_date):
    if df.empty or "maturity_date" not in df.columns:
        return None
    weighted = 0
    total = 0
    for _, row in df.iterrows():
        amount = row.get("amount_eur_revalued_num")
        years = residual_years(row.get("maturity_date"), snapshot_date)
        if amount is None or pd.isna(amount) or years is None:
            continue
        weighted += float(amount) * years
        total += float(amount)
    return round(weighted / total, 3) if total else None


def outstanding_securities(df):
    """Il file annuale del MEF include anche titoli già rimborsati in corso d'anno."""
    snapshots = pd.to_datetime(df["snapshot_date"], errors="coerce", format="%Y-%m-%d")
    if not snapshots.notna().any():
        raise ValueError("Manca la data di riferimento MEF")
    snapshot = snapshots.max()
    current = df.loc[snapshots == snapshot].copy()
    # Nel CSV convivono il calendario dei titoli, le rate SURE/NGEU e una
    # seconda tabella per ISIN che riporta il numero della tranche in colonna 6.
    # Solo la tabella dei titoli ha insieme ISIN, data di emissione e valuta.
    currency = current["currency"].astype("string").str.strip().str.upper()
    current = current.loc[currency.str.fullmatch(r"[A-Z]{3}", na=False)].copy()
    ids = current["security_id"].astype("string").str.strip().str.upper()
    ids = ids.str.replace(r"\s*\(\d+\)$", "", regex=True)
    current = current.loc[ids.str.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}[0-9]", na=False)].copy()
    current["security_id"] = ids.loc[current.index]
    due = pd.to_datetime(current["maturity_date"], errors="coerce", format="%Y-%m-%d")
    issue = pd.to_datetime(current["issue_date"], errors="coerce", format="%Y-%m-%d")
    if due.isna().any() or issue.isna().any() or (issue >= due).any():
        raise ValueError("Date di emissione o scadenza MEF non valide")
    current = current.loc[(issue <= snapshot) & (due > snapshot)].copy()
    current["amount_eur_revalued_num"] = current["amount_eur_revalued"].map(amount_record)
    current["amount_eur_nominal_num"] = current["amount_eur_nominal"].map(amount_record) if "amount_eur_nominal" in current else None
    if current["amount_eur_revalued_num"].isna().any() or (current["amount_eur_revalued_num"] < 0).any():
        raise ValueError("Importo MEF non valido")
    current = current.loc[current["amount_eur_revalued_num"] > 0].copy()
    if current.empty:
        raise ValueError("Nessuna scadenza successiva alla data MEF")
    current = current.drop_duplicates(["security_id", "issue_date", "maturity_date", "amount_eur_revalued_num"])
    if current["security_id"].duplicated().any():
        raise ValueError("Più importi o date per lo stesso titolo MEF")
    dates = due.loc[current.index]
    current["maturity_year"] = dates.dt.year.astype(str)
    current["maturity_quarter"] = "Q" + dates.dt.quarter.astype(str)
    return current, snapshot.date().isoformat()


def build_maturity_profile():
    df = read_csv_if_exists(PROCESSED_DIR / "final" / "treasury_maturity_profile.csv")
    if df.empty or "snapshot_date" not in df.columns:
        raise ValueError("Prospetto MEF assente o senza data")

    latest, snapshot_date = outstanding_securities(df)
    total_revalued = float(latest["amount_eur_revalued_num"].sum())
    weighted_years = weighted_average_residual_years(latest, snapshot_date)

    yearly_rows = []
    for year, group in latest.groupby("maturity_year"):
        amount_revalued = float(group["amount_eur_revalued_num"].sum())
        amount_nominal = float(group["amount_eur_nominal_num"].sum()) if "amount_eur_nominal_num" in group.columns else None
        yearly_rows.append({
            "year": str(year),
            "amount_eur_revalued": round(amount_revalued, 3),
            "amount_bln_eur_revalued": round(amount_revalued / 1_000_000_000, 3),
            "amount_eur_nominal": round(amount_nominal, 3) if amount_nominal is not None else None,
            "amount_bln_eur_nominal": round(amount_nominal / 1_000_000_000, 3) if amount_nominal is not None else None,
            "share_percent": maturity_share(amount_revalued, total_revalued),
        })

    quarterly_rows = []
    for (year, quarter), group in latest.groupby(["maturity_year", "maturity_quarter"]):
        amount_revalued = float(group["amount_eur_revalued_num"].sum())
        amount_nominal = float(group["amount_eur_nominal_num"].sum()) if "amount_eur_nominal_num" in group.columns else None
        quarterly_rows.append({
            "year": str(year),
            "quarter": str(quarter),
            "amount_eur_revalued": round(amount_revalued, 3),
            "amount_bln_eur_revalued": round(amount_revalued / 1_000_000_000, 3),
            "amount_eur_nominal": round(amount_nominal, 3) if amount_nominal is not None else None,
            "amount_bln_eur_nominal": round(amount_nominal / 1_000_000_000, 3) if amount_nominal is not None else None,
            "share_percent": maturity_share(amount_revalued, total_revalued),
        })

    yearly_rows = sorted(yearly_rows, key=lambda row: row["year"])
    quarterly_rows = sorted(quarterly_rows, key=lambda row: (row["year"], row["quarter"]))
    return {
        "source": "MEF - Dipartimento del Tesoro",
        "dataset": "Scadenze suddivise per anno",
        "snapshot_date": snapshot_date,
        "outstanding_only": True,
        "security_count": len(latest),
        "first_maturity": latest["maturity_date"].min(),
        "label": "Profilo scadenze",
        "description": "Ammontare dei titoli in circolazione per anno e trimestre di scadenza.",
        "value_basis": "Circolante Euro rivalutato",
        "total_amount_eur_revalued": round(total_revalued, 3),
        "total_amount_bln_eur_revalued": round(total_revalued / 1_000_000_000, 3),
        "weighted_average_residual_years": weighted_years,
        "weighted_average_method": "Media degli anni alla scadenza ponderata per circolante euro rivalutato, calcolata sulle singole date di scadenza dei titoli nel file MEF.",
        "yearly": yearly_rows,
        "quarterly": quarterly_rows,
    }


def build_sources():
    return [
        {
            "name": "Banca d'Italia",
            "dataset": "FPI",
            "url": "https://a2a.bancaditalia.it/infostat/dataservices/export/IT/CSV/ALL/PUBLICATION/BANKITALIA/DIFF/FPI",
        },
        {
            "name": "Banca d'Italia",
            "dataset": "RTIT0100",
            "url": "https://a2a.bancaditalia.it/infostat/dataservices/export/IT/CSV/ALL/CUBE/BANKITALIA/DIFF/RTIT0100",
        },
        {
            "name": "Eurostat",
            "dataset": "irt_lt_mcby_m",
            "url": "https://ec.europa.eu/eurostat/databrowser/view/irt_lt_mcby_m/default/table",
        },
        {
            "name": "Eurostat",
            "dataset": "gov_10a_main - D41PAY",
            "url": "https://ec.europa.eu/eurostat/databrowser/view/gov_10a_main/default/table",
        },
        {
            "name": "MEF - Dipartimento del Tesoro",
            "dataset": "Debito pubblico e titoli di Stato",
            "url": "https://www.dt.mef.gov.it/it/debito_pubblico/",
        },
    ]


def build_public_payload():
    labels, official_by_column = load_legend_labels()
    series, sections = load_bankitalia_sections(labels, official_by_column)
    main_series = build_debt_main_series(series)
    rates = build_interest_rates()
    security_yields = build_security_yields()
    debt_cost = build_debt_cost()
    maturity_profile = build_maturity_profile()
    debt_cost_latest = debt_cost.get("measures", {}).get("nominal", {}).get("latest") if debt_cost else None
    payload = {
        "meta": {
            "generated_at": utc_now_string(),
            "generated_by": "Debito_pubblico_italiano",
            "public_url": "https://data.nazarenolecis.com/debito-pubblico/data.json",
            "source_repo": "Debito_pubblico_italiano",
            "latest_bankitalia_date": main_series["total_debt"]["latest_date"],
            "latest_debt_cost_date": debt_cost_latest.get("date") if debt_cost_latest else None,
            "description": "Dati ufficiali elaborati sul debito pubblico italiano.",
        },
        "record_schema": {
            "debt_to_gdp_points": ["date", "value_percent_gdp"],
            "average_life_points": ["date", "value_years"],
            "series_points": ["date", "value_mln_eur", "value_bln_eur"],
            "debt_cost_nominal_points": ["date", "value_mln_eur", "value_bln_eur"],
            "debt_cost_percent_gdp_points": ["date", "value_percent_gdp"],
            "security_yield_points": ["date", "value_percent"],
            "maturity_profile_yearly": ["year", "amount_eur_revalued", "amount_bln_eur_revalued", "share_percent"],
            "maturity_profile_quarterly": ["year", "quarter", "amount_eur_revalued", "amount_bln_eur_revalued", "share_percent"],
        },
        "kpis": build_kpis(main_series, rates, debt_cost, security_yields, maturity_profile),
        "main_series": main_series,
        "debt_cost": debt_cost,
        "security_yields": security_yields,
        "maturity_profile": maturity_profile,
        "sections": sections,
        "series": series,
        "interest_rates": rates,
        "sources": build_sources(),
        "notes": [
            "Gli importi della Banca d’Italia sono espressi in milioni di euro e vengono divisi per mille per presentarli in miliardi.",
            "Ogni composizione usa il debito lordo alla data comune più recente. La raccolta postale è già inclusa in monete e depositi. I prestiti delle istituzioni europee figurano separatamente.",
            "I tassi selezionabili sono serie mensili Banca d'Italia sui rendimenti lordi all'emissione dei titoli di Stato.",
            "Gli interessi passivi delle Amministrazioni pubbliche sono la voce D41PAY di Eurostat. Sono flussi annui, espressi in miliardi di euro o in percentuale del PIL.",
            "Nel calendario MEF ogni codice ISIN identifica un titolo in circolazione alla data del prospetto. Sono esclusi i titoli già scaduti e i prestiti europei SURE e NextGenerationEU.",
            "La vita media del debito è quella pubblicata dalla Banca d’Italia nella tavola TCCE0325. Per i soli titoli del Tesoro si usa la media delle scadenze residue, ponderata per il circolante rivalutato alla data del prospetto MEF.",
        ],
    }
    return payload


def write_public_payload():
    payload = build_public_payload()
    write_json(payload, PUBLIC_PAYLOAD_FILE)
    return PUBLIC_PAYLOAD_FILE


def main():
    path = write_public_payload()
    print(f"Payload pubblico creato in {path}")


if __name__ == "__main__":
    main()
