CREATE OR REPLACE PROCEDURE vpn.update_subscribe(
  pi_subscribe_id  BIGINT,
  pi_subscribe_url VARCHAR(256),
  pi_remna_user_id BIGINT
)
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
  v_user_id BIGINT;
BEGIN
  UPDATE vpn.subscribe
     SET subscribe_url = pi_subscribe_url
   WHERE id = pi_subscribe_id
  RETURNING user_id INTO v_user_id;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'Subscribe % not found', pi_subscribe_id;
  END IF;

  INSERT INTO vpn.user_mapping (user_id, remna_user_id)
  VALUES (v_user_id, pi_remna_user_id)
  ON CONFLICT (user_id, remna_user_id) DO NOTHING;
END;
$$;
