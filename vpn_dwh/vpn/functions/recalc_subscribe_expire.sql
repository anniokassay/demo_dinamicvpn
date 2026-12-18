-- Пересчёт expire_ts из текущего баланса (Europe/Moscow).
-- Вызывать после изменения баланса (topup/charge/bonus), не как cron.
-- Почасовой запуск в 00:00 МСК сдвигает expire на +1 день, пока charge ещё не списал.
-- При cron.timezone = GMT это 21:00 GMT; charge на '0 0 * * *' тогда срабатывает в 00:00 GMT.
--
-- DROP FUNCTION vpn.recalc_subscribe_expire();

CREATE OR REPLACE FUNCTION vpn.recalc_subscribe_expire()
 RETURNS TABLE(subscribe_id bigint, user_id bigint, remna_user_id bigint, old_expire_ts timestamp with time zone, new_expire_ts timestamp with time zone)
 LANGUAGE plpgsql
 SECURITY DEFINER
AS $function$
DECLARE
  v_row RECORD;
  v_moscow_today DATE := (clock_timestamp() AT TIME ZONE 'Europe/Moscow')::date;
BEGIN
  FOR v_row IN
    SELECT
      s.id          AS subscribe_id,
      s.user_id,
      s.expire_ts   AS old_expire_ts,
      vpn._expire_ts_from_balance(u.balance, s.sub_price, v_moscow_today) AS new_expire_ts,
      (
        SELECT um.remna_user_id
          FROM vpn.user_mapping um
         WHERE um.user_id = s.user_id
         ORDER BY um.remna_user_id DESC
         LIMIT 1
      ) AS remna_user_id
    FROM vpn.subscribe s
    JOIN vpn.user_data u ON u.id = s.user_id
   WHERE s.status = 'active'
     AND u.status = 'active'
     AND s.sub_price > 0
     FOR UPDATE OF s, u
  LOOP
    IF v_row.new_expire_ts IS NULL THEN
      CONTINUE;
    END IF;

    IF v_row.old_expire_ts IS NOT DISTINCT FROM v_row.new_expire_ts THEN
      CONTINUE;
    END IF;

    UPDATE vpn.subscribe
       SET expire_ts = v_row.new_expire_ts
     WHERE id = v_row.subscribe_id;

    IF v_row.remna_user_id IS NOT NULL THEN
      PERFORM vpn.remnawave_update_expire(v_row.remna_user_id, v_row.new_expire_ts);
    END IF;

    subscribe_id  := v_row.subscribe_id;
    user_id       := v_row.user_id;
    remna_user_id := v_row.remna_user_id;
    old_expire_ts := v_row.old_expire_ts;
    new_expire_ts := v_row.new_expire_ts;
    RETURN NEXT;
  END LOOP;
END;
$function$;
