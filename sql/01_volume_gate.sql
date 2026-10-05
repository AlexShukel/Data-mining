-- 01_volume_gate.sql  (Phase 0 gate)
-- How many dealer requests exist, how many got at least one bid, how many cleared, by year.
-- Rule of thumb from the analysis note: below ~20-30k requests with a bid, re-tune the formula instead of fitting a model.
-- Confirmed columns: ORD_TYPE, TRQ_STATUS, TRQ_SUBMIT_DATE, OFR_STATUS.  "-- ?" = inferred from naming convention.

WITH dlr_req AS (
  SELECT r.trq_id,                                   -- ?
         r.trq_status,
         r.trq_submit_date,
         r.trq_price,                                -- ? published price
         o.ord_id                                    -- ?
    FROM als_requests r
    JOIN als_orders   o ON o.ord_id = r.ord_id       -- ? join key; may go through ALS_CARGOS.CRG_ID instead
   WHERE o.ord_type = 'DLR'
     AND r.trq_submit_date >= DATE '2020-01-01'
),
bids AS (
  SELECT f.trq_id,                                   -- ?
         COUNT(*)                                            AS n_offers,
         COUNT(DISTINCT f.com_id)                            AS n_carriers,     -- ?
         SUM(CASE WHEN f.ofr_status = 'CR.APR' THEN 1 ELSE 0 END) AS n_approved,
         SUM(CASE WHEN f.ofr_status = 'CR.NEG' THEN 1 ELSE 0 END) AS n_negotiated
    FROM als_offers f
   GROUP BY f.trq_id
)
SELECT EXTRACT(YEAR FROM d.trq_submit_date)                        AS yr,
       COUNT(*)                                                    AS requests,
       SUM(CASE WHEN d.trq_price IS NOT NULL THEN 1 ELSE 0 END)   AS with_published_price,
       SUM(CASE WHEN b.n_offers > 0 THEN 1 ELSE 0 END)            AS with_any_bid,
       SUM(CASE WHEN b.n_approved > 0 THEN 1 ELSE 0 END)          AS cleared,
       SUM(CASE WHEN d.trq_status = 'CAN' AND NVL(b.n_approved,0) = 0 THEN 1 ELSE 0 END) AS cancelled_no_winner,
       ROUND(AVG(b.n_offers), 2)                                   AS avg_offers_per_request,
       ROUND(AVG(b.n_carriers), 2)                                 AS avg_carriers_per_request
  FROM dlr_req d
  LEFT JOIN bids b ON b.trq_id = d.trq_id
 GROUP BY EXTRACT(YEAR FROM d.trq_submit_date)
 ORDER BY yr;

-- Do the persisted formula estimates exist for these requests? (needed for the backtest join)
SELECT EXTRACT(YEAR FROM d.trq_submit_date) AS yr,
       COUNT(DISTINCT d.trq_id)             AS requests,
       COUNT(DISTINCT p.crg_id)             AS requests_with_ppm
  FROM dlr_req d
  JOIN als_requests r ON r.trq_id = d.trq_id
  LEFT JOIN als_prices_per_model p ON p.crg_id = r.crg_id   -- ? request -> cargo key
 GROUP BY EXTRACT(YEAR FROM d.trq_submit_date)
 ORDER BY yr;
