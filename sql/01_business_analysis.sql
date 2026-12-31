-- The Invisible Customer | Step 6 | PostgreSQL 15+ and psql
-- From the project root, run after notebooks/01_Experiment_EDA_Cleaning.ipynb.
-- psql -X -h 127.0.0.1 -U invisible_owner -d invisible_customer -f sql/01_business_analysis.sql
-- Each row is a randomized assignment. The row number identifies a CSV row only.
-- Keep all assignments in the denominator, including non-visitors and non-buyers.
-- Source: https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html
\set ON_ERROR_STOP on
\pset pager off

BEGIN;
SET LOCAL search_path = pg_catalog, pg_temp;
SET LOCAL lock_timeout = '10s';
SET LOCAL statement_timeout = '120s';

DO $guard$
BEGIN
    IF current_database() <> 'invisible_customer' OR current_user <> 'invisible_owner'
       OR NOT EXISTS (
           SELECT FROM pg_database
           WHERE datname = current_database() AND pg_get_userbyid(datdba) = current_user
       ) THEN
        RAISE EXCEPTION 'Use database invisible_customer owned by login invisible_owner.';
    END IF;
END
$guard$;

CREATE SCHEMA IF NOT EXISTS marketing AUTHORIZATION invisible_owner;
CREATE TABLE IF NOT EXISTS marketing.assignments (
    source_row_id   integer PRIMARY KEY CHECK (source_row_id BETWEEN 1 AND 64000),
    recency         smallint NOT NULL CHECK (recency BETWEEN 1 AND 12),
    history_segment text NOT NULL CHECK (btrim(history_segment) <> ''),
    history_cents   integer NOT NULL CHECK (history_cents >= 0),
    mens            smallint NOT NULL CHECK (mens IN (0,1)),
    womens          smallint NOT NULL CHECK (womens IN (0,1)),
    area_type       text NOT NULL CHECK (area_type IN ('Urban','Suburban','Rural')),
    newbie          smallint NOT NULL CHECK (newbie IN (0,1)),
    channel         text NOT NULL CHECK (channel IN ('Web','Phone','Multichannel')),
    segment         text NOT NULL CHECK (segment IN ('No E-Mail','Mens E-Mail','Womens E-Mail')),
    visit           smallint NOT NULL CHECK (visit IN (0,1)),
    conversion      smallint NOT NULL CHECK (conversion IN (0,1)),
    spend_cents     integer NOT NULL CHECK (spend_cents >= 0),
    CHECK (conversion <= visit),
    CHECK ((conversion = 1) = (spend_cents > 0))
);

-- Client-side import. Check all 13 headers, including their order, before loading.
CREATE TEMP TABLE incoming (LIKE marketing.assignments INCLUDING ALL) ON COMMIT DROP;
\copy pg_temp.incoming FROM 'data/processed/hillstrom_clean.csv' WITH (FORMAT csv, HEADER MATCH, ENCODING 'UTF8')

-- Independent snapshot checks against the saved notebook. Dollar amounts are in cents.
DO $validate$
BEGIN
    IF EXISTS (
        WITH expected(segment, assigned, visitors, buyers, cents) AS (
            VALUES ('No E-Mail',21306,2262,122,1390833),
                   ('Mens E-Mail',21307,3894,267,3031169),
                   ('Womens E-Mail',21387,3238,189,2303811)
        ), actual AS (
            SELECT segment, COUNT(*) AS assigned, SUM(visit) AS visitors,
                   SUM(conversion) AS buyers, SUM(spend_cents) AS cents
            FROM pg_temp.incoming GROUP BY segment
        )
        SELECT FROM expected FULL JOIN actual USING (segment, assigned, visitors, buyers, cents)
        WHERE expected.segment IS NULL OR actual.segment IS NULL
    ) THEN
        RAISE EXCEPTION 'CSV totals disagree with notebook 01. Check the input and rerun the notebook.';
    END IF;
END
$validate$;

-- An identical rerun leaves the table untouched. Refuse to overwrite a different snapshot.
LOCK TABLE marketing.assignments IN SHARE ROW EXCLUSIVE MODE;
DO $load$
BEGIN
    IF NOT EXISTS (SELECT FROM marketing.assignments) THEN
        INSERT INTO marketing.assignments SELECT * FROM pg_temp.incoming;
        RAISE NOTICE 'LOADED 64,000 assignments';
    ELSE
        RAISE NOTICE 'Existing table found. Comparing all 13 fields.';
    END IF;
    IF EXISTS (
        SELECT FROM pg_temp.incoming i FULL JOIN marketing.assignments a USING (source_row_id)
        WHERE i.* IS DISTINCT FROM a.*
    ) THEN
        RAISE EXCEPTION 'Assignments differ from the CSV. Existing rows were preserved.';
    END IF;
END
$load$;

-- Keep unrounded values in views. Round only for display.
CREATE OR REPLACE VIEW marketing.campaign_summary AS
SELECT segment, COUNT(*) AS assigned, SUM(visit) AS visitors, SUM(conversion) AS buyers,
       SUM(spend_cents) AS sales_cents, AVG(visit) AS visit_rate,
       AVG(conversion) AS conversion_rate, AVG(spend_cents) / 100 AS revenue_per_customer
FROM marketing.assignments
GROUP BY segment;

CREATE OR REPLACE VIEW marketing.campaign_lift AS
SELECT t.segment, t.assigned, t.buyers, t.sales_cents,
       t.visit_rate - c.visit_rate AS visit_delta,
       t.conversion_rate - c.conversion_rate AS conversion_delta,
       t.conversion_rate / NULLIF(c.conversion_rate, 0) - 1 AS relative_lift,
       t.revenue_per_customer - c.revenue_per_customer AS revenue_delta_usd,
       t.assigned * c.conversion_rate AS baseline_buyers,
       t.assigned * c.revenue_per_customer AS baseline_revenue_usd
FROM marketing.campaign_summary t
CROSS JOIN marketing.campaign_summary c
WHERE c.segment = 'No E-Mail' AND t.segment <> c.segment;

-- These slices use only pre-campaign attributes. Compare with the matching control slice.
-- Each customer contributes to four different analyses. Never sum across dimensions.
CREATE OR REPLACE VIEW marketing.segment_lift AS
WITH slices AS (
    SELECT s.dimension, s.bucket, a.segment,
           COUNT(*) AS assigned, SUM(a.conversion) AS buyers,
           AVG(a.conversion) AS buy_rate, AVG(a.spend_cents) / 100 AS revenue_usd
    FROM marketing.assignments a
    CROSS JOIN LATERAL (VALUES
        ('tenure', CASE WHEN a.newbie = 1 THEN 'New' ELSE 'Existing' END),
        ('channel', a.channel),
        ('recency', CASE WHEN a.recency <= 3 THEN '01-03 months'
                         WHEN a.recency <= 6 THEN '04-06 months' ELSE '07-12 months' END),
        ('area', a.area_type)
    ) s(dimension, bucket)
    GROUP BY s.dimension, s.bucket, a.segment
)
SELECT t.dimension, t.bucket, t.segment,
       t.assigned AS email_n, c.assigned AS control_n,
       t.buyers AS email_buyers, c.buyers AS control_buyers,
       100 * (t.buy_rate - c.buy_rate) AS conversion_delta_pp,
       t.revenue_usd - c.revenue_usd AS revenue_delta_usd
FROM slices t JOIN slices c USING (dimension, bucket)
WHERE c.segment = 'No E-Mail' AND t.segment <> c.segment;

\echo Q01 | How many customers visited or purchased in each group?
SELECT segment, assigned, visitors, buyers, ROUND(100*visit_rate, 2) AS visit_pct,
       ROUND(100*conversion_rate, 3) AS conversion_pct,
       ROUND(sales_cents/100.0, 2) AS sales_usd,
       ROUND(revenue_per_customer, 4) AS usd_per_customer
FROM marketing.campaign_summary ORDER BY segment <> 'No E-Mail', segment;

\echo Q02 | How much did each rate change compared with no email?
-- pp = percentage points. Relative lift uses the control rate as denominator.
SELECT segment, ROUND(100*visit_delta, 3) AS visit_pp,
       ROUND(100*conversion_delta, 3) AS conversion_pp,
       ROUND(100*relative_lift, 2) AS relative_lift_pct,
       ROUND(1000*conversion_delta, 2) AS extra_buyers_per_1000,
       ROUND(revenue_delta_usd, 4) AS extra_usd_per_customer
FROM marketing.campaign_lift ORDER BY segment;

\echo Q03 | How much of the observed spend might have occurred without email?
-- Standardize the control mean to each treatment size. These are group estimates.
SELECT segment, ROUND(sales_cents/100.0, 2) AS observed_usd,
       ROUND(baseline_revenue_usd, 2) AS estimated_without_email_usd,
       ROUND(assigned*revenue_delta_usd, 2) AS estimated_extra_usd,
       ROUND(baseline_buyers, 1) AS expected_buyers_without_email,
       ROUND(assigned*conversion_delta, 1) AS estimated_extra_buyers
FROM marketing.campaign_lift ORDER BY segment;

\echo Q04 | Where did customers stop in the funnel?
-- Visitor conversion conditions on a post-assignment outcome. Use only for description.
SELECT segment, assigned-visitors AS no_visit, visitors-buyers AS visit_no_purchase,
       buyers, ROUND(100.0*buyers/NULLIF(visitors,0), 2) AS buyer_pct_of_visitors,
       ROUND(sales_cents/(100.0*NULLIF(buyers,0)), 2) AS usd_per_buyer
FROM marketing.campaign_summary ORDER BY segment <> 'No E-Mail', segment;

\echo Q05 | How would removing identical profiles change the purchase rate?
WITH marked AS (
    SELECT conversion, ROW_NUMBER() OVER (
        PARTITION BY recency, history_segment, history_cents, mens, womens, area_type,
                     newbie, channel, segment, visit, conversion, spend_cents
        ORDER BY source_row_id
    ) AS occurrence
    FROM marketing.assignments
)
SELECT COUNT(*) FILTER (WHERE occurrence > 1) AS rows_lost,
       SUM(conversion) FILTER (WHERE occurrence > 1) AS buyers_lost,
       ROUND(100*AVG(conversion), 4) AS actual_pct,
       ROUND(100*(AVG(conversion) FILTER (WHERE occurrence = 1)), 4) AS if_deduplicated_pct
FROM marked;

-- Q06-Q09 are exploratory. Low buyer counts can produce noisy subgroup estimates.
\echo Q06 | How do the results vary by customer tenure?
SELECT bucket, segment, email_n, control_n, email_buyers, control_buyers,
       ROUND(conversion_delta_pp, 3) AS delta_pp, ROUND(revenue_delta_usd, 3) AS extra_usd_per_customer
FROM marketing.segment_lift WHERE dimension = 'tenure' ORDER BY bucket, segment;

\echo Q07 | How do the results vary by previous purchase channel?
SELECT bucket, segment, email_n, control_n, email_buyers, control_buyers,
       ROUND(conversion_delta_pp, 3) AS delta_pp, ROUND(revenue_delta_usd, 3) AS extra_usd_per_customer
FROM marketing.segment_lift WHERE dimension = 'channel' ORDER BY bucket, segment;

\echo Q08 | Does time since the previous purchase matter?
SELECT bucket, segment, email_n, control_n, email_buyers, control_buyers,
       ROUND(conversion_delta_pp, 3) AS delta_pp, ROUND(revenue_delta_usd, 3) AS extra_usd_per_customer
FROM marketing.segment_lift WHERE dimension = 'recency' ORDER BY bucket, segment;

\echo Q09 | How do the estimates vary across area types?
SELECT bucket, segment, email_n, control_n, email_buyers, control_buyers,
       ROUND(conversion_delta_pp, 3) AS delta_pp, ROUND(revenue_delta_usd, 3) AS extra_usd_per_customer
FROM marketing.segment_lift WHERE dimension = 'area' ORDER BY bucket, segment;

\echo Q10 | What is the estimated break-even sending cost at different margins?
-- Illustrative contribution margins only. Excludes fixed costs, returns and long-term effects.
SELECT segment, margin_pct,
       ROUND(revenue_delta_usd * margin_pct / 100, 4) AS max_cost_usd_per_email
FROM marketing.campaign_lift CROSS JOIN (VALUES (20), (40), (60)) m(margin_pct)
ORDER BY segment, margin_pct;

DO $verify$
BEGIN
    IF (SELECT COUNT(*) FROM marketing.campaign_summary) <> 3
       OR (SELECT COUNT(*) FROM marketing.campaign_lift) <> 2
       OR (SELECT COUNT(*) FROM marketing.segment_lift) <> 22
       OR EXISTS (
           SELECT FROM marketing.segment_lift s
           JOIN marketing.campaign_lift l USING (segment)
           GROUP BY s.dimension, s.segment, l.assigned, l.buyers
           HAVING SUM(s.email_n) <> l.assigned OR SUM(s.control_n) <> 21306
               OR SUM(s.email_buyers) <> l.buyers OR SUM(s.control_buyers) <> 122
       ) THEN
        RAISE EXCEPTION 'Campaign or subgroup totals failed to reconcile.';
    END IF;
END
$verify$;

COMMIT;
\echo STEP 6 PASS | 64,000 rows | 9,394 visitors | 578 buyers | USD 67,258.13 | Q01-Q10
