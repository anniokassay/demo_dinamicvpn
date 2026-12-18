DROP FUNCTION IF EXISTS vpn.create_subscribe(BIGINT, BIGINT, VARCHAR);

CREATE OR REPLACE FUNCTION vpn.create_subscribe(
  pi_user_id       BIGINT,
  pi_tariff_id     BIGINT,
  pi_payment_uuid  VARCHAR(256)
)
RETURNS TABLE (
  subscribe_id        BIGINT,
  telegram_username   TEXT,
  telegram_id         BIGINT,
  device_limit        INT,
  expire_ts           TIMESTAMPTZ,
  internal_squad_name TEXT,
  remna_user_id       BIGINT,
  subscribe_url       VARCHAR
)
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
  v_sub_id              BIGINT;
  v_expire_ts           TIMESTAMPTZ;
  v_device_limit        INT;
  v_internal_squad_name TEXT;
  v_payment_amount      NUMERIC;
  v_topup_amount        NUMERIC;
  v_daily_price         NUMERIC;
  v_remna_user_id       BIGINT;
  v_subscribe_url       VARCHAR(256);
BEGIN
  -- Уже активная подписка: идемпотентность оплаты (без повторного создания в Remnawave).
  IF EXISTS (
    SELECT 1
      FROM vpn.subscribe
     WHERE status = 'active'
       AND user_id = pi_user_id
  ) THEN
    UPDATE vpn.payment
       SET status = 'succeeded'
     WHERE transaction_uid = pi_payment_uuid
       AND user_id = pi_user_id
       AND status <> 'succeeded';

    SELECT s.id, s.device_limit, s.expire_ts, s.subscribe_url,
           CASE WHEN t.is_high_priority THEN 'high_priority' ELSE 'basic' END
      INTO v_sub_id, v_device_limit, v_expire_ts, v_subscribe_url, v_internal_squad_name
      FROM vpn.subscribe s
      JOIN vpn.tariff t ON t.id = s.tariff_id
     WHERE s.user_id = pi_user_id
       AND s.status = 'active';

    SELECT um.remna_user_id
      INTO v_remna_user_id
      FROM vpn.user_mapping um
     WHERE um.user_id = pi_user_id
     ORDER BY um.remna_user_id DESC
     LIMIT 1;
  ELSE
    UPDATE vpn.payment
       SET status = 'succeeded'
     WHERE transaction_uid = pi_payment_uuid
       AND user_id = pi_user_id
       AND status <> 'succeeded'
    RETURNING amount INTO v_payment_amount;

    IF NOT FOUND THEN
      RAISE EXCEPTION 'Payment % already processed or not found for user %',
        pi_payment_uuid, pi_user_id;
    END IF;

    SELECT
      t.max_devices,
      t.price,
      CASE WHEN t.is_high_priority THEN 'high_priority' ELSE 'basic' END
    INTO v_device_limit, v_daily_price, v_internal_squad_name
    FROM vpn.tariff t
    WHERE t.id = pi_tariff_id;

    IF NOT FOUND THEN
      RAISE EXCEPTION 'Tariff % not found', pi_tariff_id;
    END IF;

    v_topup_amount := vpn._topup_amount_with_bonus(v_payment_amount, v_daily_price);

    v_expire_ts := CASE
      WHEN v_daily_price = 0 THEN CURRENT_TIMESTAMP + INTERVAL '1 day'
      ELSE CURRENT_TIMESTAMP + (v_topup_amount / v_daily_price) * INTERVAL '1 day'
    END::TIMESTAMPTZ;

    -- Восстановление истёкшей подписки: тот же subscribe_url / remna_user.
    SELECT s.id, s.subscribe_url
      INTO v_sub_id, v_subscribe_url
      FROM vpn.subscribe s
     WHERE s.user_id = pi_user_id
       AND s.status = 'expired'
     ORDER BY s.id DESC
     LIMIT 1
     FOR UPDATE;

    IF FOUND THEN
      SELECT um.remna_user_id
        INTO v_remna_user_id
        FROM vpn.user_mapping um
       WHERE um.user_id = pi_user_id
       ORDER BY um.remna_user_id DESC
       LIMIT 1;

      UPDATE vpn.subscribe
         SET tariff_id    = pi_tariff_id,
             device_limit = v_device_limit,
             sub_price    = v_daily_price,
             expire_ts    = v_expire_ts,
             status       = 'active'
       WHERE id = v_sub_id;

      UPDATE vpn.user_data
         SET status = 'active',
             balance = balance + v_topup_amount
       WHERE id = pi_user_id;
    ELSE
      INSERT INTO vpn.subscribe(
        user_id,
        tariff_id,
        subscribe_url,
        device_limit,
        device_paired,
        sub_price,
        expire_ts,
        status
      )
      SELECT
        pi_user_id,
        pi_tariff_id,
        NULL,
        v_device_limit,
        0,
        t.price,
        v_expire_ts,
        'active'
      FROM vpn.tariff t
      WHERE t.id = pi_tariff_id
      RETURNING id INTO v_sub_id;

      v_subscribe_url := NULL;
      v_remna_user_id := NULL;

      UPDATE vpn.user_data
         SET status = 'active',
             balance = balance + v_topup_amount
       WHERE id = pi_user_id;
    END IF;
  END IF;

  RETURN QUERY
  SELECT
    v_sub_id,
    u.telegram_username::TEXT,
    u.telegram_id,
    v_device_limit,
    v_expire_ts,
    v_internal_squad_name,
    v_remna_user_id,
    v_subscribe_url
  FROM vpn.user_data u
  WHERE u.id = pi_user_id;
END;
$$;
