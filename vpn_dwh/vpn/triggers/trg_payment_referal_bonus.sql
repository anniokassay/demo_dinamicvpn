DROP TRIGGER IF EXISTS trg_payment_referal_bonus ON vpn.payment;

-- Успешный платёж привлечённого: пригласившему 10% суммы на баланс.
CREATE TRIGGER trg_payment_referal_bonus
  AFTER UPDATE OF status ON vpn.payment
  FOR EACH ROW
  WHEN (OLD.status = 'pending' AND NEW.status = 'succeeded')
  EXECUTE FUNCTION vpn.trg_user_data_referal_bonus();
