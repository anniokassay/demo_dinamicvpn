CREATE OR REPLACE FUNCTION vpn.get_device_add_info(
  pi_user_id BIGINT
)
RETURNS TABLE (
  can_add_device   BOOLEAN,
  device_limit     INT,
  max_device_limit INT,
  days_remaining   BIGINT,
  device_add_price NUMERIC,
  payment_amount   NUMERIC
)
LANGUAGE SQL
SECURITY DEFINER
AS
$$
SELECT
  t.is_allow_add
    AND s.device_limit < t.max_devices + t.max_added_devices AS can_add_device,
  s.device_limit,
  t.max_devices + t.max_added_devices AS max_device_limit,
  GREATEST(
    0,
    CEIL(EXTRACT(EPOCH FROM (s.expire_ts - CURRENT_TIMESTAMP)) / 86400)
  )::BIGINT AS days_remaining,
  t.price_add AS device_add_price,
  ROUND(
    t.price_add * GREATEST(
      0,
      CEIL(EXTRACT(EPOCH FROM (s.expire_ts - CURRENT_TIMESTAMP)) / 86400)
    )::NUMERIC,
    2
  ) AS payment_amount
FROM vpn.subscribe s
JOIN vpn.tariff t ON t.id = s.tariff_id
WHERE s.user_id = pi_user_id
  AND s.status = 'active';
$$;
