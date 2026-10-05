-- 03_request_models.sql  ->  data/raw/request_models.csv
-- One row per request x car model: the formula's persisted per-vehicle estimate (baseline) + model attributes.
-- This is the grain of the price model (target I) and of the backtest.
-- Confirmed: PPM_PRICE_PER_VEHICLE, ALS_PRICES_PER_MODEL keyed by CRG_ID.  "-- ?" = inferred.

SELECT r.trq_id                                   AS request_id,         -- ?
       p.crg_id                                   AS cargo_id,
       p.ppm_id                                   AS ppm_id,             -- ?
       p.cm_id                                    AS car_model_id,       -- ?
       p.ppm_qnty                                 AS model_qty,          -- ?
       p.ppm_price_per_vehicle                    AS formula_price_per_vehicle,
       p.ppm_load_factor                          AS model_load_factor,  -- ? est_model_lf result, if persisted
       p.ppm_created                              AS ppm_created,        -- ?
       m.cm_make                                  AS make,               -- ?
       m.cm_model                                 AS model,              -- ?
       m.csg_id                                   AS size_group_id,      -- ?
       g.csg_name                                 AS size_group,         -- ?
       m.cm_length_mm                             AS length_mm,          -- ?
       m.cm_height_mm                             AS height_mm,          -- ?
       m.cm_width_mm                              AS width_mm,           -- ?
       m.cm_weight_kg                             AS weight_kg,          -- ?
       CASE WHEN UPPER(m.cm_make) IN ('FERRARI','BUGATTI','LAMBORGHINI','KOENIGSEGG','MAYBACH',
                                      'BENTLEY','PORSCHE','ROLLS-ROYCE','MCLAREN') THEN 1 ELSE 0 END AS is_luxury
  FROM als_prices_per_model p
  JOIN als_requests   r ON r.crg_id = p.crg_id                -- ?
  JOIN als_orders     o ON o.ord_id = r.ord_id                -- ?
  LEFT JOIN als_car_models      m ON m.cm_id  = p.cm_id        -- ?
  LEFT JOIN als_car_size_groups g ON g.csg_id = m.csg_id       -- ?
 WHERE o.ord_type = 'DLR'
   AND r.trq_submit_date >= DATE '2020-01-01'
 ORDER BY r.trq_id, p.cm_id;
