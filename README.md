# Tax Client Conversion and Pricing Analysis

I worked as a Data Analyst at a US tax services firm for just over 3 years. A big part of my job was tracking leads after we sent them a draft return: did they pay us, go to another firm, or stop replying? I also made the yearly client and revenue reports for my manager in Power BI, Tableau and Excel, and compared our prices with other firms.

This project rebuilds that kind of analysis using Python and SQL.

The data here is synthetic. I wrote a script (`src/generate_data.py`) that creates it, so no real client data is used. I based the structure on how our process worked: leads are split between calling teams, every lead gets a draft, and the outcome is paid, lost to a competitor, no response, or referred to a partner firm.

## Questions I wanted to answer

1. How many leads turned into paying clients each season, and is it getting better?
2. How much does our price compared to competitors affect whether a client pays?
3. Which lead sources and calling teams convert best?
4. Does the number of follow up calls or how fast we call matter?
5. How much revenue do we make, how much do we lose in payment fees, and what do partner referrals bring in?

## Tools

Python (pandas, matplotlib, openpyxl), SQL (SQLite), Excel, Docker, Git

## Results

| Season | Leads | Paid clients | Conversion | Client revenue | Growth in paid clients |
|---|---|---|---|---|---|
| 2021 | 3,200 | 592 | 18.5% | $140k | |
| 2022 | 6,100 | 1,236 | 20.3% | $302k | 109% |
| 2023 | 9,400 | 2,182 | 23.2% | $566k | 77% |

What I found:

- Price is the main reason we lose clients. When our quote was cheaper than the competitor, around 27 to 31% of leads paid. When we were $31 to $60 higher, only 8% paid, and above $60 it was under 2%. In feedback from lost clients, "price too high" came up in about half of the cases.
- If quotes that were more than $30 above the competitor had been brought down to $30 above, I estimate we would have won around 200 more clients and about $46k more revenue in 2023.
- 3 follow up calls worked best (28.8% conversion). With only 1 call it was 14.6%, and after 4 calls it starts going down.
- Calling quickly helps. Leads called within 12 hours converted at 23.7% compared to 14.5% when the first call took more than 4 days.
- Repeat clients (37.9%) and referrals from existing clients (26.5%) convert the best. Social media leads convert the worst (13.0%).
- PayPal fees came to about $17.6k, around 3.7% of what was paid through PayPal. Bank transfer and Zelle have no fees.
- Referring clients we couldn't keep to partner firms brought in about $42k in referral fees.

![Paid clients by season](outputs/charts/01_paid_clients_by_season.png)

![Conversion by price gap](outputs/charts/03_price_gap_conversion.png)

![Conversion by follow up calls](outputs/charts/04_contact_attempts.png)

![Conversion by lead source](outputs/charts/05_source_conversion.png)

![Monthly revenue](outputs/charts/06_monthly_revenue.png)

## What I would suggest to the business

- Stay within $30 of a known competitor price, especially for standard and itemized returns.
- Make 3 follow up calls the standard, with the first call within 12 hours.
- Offer existing clients something for referrals, since those leads convert twice as well as social media.
- Encourage clients to pay by bank transfer or Zelle where possible.
- Keep the partner referral arrangement going, because it earns money from clients we would lose anyway.

## How the project works

1. `src/generate_data.py` creates the raw files in `data/raw/` (leads, payments, agents). I added some messy data on purpose, like duplicate rows, mixed capital letters, extra spaces and missing prices, so the cleaning step has something to fix.
2. `src/clean.py` removes duplicates, fixes the text, fills missing prices with the median for that filing type and season, adds a few calculated columns, and loads everything into a SQLite database.
3. `sql/analysis_queries.sql` has 13 queries for the analysis (CTEs, window functions, CASE groupings).
4. `src/analysis.py` runs the queries, makes the charts, works out the pricing scenario and creates the Excel report in `outputs/reports/`. The report has 14 sheets, one for each area, with a couple of charts in Excel.

## How to run it

```bash
pip install -r requirements.txt
python run_pipeline.py
```

Or with Docker:

```bash
docker build -t tax-conversion .
docker run --rm -v "$(pwd)/outputs:/app/outputs" tax-conversion
```

## Folder structure

```
data/raw/                  input data
sql/analysis_queries.sql   SQL queries
src/generate_data.py       creates the data
src/clean.py               cleaning and loading into SQLite
src/analysis.py            queries, charts and Excel report
outputs/charts/            charts
outputs/reports/           Excel report
run_pipeline.py            runs everything in order
```

Saianirudh Boorla
[LinkedIn](https://www.linkedin.com/in/sai-anirudh-boorla-17a110142/)
