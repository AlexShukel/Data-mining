-- 06_reference.sql  ->  car_models.csv, route_countries.csv, fuel_prices.csv, toll_prices.csv
-- Dimension tables. No personal or commercial data; can be pulled in full.
-- Columns confirmed on DEV. ALS_CAR_MAKES does not exist, makes are in ALS_MAKES (CM_MK_ID -> MK_ID).

-- car_models.csv
SELECT m.cm_id, mk.mk_name AS make, m.cm_name AS model, m.cm_csg_id AS csg_id, g.csg_name, m.cm_size_group,
       m.cm_length AS length_mm, m.cm_height AS height_mm, m.cm_width AS width_mm, m.cm_weight AS weight_kg,
       m.cm_load_factor, m.cm_fuel_type, m.cm_year_from, m.cm_year_to, m.cm_is_generic
  FROM als_car_models m
  LEFT JOIN als_makes           mk ON mk.mk_id = m.cm_mk_id
  LEFT JOIN als_car_size_groups g  ON g.csg_id = m.cm_csg_id
 ORDER BY m.cm_id;

-- route_countries.csv : countries crossed per simple route, in order, with km and toll cost per country
SELECT rc.srtc_srt_id AS srt_id, rc.srtc_seq AS seq, rc.srtc_country AS country_code,
       rc.srtc_distance_total_km AS km_in_country, rc.srtc_distance_toll_km AS toll_km,
       rc.srtc_base_time_hrs AS base_time_h, rc.srtc_toll_cost AS toll_cost, rc.srtc_currency AS currency
  FROM als_route_countries rc
 WHERE rc.srtc_srt_id IN (SELECT r.trq_srt_id FROM als_requests r
                           WHERE r.trq_type = 'DLR' AND r.trq_submit_date >= DATE '2020-01-01')
 ORDER BY rc.srtc_srt_id, rc.srtc_seq;

-- fuel_prices.csv : fuel-clause surcharge levels (percent over base price) per zone and period, not a pump-price index
SELECT fp.fp_zone, fp.fp_level, fp.fp_date_from, fp.fp_date_to, fp.fp_level_percentage
  FROM als_fuel_prices fp
 ORDER BY fp.fp_zone, fp.fp_date_from;

-- toll_prices.csv : ferry / bridge price lists (TLP_UNIT_TYPE FER1 / BRI1), 7 rows, TL_COUNTRY_START/END empty on DEV.
-- Road tolls per country are in route_countries.toll_cost.
SELECT tp.tlp_id, tl.tl_type, tp.tlp_unit_type, tp.tlp_currency,
       tp.tlp_price, tp.tlp_price_empty
  FROM als_toll_price_lists tp
  JOIN als_tolls tl ON tl.tl_id = tp.tlp_tl_id
 ORDER BY tp.tlp_unit_type, tp.tlp_id;
