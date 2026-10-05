-- 05_transportations.sql  ->  data/raw/transportations.csv
-- Realised execution per vehicle: actual load/unload dates, truck, model. VIN is hashed (never raw).
-- ALS_VIN_TRANSPORTATIONS is described as an aggregate table with model, origin/destination + zips, load/unload dates.
-- All columns inferred ("-- ?") until 00_discovery.sql output is available.

SELECT STANDARD_HASH(v.vin || '&salt', 'SHA256')   AS vin_hash,          -- ?
       v.trq_id                                    AS request_id,        -- ? may be ORD_ID / CRG_ID instead
       v.trs_id                                    AS transportation_id, -- ?
       STANDARD_HASH(TO_CHAR(v.com_id) || '&salt', 'SHA256') AS carrier_hash,  -- ? executing carrier
       STANDARD_HASH(TO_CHAR(v.trk_id) || '&salt', 'SHA256') AS truck_hash,    -- ?
       v.cm_id                                     AS car_model_id,      -- ?
       v.vt_load_date                              AS load_date,         -- ?
       v.vt_unload_date                            AS unload_date,       -- ?
       v.vt_planned_load_date                      AS planned_load_date, -- ?
       v.vt_planned_unload_date                    AS planned_unload_date, -- ?
       v.vt_from_country                           AS from_country,      -- ?
       SUBSTR(v.vt_from_zip, 1, 2)                 AS from_zip2,         -- ?
       v.vt_to_country                             AS to_country,        -- ?
       SUBSTR(v.vt_to_zip, 1, 2)                   AS to_zip2,           -- ?
       v.vt_distance_km                            AS distance_km,       -- ?
       v.vt_status                                 AS status             -- ?
  FROM als_vin_transportations v
  JOIN als_requests r ON r.trq_id = v.trq_id                      -- ?
  JOIN als_orders   o ON o.ord_id = r.ord_id                      -- ?
 WHERE o.ord_type = 'DLR'
   AND r.trq_submit_date >= DATE '2020-01-01'
 ORDER BY v.trq_id, v.vt_load_date;

-- Optional, realised cost for true margin (only if the CEO is comfortable sharing cost data):
-- SELECT e.trs_id, e.te_type, e.te_amount, e.te_currency, e.te_date FROM als_transportation_expenses e ...  -- ?
