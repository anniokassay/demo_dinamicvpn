CREATE OR REPLACE FUNCTION vpn.log_temp_user(
    pi_username VARCHAR,
    pi_remna_user_id BIGINT,
    pi_subscribe_url VARCHAR,
    pi_expire_ts TIMESTAMPTZ,
    pi_client_ip INET DEFAULT NULL,
    pi_vk_user_id BIGINT DEFAULT NULL
)
RETURNS BIGINT
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
    v_id BIGINT;
BEGIN
    INSERT INTO vpn.temp_user (
        username,
        remna_user_id,
        subscribe_url,
        client_ip,
        expire_ts,
        vk_user_id
    )
    VALUES (
        pi_username,
        pi_remna_user_id,
        pi_subscribe_url,
        pi_client_ip,
        pi_expire_ts,
        pi_vk_user_id
    )
    RETURNING id INTO v_id;

    RETURN v_id;
END;
$$;