-- Единая trigger-функция реферального бонуса:
--   1) user_data: referal_new → active  → пригласившему +1 день (balance += sub_price)
--   2) payment:   pending → succeeded   → пригласившему 10% от суммы платежа
-- После начисления баланс и expire_ts пригласившего пересчитываются.
--
-- DROP FUNCTION IF EXISTS vpn.trg_user_data_referal_bonus();

CREATE OR REPLACE FUNCTION vpn.trg_user_data_referal_bonus()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
AS $function$
DECLARE
  v_ref_user_id   BIGINT;
  v_bonus_amount  NUMERIC(20,2);
  v_sub_id        BIGINT;
  v_sub_price     NUMERIC(20,2);
  v_balance       NUMERIC(20,2);
  v_new_balance   NUMERIC(20,2);
  v_new_expire_ts TIMESTAMPTZ;
  v_remna_user_id BIGINT;
  c_ref_multiply  CONSTANT NUMERIC := 0.1;
BEGIN
  IF TG_TABLE_NAME = 'user_data' THEN
    -- Привлечённый пользователь активировался по реферальной ссылке.
    v_ref_user_id := NEW.ref_user_id;
  ELSIF TG_TABLE_NAME = 'payment' THEN
    -- Привлечённый пользователь успешно оплатил.
    SELECT u.ref_user_id
      INTO v_ref_user_id
      FROM vpn.user_data u
     WHERE u.id = NEW.user_id;

    v_bonus_amount := ROUND(NEW.amount * c_ref_multiply, 2);
  ELSE
    RETURN NEW;
  END IF;

  IF v_ref_user_id IS NULL THEN
    RETURN NEW;
  END IF;

  IF TG_TABLE_NAME = 'payment' AND (v_bonus_amount IS NULL OR v_bonus_amount <= 0) THEN
    RETURN NEW;
  END IF;

  SELECT s.id, s.sub_price, u.balance
    INTO v_sub_id, v_sub_price, v_balance
    FROM vpn.user_data u
    JOIN vpn.subscribe s ON s.user_id = u.id
   WHERE u.id = v_ref_user_id
     AND u.status = 'active'
     AND s.status = 'active'
     AND s.sub_price > 0
   ORDER BY s.id DESC
   LIMIT 1
   FOR UPDATE OF u, s;

  IF v_sub_id IS NULL THEN
    RAISE WARNING 'referal bonus skipped: referrer % has no active subscribe', v_ref_user_id;
    RETURN NEW;
  END IF;

  IF TG_TABLE_NAME = 'user_data' THEN
    -- +1 день = стоимость суток тарифа пригласившего.
    v_bonus_amount := v_sub_price;
  END IF;

  v_new_balance   := v_balance + v_bonus_amount;
  v_new_expire_ts := vpn._expire_ts_from_balance(v_new_balance, v_sub_price);

  UPDATE vpn.user_data
     SET balance = v_new_balance
   WHERE id = v_ref_user_id;

  UPDATE vpn.subscribe
     SET expire_ts = v_new_expire_ts
   WHERE id = v_sub_id;

  SELECT um.remna_user_id
    INTO v_remna_user_id
    FROM vpn.user_mapping um
   WHERE um.user_id = v_ref_user_id
   ORDER BY um.remna_user_id DESC
   LIMIT 1;

  IF v_remna_user_id IS NOT NULL AND v_new_expire_ts IS NOT NULL THEN
    PERFORM vpn.remnawave_update_expire(v_remna_user_id, v_new_expire_ts);
  END IF;

  RETURN NEW;
END;
$function$;
