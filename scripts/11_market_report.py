"""
Weeks 11-12 - Market Intelligence Report (numbers and charts)
IDX Exchange Data Analyst Internship

The Weeks 11-12 deliverable is a 1-page Market Intelligence Report on one
county, zip code or city, plus a 5-minute presentation. This script computes
every number the report quotes, for the area set in AREA below, and draws the
two charts the report uses. The report text itself is written by hand from
the output of this script.

Inputs (data/tableau/, written by 08_tableau_prep.py):
  tableau_sold.csv       one row per closed sale (Residential, cleaned, flagged)
  tableau_listings.csv   one row per new listing (by ListingContractDate month)

Outputs (data/report/<area>/):
  monthly_market.csv       per month: median close price, median $/sqft, avg
                           and median DOM, avg close-to-original-list ratio,
                           closed sales, sales volume, new listings, 30-yr rate
  outlier_filter_compare.csv  area metrics under local IQR, statewide IQR
                           and no outlier filter (see the outlier rule below)
  yearly_compare.csv       the same metrics for Q1 2024 / Q1 2025 / Q1 2026 and
                           full years 2024 / 2025 (same-season comparisons)
  subtype_summary.csv      the metrics by PropertySubType
  benchmark.csv            the area next to its county and all of CRMLS
  top_agents.csv           top 10 listing agents by sales volume and by units
  top_offices.csv          top 10 listing offices by volume and by units
                           (brokerage name spellings merged, see below)
  top_buyer_offices.csv    top 10 buyer-side offices by units
  zip_summary.csv          per zip code in the area: sales, median price, $/sqft
  chart_price_dom.png      monthly median close price
  chart_activity.png       new listings vs closed sales per month
  report_numbers.txt       every headline number, ready to paste into the report

Outlier rule for a single-area report:
  - Week 7 set the IQR bounds on all of CRMLS, so any_outlier_flag marks every
    sale over $2.39M as an outlier. In a high-price city such as Irvine that
    flags about 23% of all sales (most single-family homes), which would pull
    the "typical home" medians down. So this script re-runs the same Week 7
    IQR method (1.5 x IQR on ClosePrice, LivingArea, DaysOnMarket and
    price_per_sqft) inside each geography it reports on, and stores the result
    as local_outlier_flag. Market metrics use local_outlier_flag == False.
    The statewide-flag numbers are printed too, so you can explain the gap
    between this report and market_analysis.twbx filtered to the same city.

Rules carried over from earlier weeks:
  - Counts, volume and the competitive tables use every sale except
    price_error_flag == True, the same as competitive_analysis.twbx (Week 8).
  - close_to_original_list_ratio is averaged only where it is 0.5 to 2.0
    (a $1 OriginalListPrice is a data entry error, Week 8 ratio rule).
  - Sold data covers 2024-01 to 2026-03. Listings cover 2024-01 to 2026-04, but
    the January 2026 listing file is incomplete (about 1,700 rows statewide vs
    about 25,000 in a normal month), so new-listing comparisons skip 2026-01.

Brokerage names: the MLS spells some offices several ways ("Compass" and
"COMPASS"; "eXp Realty of California Inc" and "eXp Realty of California,
Inc."). Office tables group on a normalized key (lower case, punctuation and
Inc/LLC/Corp endings removed) and show the most common spelling.
"""

import os
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import pandas as pd

# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
# AREA_FIELD is one of "City", "CountyOrParish" or "PostalCode".
AREA_FIELD = "City"
AREA_VALUE = "Irvine"
AREA_COUNTY = "Orange"      # used for the county benchmark (and to make sure a
                            # city name shared by two counties is not mixed up)

SOLD_IN = "data/tableau/tableau_sold.csv"
LISTINGS_IN = "data/tableau/tableau_listings.csv"
OUT_DIR = os.path.join("data", "report", re.sub(r"\W+", "_", AREA_VALUE).lower())

INCOMPLETE_LISTING_MONTHS = ["2026-01"]   # see docstring
RATIO_RANGE = (0.5, 2.0)
TOP_N = 10

# Chart colors (validated categorical slots 1 and 2 on a white surface)
BLUE, ORANGE = "#257de0", "#f47230"
INK, INK_2, GRID = "#191919", "#666666", "#e6e6e6"


# ---------------------------------------------------------------------------
# Load
# ---------------------------------------------------------------------------
def to_bool(s):
    return s.astype(str).str.lower().eq("true")


def load():
    sold = pd.read_csv(SOLD_IN, low_memory=False, dtype={"PostalCode": "string"})
    for c in ["any_outlier_flag", "price_error_flag"]:
        sold[c] = to_bool(sold[c])
    lst = pd.read_csv(LISTINGS_IN, low_memory=False, dtype={"PostalCode": "string"})
    print(f"Loaded {len(sold):,} sales and {len(lst):,} new listings (all CRMLS)")
    return sold, lst


def in_area(df):
    mask = df[AREA_FIELD].astype("string").str.strip().str.lower() == str(AREA_VALUE).lower()
    if AREA_FIELD == "City" and AREA_COUNTY:
        mask &= df["CountyOrParish"].astype("string").str.strip().str.lower() == AREA_COUNTY.lower()
    return df[mask].copy()


# ---------------------------------------------------------------------------
# Metric helpers
# ---------------------------------------------------------------------------
IQR_FIELDS = ["ClosePrice", "LivingArea", "DaysOnMarket", "price_per_sqft"]


def add_local_flag(df):
    """Week 7 IQR rule, with the bounds computed inside this geography only."""
    df = df.copy()
    clean = df[~df["price_error_flag"]]
    flag = df["price_error_flag"].copy()
    for f in IQR_FIELDS:
        q1, q3 = clean[f].quantile([0.25, 0.75])
        lo, hi = q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)
        flag |= ~df[f].between(lo, hi) & df[f].notna()
    df["local_outlier_flag"] = flag
    return df


def market_metrics(sold, flag="local_outlier_flag"):
    """Typical-home metrics on outlier-filtered sales."""
    m = sold[~sold[flag]]
    r = m["close_to_original_list_ratio"]
    r = r[r.between(*RATIO_RANGE)]
    vs_list = m["ClosePrice"] / m["ListPrice"]
    return pd.Series({
        "median_close_price": m["ClosePrice"].median(),
        "median_ppsf": m["price_per_sqft"].median(),
        "avg_dom": m["DaysOnMarket"].mean(),
        "median_dom": m["DaysOnMarket"].median(),
        "avg_close_to_orig_list": r.mean(),
        "pct_above_list": (vs_list > 1.0005).mean(),
        "pct_at_list": vs_list.between(0.9995, 1.0005).mean(),
        "pct_below_list": (vs_list < 0.9995).mean(),
    })


def activity_metrics(sold):
    """Counts and volume on every sale except price errors (competitive rules)."""
    a = sold[~sold["price_error_flag"]]
    return pd.Series({"closed_sales": len(a), "sales_volume": a["ClosePrice"].sum()})


def all_metrics(sold, flag="local_outlier_flag"):
    return pd.concat([market_metrics(sold, flag), activity_metrics(sold)])


def office_key(name):
    s = str(name).lower()
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    s = re.sub(r"\b(inc|llc|corp|corporation|co|ltd|dba)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def top_table(df, field, by):
    d = df[~df["price_error_flag"]].dropna(subset=[field]).copy()
    if field.endswith("OfficeName"):
        d["_key"] = d[field].map(office_key)
        label = d.groupby("_key")[field].agg(lambda x: x.value_counts().index[0])
    else:
        d["_key"] = d[field].str.strip()
        label = None
    g = d.groupby("_key").agg(units=("ClosePrice", "size"),
                              volume=("ClosePrice", "sum"),
                              median_price=("ClosePrice", "median"))
    g.insert(0, field, label if label is not None else g.index)
    g = g.sort_values(by, ascending=False).reset_index(drop=True)
    g["share_of_units"] = g["units"] / len(d)
    g["share_of_volume"] = g["volume"] / d["ClosePrice"].sum()
    g.index = g.index + 1
    return g.head(TOP_N)


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------
def monthly_table(sold, lst):
    mk = sold.groupby("YrMo").apply(market_metrics, include_groups=False)
    ac = sold.groupby("YrMo").apply(activity_metrics, include_groups=False)
    nl = lst.groupby("YrMo").size().rename("new_listings")
    rate = sold.groupby("YrMo")["rate_30yr_fixed"].first()
    t = mk.join(ac).join(nl, how="outer").join(rate)
    t.loc[t.index.isin(INCOMPLETE_LISTING_MONTHS), "new_listings"] = float("nan")
    t["sales_to_new_listings"] = t["closed_sales"] / t["new_listings"]
    return t


def period_compare(sold, lst):
    sold = sold.assign(_m=pd.PeriodIndex(sold["YrMo"], freq="M"))
    lst = lst[~lst["YrMo"].isin(INCOMPLETE_LISTING_MONTHS)]
    lst = lst.assign(_m=pd.PeriodIndex(lst["YrMo"], freq="M"))
    periods = {
        "Q1 2024": ("2024-01", "2024-03"),
        "Q1 2025": ("2025-01", "2025-03"),
        "Q1 2026": ("2026-01", "2026-03"),
        "Full year 2024": ("2024-01", "2024-12"),
        "Full year 2025": ("2025-01", "2025-12"),
        "All months (2024-01 to 2026-03)": ("2024-01", "2026-03"),
    }
    rows = {}
    for name, (a, b) in periods.items():
        a, b = pd.Period(a, "M"), pd.Period(b, "M")
        s = sold[(sold["_m"] >= a) & (sold["_m"] <= b)]
        l = lst[(lst["_m"] >= a) & (lst["_m"] <= b)]
        row = all_metrics(s)
        # New listings: Q1 2026 has no usable January, so compare Feb-Mar only
        row["new_listings"] = len(l)
        row["new_listings_months"] = l["_m"].nunique()
        rows[name] = row
    t = pd.DataFrame(rows).T
    # Feb-Mar new listings, the like-for-like comparison for 2026
    for y in ["2024", "2025", "2026"]:
        l = lst[lst["YrMo"].isin([f"{y}-02", f"{y}-03"])]
        t.loc[f"Q1 {y}", "new_listings_feb_mar"] = len(l)
    return t


def benchmark(sold_all, area_sold):
    # each geography gets its own IQR bounds (sold_all already has CRMLS-wide ones)
    county = add_local_flag(sold_all[sold_all["CountyOrParish"] == AREA_COUNTY]) if AREA_COUNTY else None
    rows = {AREA_VALUE: all_metrics(area_sold)}
    if county is not None:
        rows[f"{AREA_COUNTY} County"] = all_metrics(county)
    rows["All CRMLS"] = all_metrics(sold_all)
    for name, df in [(AREA_VALUE, area_sold), (f"{AREA_COUNTY} County", county), ("All CRMLS", sold_all)]:
        if df is None:
            continue
        q = df[df["YrMo"].between("2026-01", "2026-03")]
        q0 = df[df["YrMo"].between("2025-01", "2025-03")]
        rows[name]["q1_2026_median_price"] = market_metrics(q)["median_close_price"]
        rows[name]["q1_2025_median_price"] = market_metrics(q0)["median_close_price"]
    t = pd.DataFrame(rows).T
    t["median_price_yoy_q1"] = t["q1_2026_median_price"] / t["q1_2025_median_price"] - 1
    return t


# ---------------------------------------------------------------------------
# Charts
# ---------------------------------------------------------------------------
def style(ax):
    for side in ["top", "right", "left"]:
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(INK_2)
    ax.tick_params(colors=INK_2, labelsize=7, length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def month_ticks(ax, months):
    idx = [i for i, m in enumerate(months) if m.endswith(("-01", "-07"))]
    ax.set_xticks(idx)
    ax.set_xticklabels([pd.Period(months[i]).strftime("%b %y") for i in idx])


def chart_price(t, path):
    t = t.dropna(subset=["median_close_price"])   # 2026-04 has listings but no sales
    months = list(t.index)
    y = t["median_close_price"].values / 1e6
    fig, ax = plt.subplots(figsize=(3.6, 1.9), dpi=200)
    ax.plot(range(len(months)), y, color=BLUE, linewidth=2)
    ax.plot(len(months) - 1, y[-1], "o", color=BLUE, markersize=4)
    ax.annotate(f"${y[-1]:.2f}M", (len(months) - 1, y[-1]), xytext=(-4, 7),
                textcoords="offset points", ha="right", fontsize=7, color=INK)
    ax.yaxis.set_major_locator(mticker.MultipleLocator(0.1))
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"${v:.1f}M"))
    ax.set_ylim(min(y) - 0.05, max(y) + 0.08)
    month_ticks(ax, months)
    style(ax)
    ax.set_title(f"Median close price by month, {AREA_VALUE}", fontsize=8, color=INK, loc="left")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def chart_activity(t, path):
    months = list(t.index)
    x = range(len(months))
    fig, ax = plt.subplots(figsize=(3.6, 1.9), dpi=200)
    ax.plot(x, t["new_listings"].values, color=BLUE, linewidth=2)
    ax.plot(x, t["closed_sales"].values, color=ORANGE, linewidth=2)
    # direct labels: new listings above an early peak, closed sales below an early dip
    i_nl = int(t["new_listings"].iloc[:12].values.argmax())
    i_cs = int(t["closed_sales"].iloc[:15].values.argmin())
    ax.annotate("New listings", (i_nl, t["new_listings"].iloc[i_nl]), xytext=(0, 5),
                textcoords="offset points", ha="center", fontsize=7, color=INK)
    ax.annotate("Closed sales", (i_cs, t["closed_sales"].iloc[i_cs]), xytext=(0, -12),
                textcoords="offset points", ha="center", fontsize=7, color=INK)
    gaps = [months.index(m) for m in INCOMPLETE_LISTING_MONTHS if m in months]
    for g in gaps:
        ax.annotate("Jan 26 listing\nfile incomplete", (g, 0), xytext=(0, 4), textcoords="offset points",
                    ha="center", fontsize=5.5, color=INK_2)
    ax.set_ylim(0, max(t["new_listings"].max(), t["closed_sales"].max()) * 1.18)
    month_ticks(ax, months)
    style(ax)
    ax.set_title(f"New listings vs closed sales by month, {AREA_VALUE}", fontsize=8, color=INK, loc="left")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def fmt_money(v):
    return f"${v / 1e6:.2f}M" if v >= 1e6 else f"${v:,.0f}"


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    sold_all, lst_all = load()
    sold_all = add_local_flag(sold_all)
    sold, lst = add_local_flag(in_area(sold_all)), in_area(lst_all)
    print(f"{AREA_FIELD} = {AREA_VALUE}: {len(sold):,} sales, {len(lst):,} new listings, "
          f"{sold['price_error_flag'].sum()} price errors")
    print(f"  Statewide IQR flag (any_outlier_flag): {sold['any_outlier_flag'].sum():,} "
          f"({sold['any_outlier_flag'].mean():.1%}) flagged")
    print(f"  Local IQR flag (local_outlier_flag):   {sold['local_outlier_flag'].sum():,} "
          f"({sold['local_outlier_flag'].mean():.1%}) flagged")
    flag_compare = pd.DataFrame({
        "local_iqr_filter": all_metrics(sold),
        "statewide_iqr_filter (market_analysis.twbx)": all_metrics(sold, "any_outlier_flag"),
        "no_outlier_filter": all_metrics(sold.assign(_none=sold["price_error_flag"]), "_none"),
    }).T

    monthly = monthly_table(sold, lst)
    compare = period_compare(sold, lst)
    subtype = sold.groupby("PropertySubType").apply(all_metrics, include_groups=False) \
                  .sort_values("closed_sales", ascending=False)
    bench = benchmark(sold_all, sold)
    agents_vol = top_table(sold, "ListAgentFullName", "volume")
    agents_units = top_table(sold, "ListAgentFullName", "units")
    offices_vol = top_table(sold, "ListOfficeName", "volume")
    offices_units = top_table(sold, "ListOfficeName", "units")
    buyer_units = top_table(sold, "BuyerOfficeName", "units")
    zips = sold[~sold["local_outlier_flag"]].groupby("PostalCode").agg(
        sales=("ClosePrice", "size"), median_price=("ClosePrice", "median"),
        median_ppsf=("price_per_sqft", "median"), avg_dom=("DaysOnMarket", "mean")
    ).sort_values("median_price", ascending=False)

    monthly.to_csv(os.path.join(OUT_DIR, "monthly_market.csv"))
    compare.to_csv(os.path.join(OUT_DIR, "yearly_compare.csv"))
    flag_compare.to_csv(os.path.join(OUT_DIR, "outlier_filter_compare.csv"))
    subtype.to_csv(os.path.join(OUT_DIR, "subtype_summary.csv"))
    bench.to_csv(os.path.join(OUT_DIR, "benchmark.csv"))
    pd.concat({"by_volume": agents_vol, "by_units": agents_units}).to_csv(os.path.join(OUT_DIR, "top_agents.csv"))
    pd.concat({"by_volume": offices_vol, "by_units": offices_units}).to_csv(os.path.join(OUT_DIR, "top_offices.csv"))
    buyer_units.to_csv(os.path.join(OUT_DIR, "top_buyer_offices.csv"))
    zips.to_csv(os.path.join(OUT_DIR, "zip_summary.csv"))
    chart_price(monthly, os.path.join(OUT_DIR, "chart_price_dom.png"))
    chart_activity(monthly, os.path.join(OUT_DIR, "chart_activity.png"))

    pd.set_option("display.width", 200, "display.max_columns", 30)
    lines = [f"MARKET INTELLIGENCE REPORT NUMBERS - {AREA_VALUE} ({AREA_FIELD})", ""]
    lines += ["Period comparison:", compare.round(3).to_string(), ""]
    lines += ["Outlier filter comparison (all months):", flag_compare.round(3).to_string(), ""]
    lines += ["Benchmark:", bench.round(3).to_string(), ""]
    lines += ["By PropertySubType:", subtype.round(3).to_string(), ""]
    lines += ["Monthly:", monthly.round(3).to_string(), ""]
    lines += ["Top listing agents by volume:", agents_vol.round(3).to_string(), ""]
    lines += ["Top listing agents by units:", agents_units.round(3).to_string(), ""]
    lines += ["Top listing offices by volume:", offices_vol.round(3).to_string(), ""]
    lines += ["Top listing offices by units:", offices_units.round(3).to_string(), ""]
    lines += ["Top buyer offices by units:", buyer_units.round(3).to_string(), ""]
    lines += ["Zip codes:", zips.round(1).to_string(), ""]
    text = "\n".join(lines)
    with open(os.path.join(OUT_DIR, "report_numbers.txt"), "w") as f:
        f.write(text)
    print(text)
    print(f"\nSaved tables and charts to {OUT_DIR}/")


if __name__ == "__main__":
    main()
