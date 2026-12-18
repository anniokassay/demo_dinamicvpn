CREATE OR REPLACE FUNCTION vpn.change_tariff(
  pi_user_id   BIGINT,
  pi_tariff_id BIGINT
)
RETURNS TABLE (
  subscribe_id        BIGINT,
  subscribe_url       VARCHAR,
  remna_user_id       BIGINT,
  device_limit        INT,
  expire_ts           TIMESTAMPTZ,
  internal_squad_name TEXT,
  sub_price           NUMERIC(20,2)
)
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
  v_sub_id                BIGINT;
  v_subscribe_url         VARCHAR(256);
  v_device_limit          INT;
  v_sub_price             NUMERIC(20,2);
  v_current_tariff_price  NUMERIC(20,2);
  v_expire_ts             TIMESTAMPTZ;
  v_balance               NUMERIC(20,2);
  v_remna_user_id         BIGINT;
  v_internal_squad_name   TEXT;
BEGIN
  SELECT s.id, s.subscribe_url, s.device_limit, s.sub_price, s.expire_ts, u.balance,
         t.price
    INTO v_sub_id, v_subscribe_url, v_device_limit, v_sub_price, v_expire_ts, v_balance,
         v_current_tariff_price
    FROM vpn.subscribe s
    JOIN vpn.user_data u ON u.id = s.user_id
    JOIN vpn.tariff t ON t.id = s.tariff_id
   WHERE s.user_id = pi_user_id
     AND s.status = 'active'
   FOR UPDATE OF s, u;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'Active subscribe not found for user %', pi_user_id;
  END IF;

  SELECT t.max_devices, t.price,
         CASE WHEN t.is_high_priority THEN 'high_priority' ELSE 'basic' END
    INTO v_device_limit, v_sub_price, v_internal_squad_name
    FROM vpn.tariff t
   WHERE t.id = pi_tariff_id
     AND t.is_public;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'Tariff % not found or not available', pi_tariff_id;
  END IF;

  IF v_sub_price < v_current_tariff_price THEN
    RAISE EXCEPTION 'Cannot switch to a cheaper tariff for user %', pi_user_id;
  END IF;

  IF v_sub_price <= 0 THEN
    v_expire_ts := (CURRENT_TIMESTAMP + INTERVAL '1 day')::TIMESTAMPTZ;
  ELSE
    v_expire_ts := vpn._expire_ts_from_balance(v_balance, v_sub_price);
  END IF;

  UPDATE vpn.subscribe
     SET tariff_id    = pi_tariff_id,
         device_limit = v_device_limit,
         sub_price    = v_sub_price,
         expire_ts    = v_expire_ts
   WHERE id = v_sub_id;

  SELECT um.remna_user_id
    INTO v_remna_user_id
    FROM vpn.user_mapping um
   WHERE um.user_id = pi_user_id
   ORDER BY um.remna_user_id DESC
   LIMIT 1;

  -- Remnawave 3.4.4: после смены тарифа синхронизируем expireAt и hwidDeviceLimit.
  IF v_remna_user_id IS NOT NULL THEN
    PERFORM vpn.remnawave_update_expire(v_remna_user_id, v_expire_ts, v_device_limit);
  END IF;

  RETURN QUERY
  SELECT v_sub_id, v_subscribe_url, v_remna_user_id, v_device_limit,
         v_expire_ts, v_internal_squad_name, v_sub_price;
END;
$$;
