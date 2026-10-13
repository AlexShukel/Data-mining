-- 05_transportations.sql  ->  data/raw/transportations.csv
-- Realised execution per vehicle: actual load/unload dates, truck, model. VIN is hashed (never raw).
-- ALS_VIN_TRANSPORTATIONS is an aggregate table with model, origin/destination + zips, planned/actual load/unload dates.
-- Columns confirmed on DEV. Link: request cargo vehicle -> CVH_VTRS_ID (populated for every DLR cargo vehicle on DEV).
-- Carrier = ALS_TRANSPORTATIONS.TRS_COM_ID ("Carrier's company Id"); truck = VTRS_CTR_ID (ALS_CARRIER_TRANSPORTS).

SELECT STANDARD_HASH(v.vtrs_vin || '&salt', 'SHA256')                AS vin_hash,
       r.trq_id                                                    AS request_id,
       c.crg_id                                                    AS cargo_id,
       v.vtrs_id                                                   AS vin_transportation_id,
       v.vtrs_trs_id                                               AS transportation_id,
       STANDARD_HASH(TO_CHAR(t.trs_com_id) || '&salt', 'SHA256')     AS carrier_hash,
       STANDARD_HASH(TO_CHAR(v.vtrs_ctr_id) || '&salt', 'SHA256')    AS truck_hash,
       v.vtrs_cm_id                                                AS car_model_id,
       v.vtrs_actual_load_date                                     AS load_date,
       v.vtrs_actual_unload_date                                   AS unload_date,
       v.vtrs_plan_load_date                                       AS planned_load_date,
       v.vtrs_plan_unload_date                                     AS planned_unload_date,
       lf.loc_country                                              AS from_country,
       NVL(SUBSTR(v.vtrs_load_zip, 1, 2), lf.loc_zip_region)       AS from_zip2,
       lt.loc_country                                              AS to_country,
       NVL(SUBSTR(v.vtrs_delivery_zip, 1, 2), lt.loc_zip_region)   AS to_zip2,
       t.trs_distance                                              AS trs_distance_km,  -- loaded km of the whole truck trip
       t.trs_status,
       v.vtrs_status                                               AS status,
       v.vtrs_src_entity_type                                      AS src_entity_type
  FROM als_requests r
  JOIN als_cargos              c   ON c.crg_trq_id = r.trq_id
  JOIN als_cargo_vehicles      cvh ON cvh.cvh_crg_id = c.crg_id
  JOIN als_vin_transportations v   ON v.vtrs_id = cvh.cvh_vtrs_id
  LEFT JOIN als_transportations t  ON t.trs_id = v.vtrs_trs_id
  LEFT JOIN als_locations lf ON lf.loc_id = v.vtrs_load_loc_id
  LEFT JOIN als_locations lt ON lt.loc_id = v.vtrs_delivery_loc_id
 WHERE r.trq_type = 'DLR'
   AND r.trq_submit_date >= DATE '2020-01-01'
 ORDER BY r.trq_id, v.vtrs_actual_load_date;

-- Optional, realised cost for true margin (only if the CEO is comfortable sharing cost data):
-- SELECT e.texp_trs_id, e.texp_ord_id, e.texp_type, e.texp_qnty, e.texp_unit_price, e.texp_total, e.texp_currency, e.texp_create_date
--   FROM als_transportation_expenses e WHERE e.texp_is_active = 'Y' ...
