-- 08_pickup_demand.sql  ->  pickups_day.csv, deliveries_day.csv, orderbook_day.csv, locations.csv
-- Demand forecasting dataset: vehicles picked up per location per day, plus the request "order book"
-- (vehicles already requested for a future pickup day, by the day the request was submitted).
-- Pure aggregates: no companies, VINs, prices, addresses. Locations are public places (city, zip region).
-- Columns confirmed on DEV (same tables as 02 / 07). Validate with ROWNUM <= 5 first.

-- 8a. pickups_day.csv : realised pickups per load location per day, all request types
SELECT TRUNC(v.vtrs_actual_load_date)        AS day,
       v.vtrs_load_loc_id                    AS loc_id,
       COUNT(*)                              AS vehicles,
       COUNT(DISTINCT v.vtrs_trs_id)         AS truck_trips,
       COUNT(DISTINCT v.vtrs_delivery_loc_id) AS distinct_destinations,
       COUNT(DISTINCT lt.loc_country)        AS distinct_dest_countries,
       SUM(CASE WHEN lf.loc_country = lt.loc_country THEN 1 ELSE 0 END) AS domestic_vehicles,
       ROUND(AVG(v.vtrs_actual_load_date - v.vtrs_plan_load_date), 2)   AS avg_load_delay_days
  FROM als_vin_transportations v
  JOIN als_locations lf ON lf.loc_id = v.vtrs_load_loc_id
  LEFT JOIN als_locations lt ON lt.loc_id = v.vtrs_delivery_loc_id
 WHERE v.vtrs_actual_load_date >= DATE '2015-01-01'
   AND v.vtrs_status <> 'CAN'
 GROUP BY TRUNC(v.vtrs_actual_load_date), v.vtrs_load_loc_id
 ORDER BY 1, 2;

-- 8b. deliveries_day.csv : realised deliveries per delivery location per day (backhaul side)
SELECT TRUNC(v.vtrs_actual_unload_date)      AS day,
       v.vtrs_delivery_loc_id                AS loc_id,
       COUNT(*)                              AS vehicles,
       COUNT(DISTINCT v.vtrs_trs_id)         AS truck_trips
  FROM als_vin_transportations v
 WHERE v.vtrs_actual_unload_date >= DATE '2015-01-01'
   AND v.vtrs_status <> 'CAN'
 GROUP BY TRUNC(v.vtrs_actual_unload_date), v.vtrs_delivery_loc_id
 ORDER BY 1, 2;

-- 8c. orderbook_day.csv : requested vehicles per load location x planned pickup day x submit day.
--     Summing over submit_day <= cutoff gives the order book known at any forecast origin (no leakage).
SELECT TRUNC(r.trq_date_from)                AS pickup_day,
       TRUNC(r.trq_submit_date)              AS submit_day,
       c.crg_load_loc_id                     AS loc_id,
       r.trq_type                            AS request_type,
       COUNT(DISTINCT r.trq_id)              AS requests,
       SUM(c.crg_vehicle_qnty)               AS vehicles_requested,
       SUM(CASE WHEN r.trq_status = 'CAN' THEN c.crg_vehicle_qnty ELSE 0 END) AS vehicles_cancelled
  FROM als_requests r
  JOIN als_cargos c ON c.crg_trq_id = r.trq_id
 WHERE r.trq_submit_date IS NOT NULL
   AND r.trq_date_from >= DATE '2015-01-01'
 GROUP BY TRUNC(r.trq_date_from), TRUNC(r.trq_submit_date), c.crg_load_loc_id, r.trq_type
 ORDER BY 1, 2, 3;

-- 8d. locations.csv : dimension for the loc_ids above (public place attributes only)
SELECT l.loc_id, l.loc_country, l.loc_zip_region, l.loc_city, l.loc_osm_place_type,
       l.loc_population, ROUND(l.loc_latitude, 2) AS lat, ROUND(l.loc_longitude, 2) AS lon, l.loc_tz_name
  FROM als_locations l
 WHERE l.loc_id IN (SELECT vtrs_load_loc_id FROM als_vin_transportations
                    UNION SELECT vtrs_delivery_loc_id FROM als_vin_transportations
                    UNION SELECT crg_load_loc_id FROM als_cargos)
 ORDER BY l.loc_country, l.loc_city;

-- 8e. sizing (console): how concentrated is demand? vehicles per load country and per top city, by year
SELECT lf.loc_country, EXTRACT(YEAR FROM v.vtrs_actual_load_date) AS yr,
       COUNT(*) AS vehicles, COUNT(DISTINCT v.vtrs_load_loc_id) AS load_locations,
       COUNT(DISTINCT TRUNC(v.vtrs_actual_load_date)) AS active_days
  FROM als_vin_transportations v
  JOIN als_locations lf ON lf.loc_id = v.vtrs_load_loc_id
 WHERE v.vtrs_actual_load_date >= DATE '2015-01-01' AND v.vtrs_status <> 'CAN'
 GROUP BY lf.loc_country, EXTRACT(YEAR FROM v.vtrs_actual_load_date)
 ORDER BY 3 DESC;
