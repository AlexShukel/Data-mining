-- 07_lane_history.sql  ->  data/raw/lane_month.csv
-- Monthly transported vehicles per directed lane (country -> country), ALL order types.
-- Gives the backhaul-imbalance / capacity-balance feature the formula lacks. Aggregate only, no identities.
-- Columns confirmed on DEV. Countries come from ALS_LOCATIONS via the VIN load / delivery location.

SELECT TRUNC(v.vtrs_actual_load_date, 'MM') AS month,
       lf.loc_country                       AS from_country,
       lt.loc_country                       AS to_country,
       COUNT(*)                             AS vehicles,
       COUNT(DISTINCT v.vtrs_trs_id)        AS transportations,
       COUNT(DISTINCT t.trs_com_id)         AS carriers,
       ROUND(AVG(t.trs_distance), 0)        AS avg_trs_km      -- vehicle-weighted average of truck-trip loaded km
  FROM als_vin_transportations v
  JOIN als_locations lf ON lf.loc_id = v.vtrs_load_loc_id
  JOIN als_locations lt ON lt.loc_id = v.vtrs_delivery_loc_id
  LEFT JOIN als_transportations t ON t.trs_id = v.vtrs_trs_id
 WHERE v.vtrs_actual_load_date >= DATE '2015-01-01'
   AND v.vtrs_status <> 'CAN'
 GROUP BY TRUNC(v.vtrs_actual_load_date, 'MM'), lf.loc_country, lt.loc_country
 ORDER BY 1, 2, 3;
