CREATE OR REPLACE PROCEDURE vpn.create_payment(
  IN pi_user_id       BIGINT,
  IN pi_payment_uuid  VARCHAR(256),
  IN pi_payment_type  VARCHAR(64),
  IN pi_amount        NUMERIC,
  IN pi_status        VARCHAR(256),
  IN pi_purpose       SMALLINT DEFAULT 1,
  IN pi_tariff_id     BIGINT DEFAULT NULL
)
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
BEGIN
  INSERT INTO vpn.payment (
    user_id, transaction_uid, payment_type, purpose, tariff_id, amount, status
  )
  VALUES (
    pi_user_id,
    pi_payment_uuid,
    pi_payment_type,
    pi_purpose,
    pi_tariff_id,
    pi_amount,
    pi_status
  );
END;
$$;