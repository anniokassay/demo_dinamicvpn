CREATE OR REPLACE FUNCTION vpn.get_payment_by_uuid(
  pi_payment_uuid VARCHAR(256)
)
RETURNS TABLE (
  user_id       BIGINT,
  purpose       SMALLINT,
  tariff_id     BIGINT,
  status        VARCHAR(256),
  telegram_id   BIGINT
)
LANGUAGE sql
SECURITY DEFINER
STABLE
AS $$
  SELECT
    p.user_id,
    p.purpose,
    p.tariff_id,
    p.status,
    u.telegram_id
  FROM vpn.payment p
  JOIN vpn.user_data u ON u.id = p.user_id
  WHERE p.transaction_uid = pi_payment_uuid;
$$;
