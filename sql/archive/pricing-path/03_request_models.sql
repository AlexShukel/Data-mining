-- 03_request_models.sql  ->  data/raw/request_models.csv
-- One row per request x car model: the formula's persisted per-vehicle estimate (baseline) + model attributes.
-- This is the grain of the price model (target I) and of the backtest.
-- Columns confirmed on DEV. PPM rows hang on the request's cargo (PPM_CRG_ID -> CRG_TRQ_ID); they are written by
-- ALS_ORD_DLR.gen_ppms (estimate_model_price x hurry coefficient, rounded). Requests with price type TRQ have no PPM rows.
-- CM_LENGTH/WIDTH/HEIGHT look like mm and CM_WEIGHT like kg (DEV averages 4571 / 1810 / 1581 / 1620).

SELECT r.trq_id                                   AS request_id,
       p.ppm_crg_id                               AS cargo_id,
       p.ppm_id,
       p.ppm_cm_id                                AS car_model_id,
       p.ppm_current_qnty                         AS model_qty,
       p.ppm_price_per_vehicle                    AS formula_price_per_vehicle,
       p.ppm_currency                             AS currency,
       p.ppm_load_factor                          AS model_load_factor,
       p.ppm_is_origin                            AS is_origin,          -- Y = created with the request, N = added later
       p.ppm_create_date                          AS ppm_created,
       mk.mk_name                                 AS make,
       m.cm_name                                  AS model,
       m.cm_csg_id                                AS size_group_id,
       g.csg_name                                 AS size_group,
       m.cm_length                                AS length_mm,
       m.cm_height                                AS height_mm,
       m.cm_width                                 AS width_mm,
       m.cm_weight                                AS weight_kg,
       m.cm_load_factor                           AS std_load_factor,
       m.cm_fuel_type                             AS fuel_type,
       CASE WHEN UPPER(mk.mk_name) IN ('FERRARI','BUGATTI','LAMBORGHINI','KOENIGSEGG','MAYBACH',
                                       'BENTLEY','PORSCHE','ROLLS-ROYCE','MCLAREN') THEN 1 ELSE 0 END AS is_luxury
  FROM als_prices_per_model p
  JOIN als_cargos     c ON c.crg_id = p.ppm_crg_id
  JOIN als_requests   r ON r.trq_id = c.crg_trq_id
  LEFT JOIN als_car_models      m  ON m.cm_id  = p.ppm_cm_id
  LEFT JOIN als_makes           mk ON mk.mk_id = m.cm_mk_id
  LEFT JOIN als_car_size_groups g  ON g.csg_id = m.cm_csg_id
 WHERE r.trq_type = 'DLR'
   AND r.trq_submit_date >= DATE '2020-01-01'
 ORDER BY r.trq_id, p.ppm_cm_id;
