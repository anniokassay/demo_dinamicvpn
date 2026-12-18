CREATE OR REPLACE FUNCTION vpn.topup_balance(
  pi_user_id       BIGINT,
  pi_payment_uuid  VARCHAR(256)
)
RETURNS TABLE (
  subscribe_id   BIGINT,
  subscribe_url  VARCHAR,
  remna_user_id  BIGINT,
  device_limit   INT,
  expire_ts      TIMESTAMPTZ
)
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
  v_sub_id        BIGINT;
  v_sub_price     NUMERIC;
  v_expire_ts     TIMESTAMPTZ;
  v_device_limit  INT;
  v_subscribe_url VARCHAR(256);
  v_remna_user_id BIGINT;
  v_payment_amount NUMERIC;
  v_topup_amount  NUMERIC;
  v_processed     BOOLEAN := FALSE;
BEGIN
  UPDATE vpn.payment
     SET status = 'succeeded'
   WHERE transaction_uid = pi_payment_uuid
     AND user_id = pi_user_id
     AND status <> 'succeeded'
  RETURNING amount INTO v_payment_amount;

  v_processed := FOUND;

  -- Активная или истёкшая подписка (для восстановления после soft-expire).
  SELECT s.id, s.sub_price, s.expire_ts, s.device_limit, s.subscribe_url
    INTO v_sub_id, v_sub_price, v_expire_ts, v_device_limit, v_subscribe_url
    FROM vpn.subscribe s
   WHERE s.user_id = pi_user_id
     AND s.status IN ('active', 'expired')
   ORDER BY CASE s.status WHEN 'active' THEN 0 ELSE 1 END, s.id DESC
   LIMIT 1
   FOR UPDATE;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'Subscribe not found for user %', pi_user_id;
  END IF;

  SELECT um.remna_user_id
    INTO v_remna_user_id
    FROM vpn.user_mapping um
   WHERE um.user_id = pi_user_id
   ORDER BY um.remna_user_id DESC
   LIMIT 1;

  IF NOT v_processed THEN
    RETURN QUERY
    SELECT v_sub_id, v_subscribe_url, v_remna_user_id, v_device_limit, v_expire_ts;
    RETURN;
  END IF;

  IF v_sub_price <= 0 THEN
    RAISE EXCEPTION 'Invalid subscribe price for user %', pi_user_id;
  END IF;

  v_topup_amount := vpn._topup_amount_with_bonus(v_payment_amount, v_sub_price);

  v_expire_ts := GREATEST(COALESCE(v_expire_ts, CURRENT_TIMESTAMP), CURRENT_TIMESTAMP)
               + (v_topup_amount / v_sub_price) * INTERVAL '1 day';

  UPDATE vpn.user_data
     SET balance = balance + v_topup_amount,
         status = 'active'
   WHERE id = pi_user_id;

  UPDATE vpn.subscribe
     SET expire_ts = v_expire_ts,
         status = 'active'
   WHERE id = v_sub_id;

  RETURN QUERY
  SELECT v_sub_id, v_subscribe_url, v_remna_user_id, v_device_limit, v_expire_ts;
END;
$$;
