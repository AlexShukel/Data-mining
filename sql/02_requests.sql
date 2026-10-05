-- 02_requests.sql  ->  data/raw/requests.csv
-- One row per dealer request. Grain of the acceptance model (target J) and the key for everything else.
-- Identities hashed with &salt. Locations reduced to country + zip2 + lat/lon rounded to 0.1 deg (city-level LOC point).
-- Columns confirmed on DEV. A DLR request has exactly one cargo (ALS_ORD_DLR.new_request_from_order) and no TRQ_ORD_ID;
-- the order(s) created when a carrier wins point back via ALS_ORDERS.ORD_TRQ_ID.
-- Published price: price type VEH -> sum of PPM per-vehicle prices (shown to carriers, TRQ_SHOW_PRICE = 'Y');
--                  price type TRQ -> TRQ_PRICE_PER_CARGO (no PPM rows).

SELECT r.trq_id                                                         AS request_id,
       c.crg_id                                                         AS cargo_id,
       STANDARD_HASH(TO_CHAR(NVL(r.trq_real_com_id, r.trq_com_id)) || '&salt', 'SHA256') AS dealer_hash,
       r.trq_status,
       r.trq_submit_date                                                AS submit_date,
       r.trq_date_from                                                  AS pickup_from,
       r.trq_date_to                                                    AS pickup_to,          -- = pickup_from + pickup_within_days
       r.trq_pickup_within_days                                         AS pickup_within_days, -- drives the hurry coefficient
       r.trq_trip_time                                                  AS trip_time_h,
       r.trq_is_public                                                  AS is_public,
       r.trq_show_price                                                 AS show_price,         -- anchoring flag: did carriers see the price?
       r.trq_show_qnty                                                  AS show_qnty,
       r.trq_auto_accept                                                AS auto_accept,
       r.trq_price_type                                                 AS price_type,
       r.trq_price_per_cargo                                            AS published_price_per_cargo,
       pp.ppm_total                                                     AS published_price_ppm_total,
       pp.n_models,
       r.trq_currency                                                   AS currency,
       r.trq_vehicle_qnty                                               AS vehicle_qty,
       r.trq_load_factor                                                AS load_factor,        -- calc_avg_lf over the vehicles
       r.trq_depends_on_lf                                              AS depends_on_lf,
       r.trq_srt_id                                                     AS route_id,
       r.trq_distance                                                   AS distance_km,
       s.srt_length_km                                                  AS route_length_km,
       lf.loc_country                                                   AS from_country,
       NVL(SUBSTR(c.crg_load_zip, 1, 2), lf.loc_zip_region)             AS from_zip2,
       ROUND(lf.loc_latitude, 1)                                        AS from_lat,
       ROUND(lf.loc_longitude, 1)                                       AS from_lon,
       lt.loc_country                                                   AS to_country,
       NVL(SUBSTR(c.crg_delivery_zip, 1, 2), lt.loc_zip_region)         AS to_zip2,
       ROUND(lt.loc_latitude, 1)                                        AS to_lat,
       ROUND(lt.loc_longitude, 1)                                       AS to_lon,
       CASE WHEN lf.loc_country = lt.loc_country THEN 1 ELSE 0 END      AS is_domestic,
       (SELECT COUNT(*) FROM als_orders o WHERE o.ord_trq_id = r.trq_id)                           AS n_orders,
       (SELECT COUNT(*) FROM als_orders o WHERE o.ord_trq_id = r.trq_id AND o.ord_status = 'DLV')  AS n_orders_delivered,
       r.trq_date_from - TRUNC(r.trq_submit_date)                       AS lead_time_days,
       TO_CHAR(r.trq_submit_date, 'D')                                  AS submit_weekday,
       TO_CHAR(r.trq_submit_date, 'IW')                                 AS submit_isoweek
  FROM als_requests r
  JOIN als_cargos    c  ON c.crg_trq_id = r.trq_id
  LEFT JOIN (SELECT p.ppm_crg_id,
                    SUM(p.ppm_price_per_vehicle * p.ppm_current_qnty) AS ppm_total,
                    COUNT(*)                                          AS n_models
               FROM als_prices_per_model p
              GROUP BY p.ppm_crg_id) pp ON pp.ppm_crg_id = c.crg_id
  LEFT JOIN als_locations lf ON lf.loc_id = c.crg_load_loc_id
  LEFT JOIN als_locations lt ON lt.loc_id = c.crg_delivery_loc_id
  LEFT JOIN als_simple_routes s ON s.srt_id = r.trq_srt_id
 WHERE r.trq_type = 'DLR'
   AND r.trq_submit_date >= DATE '2020-01-01'
 ORDER BY r.trq_submit_date, r.trq_id;
