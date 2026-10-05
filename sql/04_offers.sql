-- 04_offers.sql  ->  offers.csv, offer_prices.csv, offer_model_prices.csv
-- Labels: every carrier offer, every bid round, per-model bids. Carrier identity hashed.
-- Confirmed: OFR_STATUS, OFP_PRICE_PER_CARGO, OFP_PRICE_KM, OFP_SEQ, OFP_DATE.  "-- ?" = inferred.

-- 4a. offers.csv : one row per (request, carrier offer)
SELECT f.ofr_id                                                  AS offer_id,        -- ?
       f.trq_id                                                  AS request_id,      -- ?
       STANDARD_HASH(TO_CHAR(f.com_id) || '&salt', 'SHA256')     AS carrier_hash,    -- ?
       f.ofr_status,
       f.ofr_created                                             AS offer_created,   -- ?
       f.ofr_status_date                                         AS status_date,     -- ?
       f.ofr_price_per_cargo                                     AS final_price_per_cargo, -- ? final agreed price if stored on the offer
       f.ofr_currency                                            AS currency,        -- ?
       f.ofr_date_from                                           AS offered_pickup_from,   -- ?
       f.ofr_date_to                                             AS offered_pickup_to,     -- ?
       f.ofr_delivery_date                                       AS offered_delivery,      -- ?
       CASE WHEN f.ofr_status = 'CR.APR' THEN 1 ELSE 0 END       AS is_winner
  FROM als_offers  f
  JOIN als_requests r ON r.trq_id = f.trq_id                      -- ?
  JOIN als_orders   o ON o.ord_id = r.ord_id                      -- ?
 WHERE o.ord_type = 'DLR'
   AND r.trq_submit_date >= DATE '2020-01-01'
 ORDER BY f.trq_id, f.ofr_id;

-- 4b. offer_prices.csv : one row per bid round (negotiation history)
SELECT p.ofp_id                      AS offer_price_id,   -- ?
       p.ofr_id                      AS offer_id,         -- ?
       f.trq_id                      AS request_id,       -- ?
       p.ofp_seq                     AS bid_seq,
       p.ofp_date                    AS bid_date,
       p.ofp_price_per_cargo         AS bid_price_per_cargo,
       p.ofp_price_km                AS bid_price_km,
       p.ofp_author_type             AS bid_author,       -- ? carrier vs. dealer/ALCS counter-offer, if stored
       p.ofp_status                  AS bid_status        -- ?
  FROM als_offer_prices p
  JOIN als_offers   f ON f.ofr_id = p.ofr_id                      -- ?
  JOIN als_requests r ON r.trq_id = f.trq_id                      -- ?
  JOIN als_orders   o ON o.ord_id = r.ord_id                      -- ?
 WHERE o.ord_type = 'DLR'
   AND r.trq_submit_date >= DATE '2020-01-01'
 ORDER BY f.trq_id, p.ofr_id, p.ofp_seq;

-- 4c. offer_model_prices.csv : per-car-model bids (same grain as the formula output)
SELECT pm.opm_id                     AS offer_model_price_id, -- ?
       pm.ofp_id                     AS offer_price_id,       -- ?
       p.ofr_id                      AS offer_id,             -- ?
       f.trq_id                      AS request_id,           -- ?
       pm.ppm_id                     AS ppm_id,               -- ? link to ALS_PRICES_PER_MODEL row
       pm.cm_id                      AS car_model_id,         -- ?
       pm.opm_price_per_vehicle      AS bid_price_per_vehicle,-- ?
       pm.opm_qnty                   AS model_qty             -- ?
  FROM als_offer_price_per_model pm
  JOIN als_offer_prices p ON p.ofp_id = pm.ofp_id                 -- ?
  JOIN als_offers   f ON f.ofr_id = p.ofr_id                      -- ?
  JOIN als_requests r ON r.trq_id = f.trq_id                      -- ?
  JOIN als_orders   o ON o.ord_id = r.ord_id                      -- ?
 WHERE o.ord_type = 'DLR'
   AND r.trq_submit_date >= DATE '2020-01-01'
 ORDER BY f.trq_id, p.ofr_id, pm.ofp_id;
