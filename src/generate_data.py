# Creates synthetic lead and payment data for a US tax preparation firm
# (tax seasons 2021 to 2023). No real client data is used.
# Each lead gets a draft return and then either pays, goes to a competitor,
# stops replying or gets referred to a partner firm.
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
RAW = Path(__file__).resolve().parents[1] / "data" / "raw"

SEASONS = {2021: 3200, 2022: 6100, 2023: 9400}  # leads per tax season
SOURCES = {
    "Website": 0.34,
    "Social media": 0.22,
    "Client referral": 0.18,
    "Repeat client": 0.14,
    "Partner firm": 0.12,
}
SOURCE_EFFECT = {
    "Website": 0.0,
    "Social media": -0.35,
    "Client referral": 0.55,
    "Repeat client": 1.10,
    "Partner firm": 0.25,
}
FILING = {  # share, base price ($), price sd
    "Standard (1040)": (0.46, 150, 20),
    "Itemized deductions": (0.24, 220, 25),
    "Self-employed (Sch C)": (0.18, 320, 40),
    "Foreign income (2555/FBAR)": (0.12, 450, 55),
}
FILING_EFFECT = {
    "Standard (1040)": -0.15,
    "Itemized deductions": 0.05,
    "Self-employed (Sch C)": 0.10,
    "Foreign income (2555/FBAR)": 0.45,
}
STATES = ["CA", "TX", "NY", "NJ", "FL", "IL", "WA", "GA", "VA", "MA", "PA", "NC", "OH", "MI", "AZ"]
STATE_W = np.array([16, 13, 11, 8, 8, 6, 6, 5, 5, 5, 5, 4, 3, 3, 2], dtype=float)
TEAMS = {"Team A": 6, "Team B": 6, "Team C": 5, "Team D": 5}
PARTNERS = ["Harbor Tax Group", "Summit Filing Co", "BlueLedger Tax"]


def season_dates(rng, season, n):
    # most leads come in Jan to Apr, peak in March
    start = pd.Timestamp(f"{season}-01-02")
    days = np.clip(rng.gamma(shape=6.0, scale=11.0, size=n), 0, 125).astype(int)
    return start + pd.to_timedelta(days, unit="D")


def main():
    rng = np.random.default_rng(SEED)
    RAW.mkdir(parents=True, exist_ok=True)

    # agents
    agents = []
    for team, size in TEAMS.items():
        for i in range(size):
            agents.append(
                {
                    "agent_id": f"{team[-1]}{i + 1:02d}",
                    "team": team,
                    "skill": rng.normal(0, 0.28),
                }
            )
    agents = pd.DataFrame(agents)

    rows = []
    lead_no = 0
    for season, n in SEASONS.items():
        dates = season_dates(rng, season, n)
        source = rng.choice(list(SOURCES), size=n, p=list(SOURCES.values()))
        filing = rng.choice(list(FILING), size=n, p=[v[0] for v in FILING.values()])
        state = rng.choice(STATES, size=n, p=STATE_W / STATE_W.sum())
        agent_idx = rng.integers(0, len(agents), size=n)

        for k in range(n):
            lead_no += 1
            f = filing[k]
            _, base, sd = FILING[f]
            season_uplift = {2021: 0, 2022: 10, 2023: 20}[season]
            quoted = round(max(80, rng.normal(base + season_uplift, sd)), 0)

            # competitor price known for ~70% of leads (from client feedback)
            comp_known = rng.random() < 0.7
            competitor = round(quoted + rng.normal(-12, 38), 0) if comp_known else np.nan

            refund = max(0, rng.lognormal(mean=7.2, sigma=0.7))  # estimated refund $
            if f == "Foreign income (2555/FBAR)":
                refund *= 0.6
            attempts = int(np.clip(rng.poisson(2.4), 1, 7))
            hours_to_first_call = float(np.clip(rng.exponential(30), 1, 240))

            a = agents.iloc[agent_idx[k]]
            gap = 0.0 if np.isnan(competitor) else (quoted - competitor)

            # chance of paying (log-odds)
            z = -1.35
            z += SOURCE_EFFECT[source[k]] + FILING_EFFECT[f] + a["skill"]
            z += {2021: -0.15, 2022: 0.0, 2023: 0.12}[season]
            z += -0.028 * max(gap, 0) + 0.006 * min(gap, 0) * -1  # being more expensive hurts more
            z += -0.022 * max(gap - 30, 0)  # extra drop when more than $30 higher
            z += 0.18 * np.log1p(refund / 500)
            z += {1: -0.55, 2: 0.0, 3: 0.30, 4: 0.25, 5: 0.05, 6: -0.15, 7: -0.25}[attempts]
            z += -0.0055 * hours_to_first_call
            p_paid = 1 / (1 + np.exp(-z))

            if rng.random() < p_paid:
                outcome = "Paid"
            else:
                r = rng.random()
                if not np.isnan(competitor) and gap > 20 and r < 0.55:
                    outcome = "Lost - competitor"
                elif r < 0.28:
                    outcome = "Lost - competitor"
                elif r < 0.78:
                    outcome = "Lost - no response"
                else:
                    outcome = "Referred to partner"

            fb_pool = {
                "Paid": (["Happy with draft", "Good refund", "Fast service", "No feedback"],
                         [0.38, 0.27, 0.20, 0.15]),
                "Lost - competitor": (["Price too high", "Better refund elsewhere", "Slow response", "Trust/brand"],
                                      [0.48, 0.22, 0.18, 0.12]),
                "Lost - no response": (["No feedback"], [1.0]),
                "Referred to partner": (["Price too high", "Needs in-person service", "Complex case"],
                                        [0.55, 0.25, 0.20]),
            }[outcome]
            feedback = rng.choice(fb_pool[0], p=fb_pool[1])

            lead_date = dates[k]
            draft_date = lead_date + pd.Timedelta(days=int(rng.integers(2, 9)))
            decision_days = int(np.clip(rng.gamma(2.2, 4.0), 1, 45))

            rows.append(
                {
                    "lead_id": f"L{lead_no:06d}",
                    "season": season,
                    "lead_date": lead_date.date(),
                    "source": source[k],
                    "state": state[k],
                    "filing_type": f,
                    "team": a["team"],
                    "agent_id": a["agent_id"],
                    "hours_to_first_call": round(hours_to_first_call, 1),
                    "contact_attempts": attempts,
                    "draft_sent_date": draft_date.date(),
                    "estimated_refund_usd": round(refund, 2),
                    "quoted_price_usd": quoted,
                    "competitor_price_usd": competitor,
                    "outcome": outcome,
                    "decision_date": (draft_date + pd.Timedelta(days=decision_days)).date(),
                    "feedback_category": feedback,
                    "partner_firm": rng.choice(PARTNERS) if outcome == "Referred to partner" else None,
                }
            )

    leads = pd.DataFrame(rows)

    # payments (paid clients + partner referral fees)
    pay_rows = []
    pid = 0
    methods = ["PayPal", "Card", "Bank transfer", "Zelle"]
    method_p = [0.46, 0.27, 0.15, 0.12]
    fee_rate = {"PayPal": 0.0349, "Card": 0.029, "Bank transfer": 0.0, "Zelle": 0.0}
    for r in leads.itertuples():
        if r.outcome == "Paid":
            pid += 1
            m = rng.choice(methods, p=method_p)
            discount = rng.choice([0, 0, 0, 10, 15, 20])
            amount = max(60.0, r.quoted_price_usd - discount)
            pay_rows.append(
                {
                    "payment_id": f"P{pid:06d}",
                    "lead_id": r.lead_id,
                    "payment_date": pd.Timestamp(r.decision_date).date(),
                    "payment_type": "Client fee",
                    "method": m,
                    "amount_usd": amount,
                    "processing_fee_usd": round(amount * fee_rate[m] + (0.49 if m == "PayPal" else 0), 2),
                }
            )
        elif r.outcome == "Referred to partner" and rng.random() < 0.42:
            pid += 1
            amount = float(rng.choice([25, 30, 40]))
            pay_rows.append(
                {
                    "payment_id": f"P{pid:06d}",
                    "lead_id": r.lead_id,
                    "payment_date": (pd.Timestamp(r.decision_date) + pd.Timedelta(days=30)).date(),
                    "payment_type": "Partner referral fee",
                    "method": "Bank transfer",
                    "amount_usd": amount,
                    "processing_fee_usd": 0.0,
                }
            )
    payments = pd.DataFrame(pay_rows)

    # add some real-world mess for the cleaning step
    messy = leads.copy()
    idx = rng.choice(messy.index, size=120, replace=False)
    messy.loc[idx[:40], "source"] = messy.loc[idx[:40], "source"].str.upper()
    messy.loc[idx[40:80], "state"] = messy.loc[idx[40:80], "state"].str.lower() + " "
    messy.loc[idx[80:], "quoted_price_usd"] = np.nan
    dupes = messy.sample(60, random_state=SEED)
    messy = pd.concat([messy, dupes]).sample(frac=1, random_state=SEED).reset_index(drop=True)

    messy.to_csv(RAW / "leads.csv", index=False)
    payments.to_csv(RAW / "payments.csv", index=False)
    agents[["agent_id", "team"]].to_csv(RAW / "agents.csv", index=False)
    print(f"leads: {len(messy):,} rows (incl. 60 duplicates)  payments: {len(payments):,}  agents: {len(agents)}")


if __name__ == "__main__":
    main()
