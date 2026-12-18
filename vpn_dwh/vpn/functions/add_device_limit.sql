CREATE OR REPLACE FUNCTION vpn.add_device_limit(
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
  v_sub_id         BIGINT;
  v_device_limit   INT;
  v_max_devices    INT;
  v_max_added      INT;
  v_tariff_price   NUMERIC(20,2);
  v_price_add      NUMERIC(20,2);
  v_sub_price      NUMERIC(20,2);
  v_subscribe_url  VARCHAR(256);
  v_expire_ts      TIMESTAMPTZ;
  v_remna_user_id  BIGINT;
  v_processed      BOOLEAN := FALSE;
BEGIN
  UPDATE vpn.payment
     SET status = 'succeeded'
   WHERE transaction_uid = pi_payment_uuid
     AND user_id = pi_user_id
     AND status <> 'succeeded';

  v_processed := FOUND;

  SELECT s.id, s.device_limit, s.subscribe_url, s.expire_ts,
         t.max_devices, t.max_added_devices, t.price, t.price_add
    INTO v_sub_id, v_device_limit, v_subscribe_url, v_expire_ts,
         v_max_devices, v_max_added, v_tariff_price, v_price_add
    FROM vpn.subscribe s
    JOIN vpn.tariff t ON t.id = s.tariff_id
   WHERE s.user_id = pi_user_id
     AND s.status = 'active'
   FOR UPDATE;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'Active subscribe not found for user %', pi_user_id;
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

  IF v_device_limit >= v_max_devices + v_max_added THEN
    RAISE EXCEPTION 'Device limit reached for user %', pi_user_id;
  END IF;

  v_device_limit := v_device_limit + 1;
  v_sub_price := v_tariff_price + v_price_add * (v_device_limit - v_max_devices);

  UPDATE vpn.subscribe
     SET device_limit = v_device_limit,
         sub_price = v_sub_price
   WHERE id = v_sub_id;

  RETURN QUERY
  SELECT v_sub_id, v_subscribe_url, v_remna_user_id, v_device_limit, v_expire_ts;
END;
$$;
