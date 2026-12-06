"""Dataset definitions. Frequencies and units are explicit and not interchangeable."""

from __future__ import annotations

from kuber.ingestion.adapters.context import ContextAdapter
from kuber.ingestion.adapters.fred import FredAdapter
from kuber.ingestion.adapters.french import FrenchAdapter
from kuber.ingestion.adapters.shiller import ShillerAdapter
from kuber.ingestion.adapters.tiingo import TiingoPriceAdapter
from kuber.ingestion.contracts import ColumnSpec, DatasetDefinition, SchemaSpec, SourceIdentity
from kuber.ingestion.legacy_bridge import PARSER_VERSION

SCHEMA = "schema-1"


def _columns(*items: tuple[str, str, str]) -> tuple[ColumnSpec, ...]:
    return tuple(ColumnSpec(name, unit, description) for name, unit, description in items)


def _definition(
    dataset_id: str,
    description: str,
    source_name: str,
    distributor: str,
    relative_path: str,
    url: str | None,
    schema: SchemaSpec,
    adapter: str,
) -> DatasetDefinition:
    return DatasetDefinition(
        dataset_id=dataset_id,
        description=description,
        source=SourceIdentity(source_name, distributor, relative_path, url),
        schema=schema,
        adapter=adapter,
        parser_version=PARSER_VERSION,
    )


def _fred(dataset_id: str, series_id: str, unit: str, meaning: str) -> tuple[DatasetDefinition, FredAdapter]:
    definition = _definition(
        dataset_id,
        meaning,
        f"FRED {series_id}",
        "Federal Reserve Bank of St. Louis",
        f"data/raw/fred_{series_id}.csv",
        f"https://fred.stlouisfed.org/series/{series_id}",
        SchemaSpec(SCHEMA, "daily", "date", _columns(
            ("date", "ISO calendar date", "FRED observation date. Not a publication timestamp."),
            ("value", unit, f"{series_id} observation. Blank when FRED stored a missing mark."),
        )),
        "fred",
    )
    return definition, FredAdapter(series_id)


def default_bindings() -> list[tuple[DatasetDefinition, object]]:
    bindings: list[tuple[DatasetDefinition, object]] = []
    bindings.append(_fred(
        "fred.wti", "DCOILWTICO", "USD per barrel",
        "WTI spot price. Negative prices are valid observations, not missing values.",
    ))
    bindings.append(_fred(
        "fred.dgs10", "DGS10", "percent",
        "US 10-year Treasury constant-maturity yield, in percent, not basis points.",
    ))
    bindings.append(_fred(
        "fred.vix", "VIXCLS", "index points",
        "CBOE VIX close. This is not a return.",
    ))
    for ticker in ("SPY", "XLF", "XLE", "XLK", "XLV", "XLY"):
        bindings.append((
            _definition(
                f"tiingo.etf.{ticker.lower()}",
                f"Tiingo daily prices for {ticker}. These are ETF share prices, not Kenneth French portfolio returns.",
                f"Tiingo {ticker}",
                "Tiingo",
                f"data/raw/tiingo_{ticker}_prices.json",
                "https://api.tiingo.com/tiingo/daily",
                SchemaSpec(SCHEMA, "daily", "date", _columns(
                    ("date", "ISO calendar date", "Session date from the price payload."),
                    ("ticker", "symbol", "ETF ticker. Not a French industry code."),
                    ("close", "USD per share", "Unadjusted close."),
                    ("adj_close", "USD per share", "Tiingo split- and dividend-adjusted close."),
                    ("volume", "shares", "Reported volume."),
                    ("adj_volume", "shares", "Adjusted volume when present."),
                    ("div_cash", "USD per share", "Cash dividend when present."),
                    ("split_factor", "ratio", "Split factor when present."),
                )),
                "tiingo",
            ),
            TiingoPriceAdapter(ticker),
        ))
    bindings.append((
        _definition(
            "shiller.monthly",
            "Shiller monthly averages from 1900. Not a daily ETF close. The parser drops the last workbook month.",
            "Shiller ie_data",
            "Robert Shiller",
            "data/raw/shiller_ie_data.xls",
            "https://shillerdata.com/",
            SchemaSpec(SCHEMA, "monthly", "month", _columns(
                ("month", "YYYY-MM", "Observation month of the monthly average."),
                ("price_monthly_average", "index points", "Monthly average price, not a month-end close."),
                ("dividend_annualized", "index points", "Annualized dividend."),
                ("earnings_annualized", "index points", "Annualized earnings."),
                ("cpi_historical", "index points", "Historical CPI column from the workbook."),
                ("long_interest_rate_percent", "percent", "Long interest rate, in percent."),
                ("cape", "ratio", "Cyclically adjusted price-to-earnings ratio."),
            )),
            "shiller",
        ),
        ShillerAdapter(),
    ))
    market_columns = _columns(
        ("date", "ISO calendar date", "French daily date, including historical Saturday sessions."),
        ("market_return_decimal", "decimal fraction", "Market return. 0.01 means 1 percent. Not an ETF price."),
        ("market_excess_return_decimal", "decimal fraction", "Market return minus the risk-free return."),
        ("risk_free_return_decimal", "decimal fraction", "Risk-free return."),
        ("smb_decimal", "decimal fraction", "Small-minus-big."),
        ("hml_decimal", "decimal fraction", "High-minus-low."),
    )
    bindings.append((
        _definition(
            "french.market_daily",
            "Kenneth French daily market factors. Decimal fractions, not SPY prices.",
            "F-F Research Data Factors daily",
            "Kenneth R. French",
            "data/raw/french_factors_daily.zip",
            "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html",
            SchemaSpec(SCHEMA, "daily", "date", market_columns),
            "french",
        ),
        FrenchAdapter("market"),
    ))
    industry_names = ("NoDur", "Durbl", "Manuf", "Enrgy", "HiTec", "Telcm", "Shops", "Hlth", "Utils", "Other")
    industry_columns = [("date", "ISO calendar date", "French daily date, including historical Saturday sessions.")]
    industry_columns.extend(
        (f"{name}_return_decimal", "decimal fraction", f"Value-weighted {name} industry return. Not a sector ETF.")
        for name in industry_names
    )
    bindings.append((
        _definition(
            "french.industries_daily",
            "Kenneth French 10 daily industry portfolios. Decimal fractions. Not SPY, XLE, or the other ETFs.",
            "10 Industry Portfolios daily",
            "Kenneth R. French",
            "data/raw/french_10_industries_daily.zip",
            "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html",
            SchemaSpec(SCHEMA, "daily", "date", _columns(*industry_columns)),
            "french",
        ),
        FrenchAdapter("industries"),
    ))
    bindings.append((
        _definition(
            "gpr.monthly",
            "Geopolitical risk indexes. gpr_historical and gpr_modern are different newspaper indexes and are not spliced.",
            "GPR export",
            "Caldara and Iacoviello",
            "data/raw/gpr_export.xls",
            "https://www.matteoiacoviello.com/gpr.htm",
            SchemaSpec(SCHEMA, "monthly", "month", _columns(
                ("month", "YYYY-MM", "Observation month."),
                ("gpr_historical", "index points", "Historical three-newspaper index (GPRH)."),
                ("gpr_historical_threats", "index points", "Historical threats component."),
                ("gpr_historical_acts", "index points", "Historical acts component."),
                ("gpr_modern", "index points", "Modern ten-newspaper index (GPR). Blank before it begins."),
                ("gpr_modern_threats", "index points", "Modern threats component."),
                ("gpr_modern_acts", "index points", "Modern acts component."),
            )),
            "context",
        ),
        ContextAdapter("gpr"),
    ))
    bindings.append((
        _definition(
            "census.housing_starts",
            "Census housing starts by observation month. Not release-date aligned.",
            "New residential construction starts",
            "US Census Bureau",
            "data/raw/census_housing_starts.xlsx",
            "https://www.census.gov/construction/nrc/data/series.html",
            SchemaSpec(SCHEMA, "monthly", "month", _columns(
                ("month", "YYYY-MM", "Observation month, not the release month."),
                ("starts_nsa_thousands", "thousands of units", "Not seasonally adjusted."),
                ("starts_sa_annual_rate_thousands", "thousands of units, SAAR", "Seasonally adjusted annual rate."),
            )),
            "context",
        ),
        ContextAdapter("housing"),
    ))
    bindings.append((
        _definition(
            "fdic.failed_banks",
            "FDIC failed-bank closings. closing_date is the closing date, not a first-public announcement time.",
            "FDIC failed bank list",
            "FDIC",
            "data/raw/fdic_failed_banks.csv",
            "https://www.fdic.gov/bank-failures/failed-bank-list",
            SchemaSpec(SCHEMA, "event", "closing_date", _columns(
                ("closing_date", "ISO calendar date", "Bank closing date. Not a publication timestamp."),
                ("bank_name", "text", "Institution name."),
                ("city", "text", "City."),
                ("state", "text", "State."),
                ("fdic_cert", "certificate number", "FDIC certificate."),
                ("acquiring_institution", "text", "Acquiring institution."),
                ("fund", "text", "FDIC fund identifier."),
            )),
            "context",
        ),
        ContextAdapter("fdic"),
    ))
    # Named in older collector code. No local file is expected, and none is synthesized.
    for dataset_id, series_id, unit, meaning in (
        ("fred.hy_oas", "BAMLH0A0HYM2", "percentage points", "ICE BofA high-yield OAS. Absent unless a real file is present."),
        ("fred.broad_usd", "DTWEXBGS", "index, January 2006 = 100", "Broad nominal dollar index. Absent unless a real file is present."),
        ("fred.usrec", "USREC", "0 or 1", "NBER recession indicator. Absent unless a real file is present."),
    ):
        bindings.append(_fred(dataset_id, series_id, unit, meaning))
    bindings.append((
        _definition(
            "spdr.gld",
            "SPDR Gold Shares daily close. Absent unless a real archive file is present.",
            "GLD historical archive",
            "SPDR",
            "data/raw/spdr_gld_archive.xlsx",
            "https://www.spdrgoldshares.com/",
            SchemaSpec(SCHEMA, "daily", "date", _columns(
                ("date", "ISO calendar date", "Trading date."),
                ("value", "USD per share", "GLD close, or blank on a marked holiday."),
            )),
            "context",
        ),
        ContextAdapter("gold"),
    ))
    return bindings
