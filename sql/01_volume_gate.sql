-- 01_volume_gate.sql  (Phase 0 gate)
-- How many dealer requests exist, how many got at least one bid, how many cleared, by year.
-- Rule of thumb from the analysis note: below ~20-30k requests with a bid, re-tune the formula instead of fitting a model.
-- Columns confirmed on DEV (sql/out/discovery.md, ALS_TRQ / ALS_OFR package constants).
-- Dealer request = ALS_REQUESTS.TRQ_TYPE = 'DLR' (ALS_TRQ.cn_type_dealer). ORD_TYPE = 'DLR' is the dealer's own
-- fixed-price order, which is deleted when the dealer turns it into a public request (ALS_ORD_DLR.submit_request_from_order).
-- Winning offer = OFR_STATUS 'MF.APR' (requester approved the carrier's price) or 'CR.APR' (carrier approved the requester's counter).

-- 1a. Dealer requests by year
WITH req AS (
  SELECT r.trq_id,
         r.trq_status,
         r.trq_submit_date,
         r.trq_price_per_cargo                                       -- formula total, set only for price type TRQ
    FROM als_requests r
   WHERE r.trq_type = 'DLR'
     AND r.trq_submit_date >= DATE '2020-01-01'
),
ppm AS (                                                             -- formula per-model prices persisted on the request cargo
  SELECT c.crg_trq_id AS trq_id, COUNT(*) AS n_ppm
    FROM als_cargos c
    JOIN als_prices_per_model p ON p.ppm_crg_id = c.crg_id
   GROUP BY c.crg_trq_id
),
bids AS (
  SELECT f.ofr_trq_id                                                         AS trq_id,
         COUNT(*)                                                             AS n_offers,
         COUNT(DISTINCT NVL(f.ofr_real_com_id, f.ofr_com_id))                 AS n_carriers,
         SUM(CASE WHEN f.ofr_status IN ('MF.APR', 'CR.APR') THEN 1 ELSE 0 END) AS n_approved,
         SUM(CASE WHEN f.ofr_status IN ('MF.NEG', 'CR.NEG') THEN 1 ELSE 0 END) AS n_negotiating
    FROM als_offers f
   WHERE f.ofr_status <> 'NEW'                                       -- drafts
   GROUP BY f.ofr_trq_id
)
SELECT EXTRACT(YEAR FROM d.trq_submit_date)                                       AS yr,
       COUNT(*)                                                                   AS requests,
       SUM(CASE WHEN d.trq_price_per_cargo IS NOT NULL OR p.n_ppm > 0 THEN 1 ELSE 0 END) AS with_published_price,
       SUM(CASE WHEN p.n_ppm > 0 THEN 1 ELSE 0 END)                               AS with_ppm,
       SUM(CASE WHEN b.n_offers > 0 THEN 1 ELSE 0 END)                            AS with_any_bid,
       SUM(CASE WHEN b.n_approved > 0 THEN 1 ELSE 0 END)                          AS cleared,
       SUM(CASE WHEN d.trq_status = 'CAN' AND NVL(b.n_approved, 0) = 0 THEN 1 ELSE 0 END) AS cancelled_no_winner,
       SUM(CASE WHEN d.trq_status IN ('SUB', 'OFF') THEN 1 ELSE 0 END)            AS still_open,
       ROUND(AVG(b.n_offers), 2)                                                  AS avg_offers_per_bid_request,
       ROUND(AVG(b.n_carriers), 2)                                                AS avg_carriers_per_bid_request
  FROM req d
  LEFT JOIN ppm  p ON p.trq_id = d.trq_id
  LEFT JOIN bids b ON b.trq_id = d.trq_id
 GROUP BY EXTRACT(YEAR FROM d.trq_submit_date)
 ORDER BY yr;

-- 1b. Context: same counts for every request type (STD = standard spot request, CON = call-off under a contract, ...)
WITH req AS (
  SELECT r.trq_id, r.trq_type, r.trq_submit_date
    FROM als_requests r
   WHERE r.trq_submit_date >= DATE '2020-01-01'
),
ppm AS (
  SELECT c.crg_trq_id AS trq_id, COUNT(*) AS n_ppm
    FROM als_cargos c
    JOIN als_prices_per_model p ON p.ppm_crg_id = c.crg_id
   GROUP BY c.crg_trq_id
),
bids AS (
  SELECT f.ofr_trq_id AS trq_id,
         COUNT(*)     AS n_offers,
         SUM(CASE WHEN f.ofr_status IN ('MF.APR', 'CR.APR') THEN 1 ELSE 0 END) AS n_approved
    FROM als_offers f
   WHERE f.ofr_status <> 'NEW'
   GROUP BY f.ofr_trq_id
)
SELECT d.trq_type,
       EXTRACT(YEAR FROM d.trq_submit_date)              AS yr,
       COUNT(*)                                          AS requests,
       SUM(CASE WHEN p.n_ppm > 0 THEN 1 ELSE 0 END)      AS with_ppm,
       SUM(CASE WHEN b.n_offers > 0 THEN 1 ELSE 0 END)   AS with_any_bid,
       SUM(CASE WHEN b.n_approved > 0 THEN 1 ELSE 0 END) AS cleared
  FROM req d
  LEFT JOIN ppm  p ON p.trq_id = d.trq_id
  LEFT JOIN bids b ON b.trq_id = d.trq_id
 GROUP BY d.trq_type, EXTRACT(YEAR FROM d.trq_submit_date)
 ORDER BY d.trq_type, yr;
