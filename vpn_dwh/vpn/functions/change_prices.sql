CREATE OR REPLACE FUNCTION vpn.change_prices(
  pi_multiplier NUMERIC
)
RETURNS VOID
LANGUAGE plpgsql
AS $$
BEGIN
  IF pi_multiplier IS NULL OR pi_multiplier <= 0 THEN
    RAISE EXCEPTION 'pi_multiplier must be a positive number';
  END IF;

  UPDATE vpn.tariff
     SET price     = ROUND(price * pi_multiplier, 2),
         price_add = ROUND(price_add * pi_multiplier, 2);

  UPDATE vpn.user_data
     SET balance = ROUND(balance * pi_multiplier, 2);

  UPDATE vpn.subscribe s
     SET sub_price = ROUND(
           t.price
           + GREATEST(0, s.device_limit - t.max_devices) * t.price_add,
           2
         )
    FROM vpn.tariff t
   WHERE t.id = s.tariff_id;
END;
$$;
