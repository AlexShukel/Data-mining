-- 00_discovery.sql
-- Dump the columns and foreign keys of every table used by the extract.
-- Run first; paste the output back so the "-- ?" column names in 02..07 can be fixed.

DEFINE owner = 'ALCS'   -- schema owner; check with: SELECT owner FROM all_tables WHERE table_name = 'ALS_REQUESTS';

SELECT table_name, column_id, column_name, data_type, data_length, data_precision, data_scale, nullable
  FROM all_tab_columns
 WHERE owner = '&owner'
   AND table_name IN (
        'ALS_ORDERS', 'ALS_REQUESTS', 'ALS_CARGOS', 'ALS_CARGO_VEHICLES', 'ALS_VEHICLES',
        'ALS_OFFERS', 'ALS_OFFER_PRICES', 'ALS_OFFER_PRICE_PER_MODEL', 'ALS_PRICES_PER_MODEL',
        'ALS_VIN_TRANSPORTATIONS', 'ALS_TRANSPORTATIONS', 'ALS_TRANSPORTATION_EXPENSES',
        'ALS_LOCATIONS', 'ALS_SIMPLE_ROUTES', 'ALS_ROUTE_COUNTRIES', 'ALS_ROUTE_SEGMENTS', 'ALS_ROUTE_LEGS',
        'ALS_CAR_MODELS', 'ALS_CAR_SIZE_GROUPS', 'ALS_CAR_MAKES',
        'ALS_FUEL_PRICES', 'ALS_TOLL_PRICE_LISTS', 'ALS_LCM_TPL', 'ALS_COMPANIES', 'ALS_COMPANY_STATS_MV')
 ORDER BY table_name, column_id;

-- Foreign keys between those tables (tells us the join columns)
SELECT c.table_name, c.constraint_name, cc.column_name,
       r.table_name AS ref_table, rc.column_name AS ref_column
  FROM all_constraints c
  JOIN all_cons_columns cc ON cc.owner = c.owner AND cc.constraint_name = c.constraint_name
  JOIN all_constraints r  ON r.owner = c.r_owner AND r.constraint_name = c.r_constraint_name
  JOIN all_cons_columns rc ON rc.owner = r.owner AND rc.constraint_name = r.constraint_name AND rc.position = cc.position
 WHERE c.owner = '&owner'
   AND c.constraint_type = 'R'
   AND c.table_name LIKE 'ALS_%'
   AND (c.table_name IN ('ALS_ORDERS','ALS_REQUESTS','ALS_CARGOS','ALS_OFFERS','ALS_OFFER_PRICES',
                         'ALS_OFFER_PRICE_PER_MODEL','ALS_PRICES_PER_MODEL','ALS_VIN_TRANSPORTATIONS')
     OR r.table_name IN ('ALS_ORDERS','ALS_REQUESTS','ALS_CARGOS','ALS_OFFERS'))
 ORDER BY c.table_name, c.constraint_name, cc.position;

-- Distinct status / type codes so the filters below use the real values
SELECT 'TRQ_STATUS' AS col, trq_status AS val, COUNT(*) AS n FROM als_requests GROUP BY trq_status
UNION ALL
SELECT 'OFR_STATUS', ofr_status, COUNT(*) FROM als_offers GROUP BY ofr_status
UNION ALL
SELECT 'ORD_TYPE', ord_type, COUNT(*) FROM als_orders GROUP BY ord_type
ORDER BY 1, 3 DESC;
