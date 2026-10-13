-- 08_pickup_demand.sql  ->  pickups_day.csv, deliveries_day.csv, orderbook_day.csv, locations.csv
-- Demand forecasting dataset: vehicles picked up per location per day, plus the request "order book"
-- (vehicles already requested for a future pickup day, by the day the request was submitted).
-- Pure aggregates: no companies, VINs, prices, addresses. Locations are public places (city, zip region).
-- Columns confirmed on DEV (same tables as 02 / 07). Validate with ROWNUM <= 5 first.

-- 8a. pickups_day.csv : realised pickups per load location per day, all request types
--     Day = actual load date, else plan load date for delivered VINs (actual is missing for 51k of 223k DLV rows,
--     mostly before 2020; plan is within a day of actual on average). vehicles_plan_fallback counts the fallback rows.
SELECT TRUNC(v.load_date)                    AS day,
       v.vtrs_load_loc_id                    AS loc_id,
       COUNT(*)                              AS vehicles,
       SUM(CASE WHEN v.vtrs_actual_load_date IS NULL THEN 1 ELSE 0 END) AS vehicles_plan_fallback,
       COUNT(DISTINCT v.vtrs_trs_id)         AS truck_trips,
       COUNT(DISTINCT v.vtrs_delivery_loc_id) AS distinct_destinations,
       COUNT(DISTINCT lt.loc_country)        AS distinct_dest_countries,
       SUM(CASE WHEN lf.loc_country = lt.loc_country THEN 1 ELSE 0 END) AS domestic_vehicles,
       ROUND(AVG(v.vtrs_actual_load_date - v.vtrs_plan_load_date), 2)   AS avg_load_delay_days
  FROM (SELECT x.*,
               NVL(x.vtrs_actual_load_date, CASE WHEN x.vtrs_status = 'DLV' THEN x.vtrs_plan_load_date END) AS load_date
          FROM als_vin_transportations x) v
  JOIN als_locations lf ON lf.loc_id = v.vtrs_load_loc_id
  LEFT JOIN als_locations lt ON lt.loc_id = v.vtrs_delivery_loc_id
 WHERE v.load_date >= DATE '2015-01-01'
   AND v.vtrs_status <> 'CAN'
 GROUP BY TRUNC(v.load_date), v.vtrs_load_loc_id
 ORDER BY 1, 2;

-- 8b. deliveries_day.csv : realised deliveries per delivery location per day (backhaul side), same date fallback as 8a
SELECT TRUNC(v.unload_date)                  AS day,
       v.vtrs_delivery_loc_id                AS loc_id,
       COUNT(*)                              AS vehicles,
       SUM(CASE WHEN v.vtrs_actual_unload_date IS NULL THEN 1 ELSE 0 END) AS vehicles_plan_fallback,
       COUNT(DISTINCT v.vtrs_trs_id)         AS truck_trips
  FROM (SELECT x.*,
               NVL(x.vtrs_actual_unload_date, CASE WHEN x.vtrs_status = 'DLV' THEN x.vtrs_plan_unload_date END) AS unload_date
          FROM als_vin_transportations x) v
 WHERE v.unload_date >= DATE '2015-01-01'
   AND v.vtrs_status <> 'CAN'
 GROUP BY TRUNC(v.unload_date), v.vtrs_delivery_loc_id
 ORDER BY 1, 2;

-- 8c. orderbook_day.csv : requested vehicles per load location x planned pickup day x submit day.
--     Summing over submit_day <= cutoff gives the order book known at any forecast origin (no leakage).
--     TRQ_STATUS 'CAN' means closed (ALS_TRQ.cn_status_closed), filled or not, so it is not a cancellation flag.
--     vehicles_ordered = vehicles of requests that led to a non-cancelled order (ALS_ORDERS.ORD_TRQ_ID); known only ex post.
SELECT TRUNC(r.trq_date_from)                AS pickup_day,
       TRUNC(r.trq_submit_date)              AS submit_day,
       c.crg_load_loc_id                     AS loc_id,
       r.trq_type                            AS request_type,
       COUNT(DISTINCT r.trq_id)              AS requests,
       SUM(c.crg_vehicle_qnty)               AS vehicles_requested,
       SUM(CASE WHEN o.ord_trq_id IS NOT NULL THEN c.crg_vehicle_qnty ELSE 0 END) AS vehicles_ordered
  FROM als_requests r
  JOIN als_cargos c ON c.crg_trq_id = r.trq_id
  LEFT JOIN (SELECT DISTINCT ord_trq_id FROM als_orders WHERE ord_status <> 'CAN') o ON o.ord_trq_id = r.trq_id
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

-- 8e. sizing (console): how concentrated is demand? vehicles per load country by year
SELECT lf.loc_country, EXTRACT(YEAR FROM v.load_date) AS yr,
       COUNT(*) AS vehicles, COUNT(DISTINCT v.vtrs_load_loc_id) AS load_locations,
       COUNT(DISTINCT TRUNC(v.load_date)) AS active_days
  FROM (SELECT x.*,
               NVL(x.vtrs_actual_load_date, CASE WHEN x.vtrs_status = 'DLV' THEN x.vtrs_plan_load_date END) AS load_date
          FROM als_vin_transportations x) v
  JOIN als_locations lf ON lf.loc_id = v.vtrs_load_loc_id
 WHERE v.load_date >= DATE '2015-01-01' AND v.vtrs_status <> 'CAN'
 GROUP BY lf.loc_country, EXTRACT(YEAR FROM v.load_date)
 ORDER BY 3 DESC;
