-- Ежедневное списание и синхронизация expire_ts / Remnawave.
-- Один раз в сутки в 00:00 Europe/Moscow.
-- pg_cron по умолчанию считает расписание в GMT: 00:00 МСК = 21:00 GMT.
--   SELECT cron.schedule(
--     'charge_daily_subscribe',
--     '0 21 * * *',
--     $$SELECT vpn.charge_daily_subscribe()$$
--   );
-- Если в postgresql.conf задано cron.timezone = 'Europe/Moscow', расписание: '0 0 * * *'.
-- Не планируйте vpn.recalc_subscribe_expire отдельным cron: в 00:00 МСК он
-- сдвигает expire на +1 день до списания, а charge затем откатывает срок.
--
-- DROP FUNCTION vpn.charge_daily_subscribe();

CREATE OR REPLACE FUNCTION vpn.charge_daily_subscribe()
 RETURNS TABLE(user_id bigint, subscribe_id bigint, old_balance numeric, new_balance numeric, is_expired boolean)
 LANGUAGE plpgsql
 SECURITY DEFINER
AS $function$
DECLARE
  v_row RECORD;
  v_new_balance   NUMERIC;
  v_is_expired    BOOLEAN;
  v_remna_user_id BIGINT;
  v_new_expire_ts TIMESTAMPTZ;
  v_moscow_today  DATE := (clock_timestamp() AT TIME ZONE 'Europe/Moscow')::date;
BEGIN
  FOR v_row IN
    SELECT
      u.id                AS user_id,
      u.telegram_id       AS telegram_id,
      u.telegram_username AS telegram_username,
      s.id                AS subscribe_id,
      u.balance           AS old_balance,
      s.sub_price,
      (s.expire_ts AT TIME ZONE 'Europe/Moscow')::date AS expire_dt
    FROM vpn.user_data u
    JOIN vpn.subscribe s ON s.user_id = u.id
   WHERE s.status = 'active'
     AND u.status = 'active'
     AND s.sub_price > 0
     FOR UPDATE OF u, s
  LOOP
    v_new_balance := v_row.old_balance - v_row.sub_price;
    v_is_expired  := v_new_balance <= 0;

    SELECT um.remna_user_id
      INTO v_remna_user_id
      FROM vpn.user_mapping um
     WHERE um.user_id = v_row.user_id
     ORDER BY um.remna_user_id DESC
     LIMIT 1;

    IF v_is_expired THEN
      v_new_balance := 0;

      UPDATE vpn.user_data
         SET balance = 0,
             status  = 'expired'
       WHERE id = v_row.user_id;

      -- Soft-expire: сохраняем subscribe_url и user_mapping для восстановления.
      UPDATE vpn.subscribe
         SET status = 'expired',
             expire_ts = LEAST(COALESCE(expire_ts, clock_timestamp()), clock_timestamp())
       WHERE id = v_row.subscribe_id;

      DELETE FROM vpn.device d
       WHERE d.subscribe_id = v_row.subscribe_id;

      IF v_remna_user_id IS NOT NULL THEN
        PERFORM vpn.remnawave_update_expire(v_remna_user_id, clock_timestamp());
      END IF;

      PERFORM tech.send_telegram_message(
        v_row.telegram_id,
        v_row.telegram_username,
        'Ваша подписка истекла. Пополните баланс, чтобы восстановить доступ по той же ссылке.'
      );
    ELSE
      v_new_expire_ts := vpn._expire_ts_from_balance(
        v_new_balance,
        v_row.sub_price,
        v_moscow_today
      );

      UPDATE vpn.user_data
         SET balance = v_new_balance
       WHERE id = v_row.user_id;

      UPDATE vpn.subscribe
         SET expire_ts = v_new_expire_ts
       WHERE id = v_row.subscribe_id;

      IF v_remna_user_id IS NOT NULL AND v_new_expire_ts IS NOT NULL THEN
        PERFORM vpn.remnawave_update_expire(v_remna_user_id, v_new_expire_ts);
      END IF;

      IF v_row.expire_dt = v_moscow_today + 6 THEN
        PERFORM tech.send_telegram_message(
          v_row.telegram_id,
          v_row.telegram_username,
          'Ваша подписка истекает через 5 дней, не забудьте пополнить баланс'
        );

      ELSIF v_row.expire_dt < v_moscow_today + 3 THEN
        PERFORM tech.send_telegram_message(
          v_row.telegram_id,
          v_row.telegram_username,
          'Ваша подписка истекает в течении трех дней, УСПЕЙТЕ пополнить баланс'
        );
      END IF;

    END IF;
    user_id      := v_row.user_id;
    subscribe_id := v_row.subscribe_id;
    old_balance  := v_row.old_balance;
    new_balance  := v_new_balance;
    is_expired   := v_is_expired;
    RETURN NEXT;
  END LOOP;
END;
$function$;
