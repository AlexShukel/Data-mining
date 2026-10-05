-- 06_reference.sql  ->  car_models.csv, route_countries.csv, fuel_prices.csv, toll_prices.csv
-- Dimension tables. No personal or commercial data; can be pulled in full.
-- All columns inferred ("-- ?").

-- car_models.csv
SELECT m.cm_id, m.cm_make, m.cm_model, m.csg_id, g.csg_name,
       m.cm_length_mm, m.cm_height_mm, m.cm_width_mm, m.cm_weight_kg,
       m.cm_body_type                                              -- ?
  FROM als_car_models m
  LEFT JOIN als_car_size_groups g ON g.csg_id = m.csg_id
 ORDER BY m.cm_id;

-- route_countries.csv : countries crossed per simple route, in order (drives km_price and country_price)
SELECT rc.srt_id, rc.rco_seq AS seq, rc.rco_country_code AS country_code, rc.rco_km AS km_in_country  -- ?
  FROM als_route_countries rc
 WHERE rc.srt_id IN (SELECT r.srt_id FROM als_requests r JOIN als_orders o ON o.ord_id = r.ord_id   -- ?
                      WHERE o.ord_type = 'DLR' AND r.trq_submit_date >= DATE '2020-01-01')
 ORDER BY rc.srt_id, rc.rco_seq;

-- fuel_prices.csv : fuel index over time
SELECT fp.fp_date, fp.fp_country_code, fp.fp_fuel_type, fp.fp_price       -- ?
  FROM als_fuel_prices fp
 WHERE fp.fp_date >= DATE '2019-10-01'
 ORDER BY fp.fp_date, fp.fp_country_code;

-- toll_prices.csv : toll price lists by country and period
SELECT tp.tpl_id, tp.tpl_country_code, tp.tpl_valid_from, tp.tpl_valid_to, tp.tpl_price_km   -- ?
  FROM als_toll_price_lists tp
 ORDER BY tp.tpl_country_code, tp.tpl_valid_from;
