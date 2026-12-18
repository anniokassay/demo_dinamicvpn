GRANT USAGE ON SCHEMA vpn TO vpn_admin;
  GRANT ALL PRIVILEGES ON TABLE vpn.device_stat   TO vpn_admin;
  GRANT ALL PRIVILEGES ON TABLE vpn.device        TO vpn_admin;
  GRANT ALL PRIVILEGES ON TABLE vpn.order         TO vpn_admin;
  GRANT ALL PRIVILEGES ON TABLE vpn.payment       TO vpn_admin;
  GRANT ALL PRIVILEGES ON TABLE vpn.promocode     TO vpn_admin;
  GRANT ALL PRIVILEGES ON TABLE vpn.subscription  TO vpn_admin;
  GRANT ALL PRIVILEGES ON TABLE vpn.tariff        TO vpn_admin;
  GRANT ALL PRIVILEGES ON TABLE vpn.user_data     TO vpn_admin;
  GRANT ALL PRIVILEGES ON TABLE vpn.user_data     TO fast_api;
  GRANT ALL PRIVILEGES ON TABLE vpn.user_stat     TO vpn_admin;

GRANT USAGE ON SCHEMA vpn                               TO fast_api;