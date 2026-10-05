-- 04_offers.sql  ->  offers.csv, offer_prices.csv, offer_model_prices.csv
-- Labels: every carrier offer, every bid round, per-model bids. Carrier identity hashed.
-- Columns confirmed on DEV. Offer status codes (ALS_OFR package): CR.* = last action by the carrier, MF.* = by the
-- requester ("manufacturer"). Winner = MF.APR or CR.APR; both get an order via ALS_ORDERS.ORD_OFR_ID (OFR_ORD_ID is never set).
-- Bid rounds: OFP_SEQ 1 is normally the requester's published price copied into the negotiation, the carrier's first
-- bid is seq 2. Use bid_author, not seq, to pick carrier bids.

-- 4a. offers.csv : one row per (request, carrier offer)
SELECT f.ofr_id                                                  AS offer_id,
       f.ofr_trq_id                                              AS request_id,
       STANDARD_HASH(TO_CHAR(NVL(f.ofr_real_com_id, f.ofr_com_id)) || '&salt', 'SHA256') AS carrier_hash,
       f.ofr_status,
       f.ofr_submited_on                                         AS submitted_on,
       f.ofr_create_date                                         AS offer_created,
       f.ofr_modify_date                                         AS status_date,      -- last change, there is no dedicated status timestamp
       f.ofr_cancel_date                                         AS cancel_date,
       f.ofr_price_per_cargo                                     AS final_price_per_cargo, -- = last OFP round for ~87% of winners
       f.ofr_price_km                                            AS final_price_km,
       f.ofr_currency                                            AS currency,
       f.ofr_vehicle_qnty                                        AS offered_qty,
       f.ofr_date_from                                           AS offered_pickup_from,
       f.ofr_date_to                                             AS offered_pickup_to,
       f.ofr_pickup_time                                         AS offered_pickup_time_h,
       f.ofr_trip_time                                           AS offered_trip_time_h, -- no delivery date on the offer
       f.ofr_trip_type                                           AS trip_type,
       (SELECT COUNT(*) FROM als_offer_prices p WHERE p.ofp_ofr_id = f.ofr_id) AS n_price_rounds,
       o.n_orders,
       o.order_id,
       o.order_status,
       CASE WHEN f.ofr_status IN ('MF.APR', 'CR.APR') THEN 1 ELSE 0 END AS is_winner
  FROM als_offers  f
  JOIN als_requests r ON r.trq_id = f.ofr_trq_id
  LEFT JOIN (SELECT ord_ofr_id,
                    COUNT(*)                                                         AS n_orders,
                    MAX(ord_id)     KEEP (DENSE_RANK LAST ORDER BY ord_create_date, ord_id) AS order_id,
                    MAX(ord_status) KEEP (DENSE_RANK LAST ORDER BY ord_create_date, ord_id) AS order_status
               FROM als_orders
              WHERE ord_ofr_id IS NOT NULL
              GROUP BY ord_ofr_id) o ON o.ord_ofr_id = f.ofr_id
 WHERE r.trq_type = 'DLR'
   AND r.trq_submit_date >= DATE '2020-01-01'
 ORDER BY f.ofr_trq_id, f.ofr_id;

-- 4b. offer_prices.csv : one row per price round (negotiation history)
SELECT p.ofp_id                      AS offer_price_id,
       p.ofp_ofr_id                  AS offer_id,
       f.ofr_trq_id                  AS request_id,
       p.ofp_seq                     AS bid_seq,
       p.ofp_date                    AS bid_date,
       p.ofp_price_per_cargo         AS bid_price_per_cargo,
       p.ofp_price_km                AS bid_price_km,
       p.ofp_price_per_day           AS bid_price_per_day,
       CASE WHEN p.ofp_com_id IN (f.ofr_com_id, f.ofr_real_com_id) THEN 'CARRIER'
            ELSE 'REQUESTER' END     AS bid_author
  FROM als_offer_prices p
  JOIN als_offers   f ON f.ofr_id = p.ofp_ofr_id
  JOIN als_requests r ON r.trq_id = f.ofr_trq_id
 WHERE r.trq_type = 'DLR'
   AND r.trq_submit_date >= DATE '2020-01-01'
 ORDER BY f.ofr_trq_id, p.ofp_ofr_id, p.ofp_seq;

-- 4c. offer_model_prices.csv : per-car-model bids (same grain as the formula output)
SELECT pm.ofpm_id                    AS offer_model_price_id,
       pm.ofpm_ofp_id                AS offer_price_id,
       p.ofp_ofr_id                  AS offer_id,
       f.ofr_trq_id                  AS request_id,
       p.ofp_seq                     AS bid_seq,
       CASE WHEN p.ofp_com_id IN (f.ofr_com_id, f.ofr_real_com_id) THEN 'CARRIER'
            ELSE 'REQUESTER' END     AS bid_author,
       pm.ofpm_ppm_id                AS ppm_id,
       ppm.ppm_cm_id                 AS car_model_id,
       ppm.ppm_current_qnty          AS model_qty,
       pm.ofpm_price_per_vehicle     AS bid_price_per_vehicle
  FROM als_offer_price_per_model pm
  JOIN als_offer_prices     p   ON p.ofp_id   = pm.ofpm_ofp_id
  JOIN als_prices_per_model ppm ON ppm.ppm_id = pm.ofpm_ppm_id
  JOIN als_offers   f ON f.ofr_id = p.ofp_ofr_id
  JOIN als_requests r ON r.trq_id = f.ofr_trq_id
 WHERE r.trq_type = 'DLR'
   AND r.trq_submit_date >= DATE '2020-01-01'
 ORDER BY f.ofr_trq_id, p.ofp_ofr_id, p.ofp_seq, ppm.ppm_cm_id;
