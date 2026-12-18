-- DROP FUNCTION vpn._topup_amount_with_bonus(numeric, numeric);

CREATE OR REPLACE FUNCTION vpn._topup_amount_with_bonus(
  pi_payment_amount NUMERIC,
  pi_daily_price    NUMERIC
)
 RETURNS numeric
 LANGUAGE plpgsql
 IMMUTABLE
AS $function$
DECLARE
  v_paid_days NUMERIC;
BEGIN
  IF pi_payment_amount IS NULL OR pi_payment_amount <= 0 THEN
    RETURN pi_payment_amount;
  END IF;

  IF pi_daily_price IS NULL OR pi_daily_price <= 0 THEN
    RETURN pi_payment_amount;
  END IF;

  v_paid_days := ROUND(pi_payment_amount / pi_daily_price);

  RETURN ROUND(
    CASE v_paid_days
      WHEN 360 THEN pi_payment_amount * 420 / 360
      WHEN 180 THEN pi_payment_amount * 200 / 180
      WHEN 90  THEN pi_payment_amount * 98 / 90
      WHEN 60  THEN pi_payment_amount * 62 / 60
      ELSE pi_payment_amount
    END,
    2
  );
END;
$function$
;
