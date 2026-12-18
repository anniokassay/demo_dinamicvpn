CREATE OR REPLACE FUNCTION vpn.get_user_tariff(
  pi_user_id BIGINT
)
RETURNS TABLE (
  balance         NUMERIC,
  expire_ts       TIMESTAMPTZ,
  days_remaining  BIGINT,
  t_name          VARCHAR(16),
  sub_price       NUMERIC,
  subscribe_id    BIGINT,
  tariff_id       BIGINT
)
LANGUAGE SQL
SECURITY DEFINER
AS
$$
SELECT
  u.balance,
  s.expire_ts,
  GREATEST(
    0,
    CEIL(EXTRACT(EPOCH FROM (s.expire_ts - CURRENT_TIMESTAMP)) / 86400)
  )::BIGINT AS days_remaining,
  t.t_name,
  s.sub_price,
  s.id      AS subscribe_id,
  s.tariff_id
FROM vpn.user_data u
JOIN LATERAL (
  SELECT sub.*
    FROM vpn.subscribe sub
   WHERE sub.user_id = u.id
     AND sub.status IN ('active', 'expired')
   ORDER BY CASE sub.status WHEN 'active' THEN 0 ELSE 1 END, sub.id DESC
   LIMIT 1
) s ON TRUE
JOIN vpn.tariff t ON t.id = s.tariff_id
WHERE u.id = pi_user_id;
$$;
