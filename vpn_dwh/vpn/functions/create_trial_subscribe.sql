-- Одноразовая тестовая подписка Basic на N дней для нового пользователя.
CREATE OR REPLACE FUNCTION vpn.create_trial_subscribe(
  pi_user_id BIGINT,
  pi_days    INT DEFAULT 3
)
RETURNS TABLE (
  subscribe_id        BIGINT,
  telegram_username   TEXT,
  telegram_id         BIGINT,
  device_limit        INT,
  expire_ts           TIMESTAMPTZ,
  internal_squad_name TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
  v_status              VARCHAR(32);
  v_trial_used          BOOLEAN;
  v_sub_id              BIGINT;
  v_tariff_id           BIGINT;
  v_device_limit        INT;
  v_sub_price           NUMERIC(20,2);
  v_balance             NUMERIC(20,2);
  v_expire_ts           TIMESTAMPTZ;
  v_internal_squad_name TEXT;
BEGIN
  IF pi_days IS NULL OR pi_days <= 0 THEN
    RAISE EXCEPTION 'Trial days must be positive, got %', pi_days;
  END IF;

  SELECT u.status, u.trial_used
    INTO v_status, v_trial_used
    FROM vpn.user_data u
   WHERE u.id = pi_user_id
   FOR UPDATE;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'User % not found', pi_user_id;
  END IF;

  IF v_trial_used THEN
    RAISE EXCEPTION 'Trial already used for user %', pi_user_id;
  END IF;

  IF v_status NOT IN ('new', 'referal_new') THEN
    RAISE EXCEPTION 'User % is not eligible for trial (status=%)', pi_user_id, v_status;
  END IF;

  IF EXISTS (
    SELECT 1
      FROM vpn.subscribe s
     WHERE s.user_id = pi_user_id
       AND s.status IN ('active', 'expired')
  ) THEN
    RAISE EXCEPTION 'User % already has a subscribe', pi_user_id;
  END IF;

  SELECT t.id,
         t.max_devices,
         t.price,
         CASE WHEN t.is_high_priority THEN 'high_priority' ELSE 'basic' END
    INTO v_tariff_id, v_device_limit, v_sub_price, v_internal_squad_name
    FROM vpn.tariff t
   WHERE t.t_name = 'Basic'
   LIMIT 1;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'Tariff Basic not found';
  END IF;

  v_balance := v_sub_price * pi_days;
  v_expire_ts := vpn._expire_ts_from_balance(v_balance, v_sub_price);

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
  VALUES (
    pi_user_id,
    v_tariff_id,
    NULL,
    v_device_limit,
    0,
    v_sub_price,
    v_expire_ts,
    'active'
  )
  RETURNING id INTO v_sub_id;

  -- Сначала баланс и trial_used, затем status — чтобы реферальный триггер
  -- (referal_new -> active) не начислил бонус за бесплатный trial.
  UPDATE vpn.user_data
     SET balance = v_balance,
         trial_used = TRUE
   WHERE id = pi_user_id;

  UPDATE vpn.user_data
     SET status = 'active'
   WHERE id = pi_user_id;

  RETURN QUERY
  SELECT
    v_sub_id,
    u.telegram_username::TEXT,
    u.telegram_id,
    v_device_limit,
    v_expire_ts,
    v_internal_squad_name
  FROM vpn.user_data u
  WHERE u.id = pi_user_id;
END;
$$;
