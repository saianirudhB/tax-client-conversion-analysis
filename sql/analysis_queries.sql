-- SQL queries for the analysis (SQLite)
-- each query has a "-- name:" line so analysis.py can find it

-- name: season_kpis
-- leads, paid clients, conversion, revenue and growth for each season
WITH s AS (
    SELECT l.season,
           COUNT(*)                                   AS leads,
           SUM(l.is_paid)                             AS paid_clients,
           ROUND(100.0 * AVG(l.is_paid), 1)           AS conversion_pct
    FROM leads l
    GROUP BY l.season
),
r AS (
    SELECT l.season,
           ROUND(SUM(CASE WHEN p.payment_type = 'Client fee' THEN p.amount_usd ELSE 0 END), 0)           AS client_revenue_usd,
           ROUND(SUM(CASE WHEN p.payment_type = 'Partner referral fee' THEN p.amount_usd ELSE 0 END), 0) AS referral_revenue_usd,
           ROUND(SUM(p.processing_fee_usd), 0)                                                         AS processing_fees_usd
    FROM payments p
    JOIN leads l ON l.lead_id = p.lead_id
    GROUP BY l.season
)
SELECT s.*,
       r.client_revenue_usd,
       r.referral_revenue_usd,
       r.client_revenue_usd + r.referral_revenue_usd - r.processing_fees_usd AS net_revenue_usd,
       ROUND(1.0 * r.client_revenue_usd / s.paid_clients, 0)                 AS avg_fee_usd,
       ROUND(100.0 * (s.paid_clients - LAG(s.paid_clients) OVER (ORDER BY s.season))
             / LAG(s.paid_clients) OVER (ORDER BY s.season), 1)              AS paid_client_growth_pct
FROM s JOIN r ON r.season = s.season
ORDER BY s.season;

-- name: funnel
-- outcome of leads in each season
SELECT season,
       outcome,
       COUNT(*)                                                                  AS leads,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY season), 1)     AS pct_of_season
FROM leads
GROUP BY season, outcome
ORDER BY season, leads DESC;

-- name: price_gap
-- Conversion by how our quote compares to the competitor's quote.
SELECT CASE
           WHEN price_gap_usd <= -20 THEN '1. $20+ cheaper'
           WHEN price_gap_usd <= 0   THEN '2. $0-20 cheaper'
           WHEN price_gap_usd <= 15  THEN '3. $1-15 higher'
           WHEN price_gap_usd <= 30  THEN '4. $16-30 higher'
           WHEN price_gap_usd <= 60  THEN '5. $31-60 higher'
           ELSE                           '6. $60+ higher'
       END                                   AS price_gap_band,
       COUNT(*)                              AS leads,
       ROUND(100.0 * AVG(is_paid), 1)        AS conversion_pct,
       ROUND(100.0 * AVG(outcome = 'Lost - competitor'), 1) AS lost_to_competitor_pct
FROM leads
WHERE competitor_price_usd IS NOT NULL
GROUP BY price_gap_band
ORDER BY price_gap_band;

-- name: source_conversion
SELECT source,
       COUNT(*)                         AS leads,
       SUM(is_paid)                     AS paid_clients,
       ROUND(100.0 * AVG(is_paid), 1)   AS conversion_pct
FROM leads
GROUP BY source
ORDER BY conversion_pct DESC;

-- name: filing_type
SELECT l.filing_type,
       COUNT(*)                                      AS leads,
       ROUND(100.0 * AVG(l.is_paid), 1)              AS conversion_pct,
       ROUND(AVG(l.quoted_price_usd), 0)             AS avg_quote_usd,
       ROUND(SUM(CASE WHEN p.payment_type = 'Client fee' THEN p.amount_usd ELSE 0 END), 0) AS client_revenue_usd
FROM leads l
LEFT JOIN payments p ON p.lead_id = l.lead_id
GROUP BY l.filing_type
ORDER BY client_revenue_usd DESC;

-- name: contact_attempts
SELECT contact_attempts,
       COUNT(*)                         AS leads,
       ROUND(100.0 * AVG(is_paid), 1)   AS conversion_pct
FROM leads
GROUP BY contact_attempts
ORDER BY contact_attempts;

-- name: response_time
SELECT CASE
           WHEN hours_to_first_call <= 12 THEN '1. Within 12h'
           WHEN hours_to_first_call <= 24 THEN '2. 12-24h'
           WHEN hours_to_first_call <= 48 THEN '3. 24-48h'
           WHEN hours_to_first_call <= 96 THEN '4. 2-4 days'
           ELSE                                '5. Over 4 days'
       END                              AS first_call_band,
       COUNT(*)                         AS leads,
       ROUND(100.0 * AVG(is_paid), 1)   AS conversion_pct
FROM leads
GROUP BY first_call_band
ORDER BY first_call_band;

-- name: team_performance
SELECT team,
       COUNT(*)                                    AS leads,
       SUM(is_paid)                                AS paid_clients,
       ROUND(100.0 * AVG(is_paid), 1)              AS conversion_pct,
       ROUND(AVG(hours_to_first_call), 1)          AS avg_hours_to_first_call
FROM leads
GROUP BY team
ORDER BY conversion_pct DESC;

-- name: agent_leaderboard
-- agents ranked by conversion in the latest season (at least 150 leads)
SELECT agent_id,
       team,
       COUNT(*)                                          AS leads,
       SUM(is_paid)                                      AS paid_clients,
       ROUND(100.0 * AVG(is_paid), 1)                    AS conversion_pct,
       RANK() OVER (ORDER BY AVG(is_paid) DESC)          AS rank_in_season
FROM leads
WHERE season = (SELECT MAX(season) FROM leads)
GROUP BY agent_id, team
HAVING COUNT(*) >= 150
ORDER BY rank_in_season;

-- name: lost_feedback
SELECT feedback_category,
       COUNT(*)                                                       AS lost_leads,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)             AS pct
FROM leads
WHERE outcome = 'Lost - competitor'
GROUP BY feedback_category
ORDER BY lost_leads DESC;

-- name: monthly_revenue
SELECT substr(p.payment_date, 1, 7)               AS month,
       ROUND(SUM(p.amount_usd), 0)                AS revenue_usd,
       COUNT(*)                                   AS payments
FROM payments p
GROUP BY month
ORDER BY month;

-- name: payment_methods
SELECT method,
       COUNT(*)                                             AS payments,
       ROUND(SUM(amount_usd), 0)                            AS revenue_usd,
       ROUND(SUM(processing_fee_usd), 0)                    AS fees_usd,
       ROUND(100.0 * SUM(processing_fee_usd) / SUM(amount_usd), 2) AS fee_pct
FROM payments
WHERE payment_type = 'Client fee'
GROUP BY method
ORDER BY revenue_usd DESC;

-- name: partner_referrals
SELECT l.partner_firm,
       COUNT(*)                                                   AS leads_referred,
       COUNT(p.payment_id)                                        AS fees_received,
       ROUND(COALESCE(SUM(p.amount_usd), 0), 0)                   AS referral_revenue_usd
FROM leads l
LEFT JOIN payments p ON p.lead_id = l.lead_id AND p.payment_type = 'Partner referral fee'
WHERE l.outcome = 'Referred to partner'
GROUP BY l.partner_firm
ORDER BY referral_revenue_usd DESC;
