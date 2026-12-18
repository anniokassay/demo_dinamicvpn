INSERT INTO vpn.tariff
  (id, t_name, max_devices, max_added_devices, price, is_allow_add, price_add, traffic_limit, is_public, is_high_priority)
VALUES
  (1, 'Trial',          1, 0, 0,    FALSE,  0,    0, FALSE, FALSE),
  (2, 'Basic',          1, 0, 3.33, FALSE,  0,    0, TRUE,  FALSE),
  (3, 'Pro',            3, 0, 8.33, FALSE,  0,    0, TRUE,  FALSE),
  (4, 'Pro+',           3, 6, 9,    TRUE,   2.4,  0, TRUE,  FALSE),-- +2,4 price per device
  (5, 'Basic_private',  1, 0, 5.5,  FALSE,  0,    0, TRUE,  TRUE), -- выделенные сервера
  (6, 'Pro_private',    3, 0, 14,   FALSE,  0,    0, TRUE,  TRUE), -- выделенные сервера
  (7, 'Pro_private+',   3, 6, 15,   TRUE,   3.8,  0, TRUE,  TRUE); -- выделенные сервера +3.8 price per device