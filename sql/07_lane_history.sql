-- 07_lane_history.sql  ->  data/raw/lane_month.csv
-- Monthly transported vehicles per directed lane (country -> country), ALL order types.
-- Gives the backhaul-imbalance / capacity-balance feature the formula lacks. Aggregate only, no identities.
-- All columns inferred ("-- ?").

SELECT TRUNC(v.vt_load_date, 'MM')          AS month,            -- ?
       v.vt_from_country                    AS from_country,     -- ?
       v.vt_to_country                      AS to_country,       -- ?
       COUNT(*)                             AS vehicles,
       COUNT(DISTINCT v.trs_id)             AS transportations,  -- ?
       COUNT(DISTINCT v.com_id)             AS carriers,         -- ?
       ROUND(AVG(v.vt_distance_km), 0)      AS avg_km            -- ?
  FROM als_vin_transportations v
 WHERE v.vt_load_date >= DATE '2015-01-01'
 GROUP BY TRUNC(v.vt_load_date, 'MM'), v.vt_from_country, v.vt_to_country
 ORDER BY 1, 2, 3;
