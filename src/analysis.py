# Runs the SQL queries, makes the charts and builds the Excel report.
# Run after generate_data.py and clean.py (or just use run_pipeline.py)
import re
import sqlite3
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from openpyxl import load_workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "tax_clients.db"
SQL = ROOT / "sql" / "analysis_queries.sql"
CHARTS = ROOT / "outputs" / "charts"
REPORTS = ROOT / "outputs" / "reports"

BLUE, GREY, RED = "#2F5D8A", "#9AA5B1", "#C0504D"
plt.rcParams.update({"figure.dpi": 130, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.titleweight": "bold", "font.size": 10})


def load_queries() -> dict[str, str]:
    text = SQL.read_text()
    parts = re.split(r"^-- name: (\w+)\s*$", text, flags=re.M)
    return {parts[i]: parts[i + 1].strip() for i in range(1, len(parts), 2)}


def run_all() -> dict[str, pd.DataFrame]:
    with sqlite3.connect(DB) as con:
        return {name: pd.read_sql_query(q, con) for name, q in load_queries().items()}


def pricing_scenario(con) -> pd.DataFrame:
    # what if quotes more than $30 above the competitor were reduced to $30 above?
    # uses the conversion rate of the $16-30 group as the estimate
    leads = pd.read_sql_query(
        "SELECT season, price_gap_usd, is_paid, quoted_price_usd FROM leads "
        "WHERE competitor_price_usd IS NOT NULL", con)
    band_rate = leads[(leads.price_gap_usd > 15) & (leads.price_gap_usd <= 30)].is_paid.mean()
    over = leads[leads.price_gap_usd > 30]
    out = over.groupby("season").agg(leads_over_30=("is_paid", "size"),
                                     actual_paid=("is_paid", "sum"),
                                     avg_quote=("quoted_price_usd", "mean"),
                                     avg_gap=("price_gap_usd", "mean")).reset_index()
    out["expected_paid_if_capped"] = (out.leads_over_30 * band_rate).round(0)
    out["extra_clients"] = out.expected_paid_if_capped - out.actual_paid
    out["new_avg_fee"] = (out.avg_quote - (out.avg_gap - 30)).round(0)
    out["extra_revenue_usd"] = (out.extra_clients * out.new_avg_fee).round(0)
    out["avg_quote"] = out.avg_quote.round(0)
    out["avg_gap"] = out.avg_gap.round(0)
    return out


# charts
def save(fig, name):
    fig.tight_layout()
    fig.savefig(CHARTS / name, bbox_inches="tight")
    plt.close(fig)


def make_charts(r: dict[str, pd.DataFrame]):
    CHARTS.mkdir(parents=True, exist_ok=True)

    k = r["season_kpis"]
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.bar(k.season.astype(str), k.paid_clients, color=BLUE)
    for x, y, c in zip(k.season.astype(str), k.paid_clients, k.conversion_pct):
        ax.text(x, y, f"{y:,}\n({c}% conv.)", ha="center", va="bottom")
    ax.set_title("Paid clients per tax season")
    ax.set_ylabel("Paid clients")
    ax.set_ylim(0, k.paid_clients.max() * 1.25)
    save(fig, "01_paid_clients_by_season.png")

    f = r["funnel"].pivot(index="season", columns="outcome", values="pct_of_season")
    order = ["Paid", "Lost - competitor", "Lost - no response", "Referred to partner"]
    f = f[order]
    fig, ax = plt.subplots(figsize=(7, 4))
    f.plot(kind="bar", stacked=True, ax=ax, color=[BLUE, RED, GREY, "#E3A33B"], width=0.6)
    ax.set_title("Lead outcomes by season")
    ax.set_xlabel("")
    ax.set_ylabel("% of leads")
    ax.legend(bbox_to_anchor=(1.02, 1), loc="upper left", frameon=False)
    ax.tick_params(axis="x", rotation=0)
    save(fig, "02_lead_outcomes.png")

    p = r["price_gap"]
    fig, ax = plt.subplots(figsize=(8, 4))
    colors = [BLUE if "cheaper" in b or "1-15" in b or "16-30" in b else RED for b in p.price_gap_band]
    ax.bar(p.price_gap_band.str[3:], p.conversion_pct, color=colors)
    for i, v in enumerate(p.conversion_pct):
        ax.text(i, v, f"{v}%", ha="center", va="bottom")
    ax.set_title("Conversion by price difference vs competitor")
    ax.set_ylabel("Conversion %")
    ax.set_xlabel("Our quote compared to competitor")
    save(fig, "03_price_gap_conversion.png")

    c = r["contact_attempts"]
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot(c.contact_attempts, c.conversion_pct, marker="o", color=BLUE)
    ax.axvline(3, ls="--", color=GREY)
    ax.text(3.1, c.conversion_pct.min(), "3 calls", color=GREY)
    ax.set_title("Conversion by number of follow-up calls")
    ax.set_xlabel("Contact attempts")
    ax.set_ylabel("Conversion %")
    save(fig, "04_contact_attempts.png")

    s = r["source_conversion"].sort_values("conversion_pct")
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.barh(s.source, s.conversion_pct, color=BLUE)
    for i, v in enumerate(s.conversion_pct):
        ax.text(v, i, f" {v}%", va="center")
    ax.set_title("Conversion by lead source")
    ax.set_xlabel("Conversion %")
    save(fig, "05_source_conversion.png")

    m = r["monthly_revenue"].set_index("month")
    full = pd.period_range(m.index.min(), m.index.max(), freq="M").astype(str)
    m = m.reindex(full, fill_value=0).rename_axis("month").reset_index()
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.plot(m.month, m.revenue_usd / 1000, color=BLUE, marker=".")
    ax.set_title("Monthly revenue ($ thousands)")
    ax.set_ylabel("$k")
    ax.set_xticks(range(0, len(m), 3))
    ax.set_xticklabels(m.month[::3], rotation=45, ha="right")
    save(fig, "06_monthly_revenue.png")


# excel report
HEADER_FILL = PatternFill("solid", fgColor="2F5D8A")
HEADER_FONT = Font(color="FFFFFF", bold=True)


def pretty(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out.columns = [c.replace("_", " ").replace(" usd", " ($)").replace(" pct", " (%)").title()
                   for c in out.columns]
    return out


def format_sheet(ws, title: str):
    ws.insert_rows(1, 2)
    ws["A1"] = title
    ws["A1"].font = Font(size=14, bold=True, color="2F5D8A")
    for cell in ws[3]:
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    ws.freeze_panes = "A4"
    for col in ws.columns:
        width = max(len(str(c.value)) if c.value is not None else 0 for c in col[2:])
        ws.column_dimensions[get_column_letter(col[0].column)].width = min(max(width + 2, 10), 34)
        for c in col[3:]:
            if isinstance(c.value, (int, float)) and abs(c.value) >= 1000:
                c.number_format = "#,##0"


def build_excel(r: dict[str, pd.DataFrame], scenario: pd.DataFrame) -> Path:
    REPORTS.mkdir(parents=True, exist_ok=True)
    path = REPORTS / "client_conversion_report.xlsx"
    sheets = [
        ("Season KPIs", "season_kpis", "Headline KPIs by tax season"),
        ("Funnel", "funnel", "Lead outcomes by season"),
        ("Pricing", "price_gap", "Conversion vs competitor price gap"),
        ("Pricing scenario", None, "Scenario: cap quotes at $30 above competitor"),
        ("Lead sources", "source_conversion", "Conversion by lead source"),
        ("Filing types", "filing_type", "Conversion and revenue by filing type"),
        ("Follow-up calls", "contact_attempts", "Conversion by number of contact attempts"),
        ("Response time", "response_time", "Conversion by time to first call"),
        ("Teams", "team_performance", "Calling team performance"),
        ("Agents", "agent_leaderboard", "Agent leaderboard, latest season"),
        ("Lost feedback", "lost_feedback", "Why clients went to competitors"),
        ("Payments", "payment_methods", "Payment methods and processing fees"),
        ("Partner referrals", "partner_referrals", "Referral income from partner firms"),
        ("Monthly revenue", "monthly_revenue", "Monthly revenue"),
    ]
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        for sheet, key, _ in sheets:
            df = scenario if key is None else r[key]
            pretty(df).to_excel(xw, sheet_name=sheet, index=False)

    wb = load_workbook(path)
    for sheet, _, title in sheets:
        format_sheet(wb[sheet], title)

    ws = wb["Season KPIs"]
    ch = BarChart()
    ch.title, ch.y_axis.title = "Paid clients by season", "Paid clients"
    n = ws.max_row
    ch.add_data(Reference(ws, min_col=3, min_row=3, max_row=n), titles_from_data=True)
    ch.set_categories(Reference(ws, min_col=1, min_row=4, max_row=n))
    ch.height, ch.width = 7, 14
    ws.add_chart(ch, "B9")

    ws = wb["Monthly revenue"]
    lc = LineChart()
    lc.title, lc.y_axis.title = "Monthly revenue ($)", "$"
    n = ws.max_row
    lc.add_data(Reference(ws, min_col=2, min_row=3, max_row=n), titles_from_data=True)
    lc.set_categories(Reference(ws, min_col=1, min_row=4, max_row=n))
    lc.height, lc.width = 8, 20
    ws.add_chart(lc, "E3")
    wb.properties.creator = "Saianirudh Boorla"
    wb.properties.title = "Client Conversion Report"
    wb.save(path)
    return path


def main():
    results = run_all()
    with sqlite3.connect(DB) as con:
        scenario = pricing_scenario(con)
    results["pricing_scenario"] = scenario
    make_charts(results)
    path = build_excel(results, scenario)
    pd.set_option("display.width", 160)
    for name in ["season_kpis", "price_gap", "source_conversion", "response_time",
                 "team_performance", "lost_feedback", "payment_methods", "pricing_scenario"]:
        print(f"\n== {name} ==\n{results[name].to_string(index=False)}")
    print(f"\nExcel report: {path}")


if __name__ == "__main__":
    main()
