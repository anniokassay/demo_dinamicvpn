DROP FUNCTION IF EXISTS vpn.get_user_device_info(bigint);

CREATE OR REPLACE FUNCTION vpn.get_user_device_info(
  pi_user_id BIGINT
)
RETURNS TABLE (
  device_paired INT,
  device_limit  INT,
  device_name   VARCHAR,
  user_agent    VARCHAR,
  device_hwid   VARCHAR
)
LANGUAGE plpgsql
SECURITY DEFINER
AS
$$
DECLARE
  v_device_paired INT;
  v_device_limit  INT;
BEGIN
  SELECT rd.device_paired, rd.device_limit
    INTO v_device_paired, v_device_limit
    FROM vpn.remnawave_sync_devices(pi_user_id) rd;

  RETURN QUERY
  SELECT
    v_device_paired,
    v_device_limit,
    d.device_name,
    d.user_agent::VARCHAR,
    d.hwid
  FROM vpn.device d
  WHERE d.user_id = pi_user_id;
END;
$$;
