import unittest
import time
from app.auth.security import (
    hash_password,
    verify_password,
    generate_api_key,
    hash_api_key,
    create_session_token,
    verify_session_token
)
from app.auth.database import AdmissionDatabase

class TestAuthAndAdmission(unittest.TestCase):

    def test_password_hashing_and_verification(self):
        pwd = "SecretAetherisPassword2026!"
        h = hash_password(pwd)
        self.assertTrue(verify_password(pwd, h))
        self.assertFalse(verify_password("WrongPassword", h))

    def test_session_token_lifecycle(self):
        token = create_session_token({"username": "admin", "role": "admin"})
        self.assertIsNotNone(token)
        payload = verify_session_token(token)
        self.assertIsNotNone(payload)
        self.assertEqual(payload["username"], "admin")

        # Invalid token must fail
        self.assertIsNone(verify_session_token("tampered.token"))

    def test_api_key_generation(self):
        key = generate_api_key("aeth_prod")
        self.assertTrue(key.startswith("aeth_prod_"))
        digest = hash_api_key(key)
        self.assertEqual(len(digest), 64)

    def test_admission_lifecycle(self):
        db = AdmissionDatabase()
        test_client = f"client-test-{int(time.time())}"

        # 1. Unadmitted client check
        self.assertFalse(db.is_client_admitted(test_client))

        # 2. Approve client
        updated = db.set_client_status(test_client, "APPROVED", approved_by="admin")
        self.assertTrue(updated)
        self.assertTrue(db.is_client_admitted(test_client))

        # 3. Revoke client
        updated = db.set_client_status(test_client, "REVOKED", approved_by="admin")
        self.assertTrue(updated)
        self.assertFalse(db.is_client_admitted(test_client))

if __name__ == "__main__":
    unittest.main()
