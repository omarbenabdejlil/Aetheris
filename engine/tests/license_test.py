import unittest
import time
from app.auth.license import AetherisLicenseEngine
from app.auth.database import AdmissionDatabase

class TestLicenseAndMultiTenant(unittest.TestCase):

    def test_generate_and_verify_license(self):
        lic = AetherisLicenseEngine.generate_license(
            client_id="banque-populaire",
            client_name="Banque Populaire",
            tier="ENTERPRISE",
            duration_days=365,
            max_nodes=100
        )
        token = lic["license_key"]
        self.assertTrue(token.startswith("AETH-V1."))

        # Verify token
        res = AetherisLicenseEngine.verify_license(token)
        self.assertTrue(res["valid"])
        self.assertFalse(res["expired"])
        self.assertEqual(res["license"]["issued_to"], "banque-populaire")
        self.assertEqual(res["license"]["type"], "enterprise")
        self.assertGreaterEqual(res["days_left"], 364)

    def test_tampered_license_rejected(self):
        lic = AetherisLicenseEngine.generate_license("client-x", "Client X")
        token = lic["license_key"]
        # Tamper payload
        parts = token.split(".")
        tampered_token = f"AETH-V1.{parts[1]}A.{parts[2]}"
        res = AetherisLicenseEngine.verify_license(tampered_token)
        self.assertFalse(res["valid"])

    def test_extend_license(self):
        lic = AetherisLicenseEngine.generate_license("client-renew", "Client Renew", duration_days=30)
        extended = AetherisLicenseEngine.extend_license(lic["license_key"], extra_days=365)
        res = AetherisLicenseEngine.verify_license(extended["license_key"])
        self.assertTrue(res["valid"])
        self.assertGreaterEqual(res["days_left"], 390)

    def test_database_client_and_user_creation(self):
        db = AdmissionDatabase()
        client_id = f"tenant-{int(time.time())}"
        created = db.create_client_with_license(
            client_id=client_id,
            name="Tenant Corp",
            tier="PRO",
            duration_days=90,
            user_password="TenantPassword2026!"
        )
        self.assertEqual(created["client_id"], client_id)
        self.assertTrue(created["license_key"].startswith("AETH-V1."))

        # Verify user can authenticate
        user = db.authenticate_user(f"client-{client_id}", "TenantPassword2026!")
        self.assertIsNotNone(user)
        self.assertEqual(user["role"], "client")
        self.assertEqual(user["client_id"], client_id)

        # Test extend
        ext = db.extend_client_license(client_id, extra_days=30)
        self.assertIsNotNone(ext)
        client = db.get_client(client_id)
        self.assertGreaterEqual(client["days_left"], 115)

if __name__ == "__main__":
    unittest.main()
