CREATE OR REPLACE FUNCTION vpn.get_tariff_info()
RETURNS TABLE (
  tariff_id         BIGINT, 
  tariff_name       VARCHAR(16), 
  max_devices       INT, 
  basic_price       NUMERIC, 
  max_added_devices INT, 
  device_add_price  NUMERIC, 
  is_high_priority  BOOLEAN, 
  is_allow_add      BOOLEAN,
  is_public         BOOLEAN
)
LANGUAGE SQL
SECURITY DEFINER
AS
$$
  SELECT t.id                AS tariff_id,
         t.t_name            AS tariff_name,
         t.max_devices       AS max_devices,
         t.price             AS basic_price,
         t.max_added_devices AS max_added_devices,
         t.price_add         AS device_add_price,
         t.is_high_priority  AS is_high_priority,
         t.is_allow_add      AS is_allow_add,
         t.is_public         AS is_public
  FROM vpn.tariff t;
$$;
