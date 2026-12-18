CREATE OR REPLACE FUNCTION vpn.check_user(
  pi_telegram_id        BIGINT,
  pi_telegram_username  TEXT,
  pi_referal_userid     BIGINT
)
RETURNS TABLE (
  user_id       BIGINT, 
  is_new_user   BOOLEAN, 
  user_type     INT, 
  subscribe_id  BIGINT
)
LANGUAGE plpgsql
SECURITY DEFINER
AS
$$
DECLARE
  v_user_id      BIGINT;
  v_is_new_user  BOOLEAN := FALSE;
  v_user_type    INT := 0;
  v_subscribe_id BIGINT;
BEGIN
  SELECT 
    u.id    AS user_id,
    CASE u.status
      WHEN 'new'         THEN TRUE
      WHEN 'referal_new' THEN TRUE
      ELSE FALSE
    END   AS is_new_user,
    CASE u.status
      WHEN 'new'         THEN 1
      WHEN 'referal_new' THEN 2
      WHEN 'active'      THEN 3
      WHEN 'expired'     THEN 4
      ELSE 0
    END   AS user_type,
    s.id  AS subscribe_id
  INTO v_user_id, v_is_new_user, v_user_type, v_subscribe_id
  FROM vpn.user_data u
  LEFT JOIN LATERAL (
    SELECT sub.id
      FROM vpn.subscribe sub
     WHERE sub.user_id = u.id
       AND sub.status IN ('active', 'expired')
     ORDER BY CASE sub.status WHEN 'active' THEN 0 ELSE 1 END, sub.id DESC
     LIMIT 1
  ) s ON TRUE
 WHERE u.telegram_id = pi_telegram_id;

  IF v_user_id IS NULL THEN
    INSERT INTO vpn.user_data (
      telegram_id, telegram_username, status, ref_user_id
    )
    VALUES (
      pi_telegram_id,
      pi_telegram_username,
      CASE WHEN pi_referal_userid IS NOT NULL AND pi_referal_userid <> 0 THEN 'referal_new' ELSE 'new' END,
      CASE WHEN pi_referal_userid IS NOT NULL AND pi_referal_userid <> 0 THEN pi_referal_userid ELSE NULL END
    )
    RETURNING 
    id INTO v_user_id;
    v_is_new_user := TRUE;
    v_user_type := CASE 
      WHEN pi_referal_userid IS NOT NULL AND pi_referal_userid <> 0 THEN 2 
      ELSE 1 
    END;
    v_subscribe_id := NULL; 
  END IF;

  RETURN QUERY 
    SELECT v_user_id, v_is_new_user, v_user_type, v_subscribe_id;
END;
$$;
