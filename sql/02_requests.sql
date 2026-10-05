-- 02_requests.sql  ->  data/raw/requests.csv
-- One row per dealer request. Grain of the acceptance model (target J) and the key for everything else.
-- Identities hashed with &salt. Locations reduced to country + zip2.
-- Confirmed: ORD_TYPE, TRQ_STATUS, TRQ_SUBMIT_DATE, TRQ_DATE_FROM, SRT_LENGTH_KM.  "-- ?" = inferred.

SELECT r.trq_id                                                      AS request_id,        -- ?
       o.ord_id                                                      AS order_id,          -- ?
       r.crg_id                                                      AS cargo_id,          -- ?
       STANDARD_HASH(TO_CHAR(o.com_id) || '&salt', 'SHA256')         AS dealer_hash,       -- ? ordering company
       r.trq_status,
       o.ord_status                                                  AS order_status,      -- ?
       r.trq_submit_date                                             AS submit_date,
       r.trq_date_from                                               AS pickup_from,
       r.trq_date_to                                                 AS pickup_to,         -- ?
       r.trq_delivery_date_from                                      AS delivery_from,     -- ?
       r.trq_delivery_date_to                                        AS delivery_to,       -- ?
       r.trq_expiry_date                                             AS expiry_date,       -- ? when the public request stops accepting bids
       o.ord_pickup_within_days                                      AS pickup_within_days,-- ? drives the hurry coefficient
       r.trq_is_public                                               AS is_public,         -- ?
       r.trq_show_price                                              AS show_price,        -- ? anchoring flag: did carriers see the price?
       r.trq_show_qnty                                               AS show_qnty,         -- ?
       r.trq_price_type                                              AS price_type,        -- ?
       r.trq_price                                                   AS published_price,   -- ? total formula price shown to carriers
       r.trq_currency                                                AS currency,          -- ?
       o.ord_total_price                                             AS order_total_price, -- ? estimate_price_full total at submit
       c.crg_qnty                                                    AS vehicle_qty,       -- ?
       c.crg_load_factor                                             AS load_factor,       -- ?
       c.crg_depends_on_lf                                           AS depends_on_lf,     -- ?
       r.srt_id                                                      AS route_id,          -- ?
       NVL(r.trq_distance, s.srt_length_km)                          AS distance_km,       -- ? supplied vs. simple-route length
       s.srt_length_km                                               AS route_length_km,
       lf.loc_country_code                                           AS from_country,      -- ?
       SUBSTR(lf.loc_zip, 1, 2)                                      AS from_zip2,         -- ?
       ROUND(lf.loc_lat, 1)                                          AS from_lat,          -- ? drop if absent
       ROUND(lf.loc_lon, 1)                                          AS from_lon,          -- ?
       lt.loc_country_code                                           AS to_country,        -- ?
       SUBSTR(lt.loc_zip, 1, 2)                                      AS to_zip2,           -- ?
       ROUND(lt.loc_lat, 1)                                          AS to_lat,            -- ?
       ROUND(lt.loc_lon, 1)                                          AS to_lon,            -- ?
       CASE WHEN lf.loc_country_code = lt.loc_country_code THEN 1 ELSE 0 END AS is_domestic,
       r.trq_date_from - r.trq_submit_date                           AS lead_time_days,
       TO_CHAR(r.trq_submit_date, 'D')                               AS submit_weekday,
       TO_CHAR(r.trq_submit_date, 'IW')                              AS submit_isoweek
  FROM als_requests r
  JOIN als_orders    o  ON o.ord_id  = r.ord_id                      -- ?
  JOIN als_cargos    c  ON c.crg_id  = r.crg_id                      -- ?
  LEFT JOIN als_locations lf ON lf.loc_id = c.crg_loc_from_id         -- ?
  LEFT JOIN als_locations lt ON lt.loc_id = c.crg_loc_to_id           -- ?
  LEFT JOIN als_simple_routes s ON s.srt_id = r.srt_id                -- ?
 WHERE o.ord_type = 'DLR'
   AND r.trq_submit_date >= DATE '2020-01-01'
 ORDER BY r.trq_submit_date, r.trq_id;
