CREATE OR REPLACE FUNCTION vpn.get_subscribe_data(
  pi_subscribe_id BIGINT
)
RETURNS TABLE (
  subscribe_id    BIGINT,
  status          VARCHAR,
  user_id         BIGINT,
  subscribe_url   VARCHAR,
  device_limit    INT,
  device_paired   INT,
  expire_ts       TIMESTAMPTZ,
  is_allow_add    BOOLEAN
)
LANGUAGE SQL
SECURITY DEFINER
AS
$$
SELECT 
  s.id AS subscribe_id,
  s.status,
  s.user_id,
  s.subscribe_url,
  s.device_limit,
  s.device_paired,
  s.expire_ts,
  t.is_allow_add
FROM vpn.subscribe s
JOIN vpn.tariff t ON t.id = s.tariff_id
WHERE s.id = pi_subscribe_id;
$$;