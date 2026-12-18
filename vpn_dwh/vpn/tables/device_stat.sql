CREATE TABLE vpn.device_stat (
  device_id             BIGINT        NOT NULL,
  user_id               BIGINT        NOT NULL,
  total_time_connected  TIME          NOT NULL,
  avg_traffic_used      NUMERIC(20,2) NOT NULL,
  
  CONSTRAINT device_stat_device_fk    FOREIGN KEY (device_id) REFERENCES vpn.device(id) ON DELETE CASCADE,
  CONSTRAINT device_stat_user_data_fk FOREIGN KEY (user_id)   REFERENCES vpn.user_data(id)
);

CREATE INDEX device_stat_user_idx ON vpn.device_stat(user_id);