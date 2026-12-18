-- Срок действия подписки по балансу.
-- Базовая дата — календарный день Europe/Moscow (не CURRENT_DATE сессии/UTC).
-- Пересчёт в 00:00 МСК до списания сдвигает expire на день вперёд;
-- charge_daily в ту же полночь возвращает срок к балансу после списания.
--
-- DROP FUNCTION vpn._expire_ts_from_balance(numeric, numeric, date);

CREATE OR REPLACE FUNCTION vpn._expire_ts_from_balance(
  pi_balance   numeric,
  pi_sub_price numeric,
  pi_base_ts   date DEFAULT NULL
)
RETURNS timestamp with time zone
LANGUAGE plpgsql
STABLE
AS $function$
DECLARE
  v_days        NUMERIC;
  v_base_date   DATE;
  v_expire_date DATE;
BEGIN
  IF pi_sub_price IS NULL OR pi_sub_price <= 0 THEN
    RETURN NULL;
  END IF;

  v_base_date := COALESCE(
    pi_base_ts,
    (clock_timestamp() AT TIME ZONE 'Europe/Moscow')::date
  );

  v_days := pi_balance / pi_sub_price;

  IF v_days <= 0 THEN
    v_expire_date := v_base_date;
  ELSE
    -- Конец календарного дня (base + floor(days)), в зоне Москвы.
    v_expire_date := (v_base_date::timestamp + (v_days * INTERVAL '1 day'))::date;
  END IF;

  -- «23:59:59 этого московского дня» как timestamptz.
  RETURN (v_expire_date::timestamp + TIME '23:59:59')
         AT TIME ZONE 'Europe/Moscow';
END;
$function$;
