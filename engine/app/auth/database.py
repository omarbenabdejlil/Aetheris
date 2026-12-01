import os
import sqlite3
import logging
import time
from typing import Dict, Any, List, Optional
from .security import hash_password, verify_password, hash_api_key
from .license import AetherisLicenseEngine

logger = logging.getLogger("aetheris.auth.db")

class AdmissionDatabase:
    """
    Multi-Tenant Database Manager with Professional Cryptographic Licensing.
    Features:
    - PostgreSQL connection with graceful SQLite fallback
    - Client admission states: APPROVED / PENDING / REVOKED
    - Cryptographic Elastic-like licenses (AETH-V1 tokens with HMAC-SHA256 signature)
    - Dynamic duration extension (+30 days, +1 year, etc.)
    - Client user provisioning (role: 'client', client_id binding for isolated dashboards)
    """

    def __init__(self, db_url: Optional[str] = None):
        self.db_url = db_url or os.getenv("POSTGRES_URL") or os.getenv("DATABASE_URL")
        self.sqlite_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
            "aetheris_admission.db"
        )
        self.is_postgres_connected = False
        self.engine_type = "SQLite (Local Fallback)"
        self._test_and_init()

    def _test_and_init(self):
        if self.db_url and self.db_url.startswith("postgres"):
            try:
                import psycopg2
                conn = psycopg2.connect(self.db_url, connect_timeout=3)
                conn.close()
                self.is_postgres_connected = True
                self.engine_type = "PostgreSQL"
                logger.info(f"Connected to PostgreSQL database: {self.db_url}")
            except Exception as e:
                self.is_postgres_connected = False
                self.engine_type = "SQLite (Fallback - PG Injoignable)"
                logger.warning(f"PostgreSQL connection failed ({e}). Operating on SQLite fallback.")
        else:
            self.is_postgres_connected = False
            self.engine_type = "SQLite (Local)"

        self._init_db()

    def _get_connection(self):
        if self.is_postgres_connected:
            try:
                import psycopg2
                return psycopg2.connect(self.db_url)
            except Exception:
                self.is_postgres_connected = False
                self.engine_type = "SQLite (Fallback - PG Injoignable)"

        conn = sqlite3.connect(self.sqlite_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        """Initializes tables for Users and Client Admissions with License schemas."""
        conn = self._get_connection()
        cursor = conn.cursor()

        # Users table (with client_id for multi-tenant isolation)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT,
            password_hash TEXT NOT NULL,
            role TEXT DEFAULT 'auditor',
            client_id TEXT,
            is_active INTEGER DEFAULT 1,
            created_at REAL
        );
        """ if not self.is_postgres_connected else """
        CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            username VARCHAR(64) UNIQUE NOT NULL,
            email VARCHAR(128),
            password_hash VARCHAR(256) NOT NULL,
            role VARCHAR(32) DEFAULT 'auditor',
            client_id VARCHAR(64),
            is_active INTEGER DEFAULT 1,
            created_at DOUBLE PRECISION
        );
        """)

        # Migration safe check for client_id column in users table
        try:
            if not self.is_postgres_connected:
                cursor.execute("ALTER TABLE users ADD COLUMN client_id TEXT")
            else:
                cursor.execute("ALTER TABLE users ADD COLUMN client_id VARCHAR(64)")
            conn.commit()
        except Exception:
            pass # column already exists

        # Client Admissions table with license data
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS client_admissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            client_id TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            environment TEXT DEFAULT 'production',
            status TEXT DEFAULT 'PENDING',
            license_key TEXT,
            license_tier TEXT DEFAULT 'ENTERPRISE',
            expires_at REAL,
            max_nodes INTEGER DEFAULT 50,
            api_key_hash TEXT,
            created_at REAL,
            approved_by TEXT
        );
        """ if not self.is_postgres_connected else """
        CREATE TABLE IF NOT EXISTS client_admissions (
            id SERIAL PRIMARY KEY,
            client_id VARCHAR(64) UNIQUE NOT NULL,
            name VARCHAR(128) NOT NULL,
            environment VARCHAR(32) DEFAULT 'production',
            status VARCHAR(32) DEFAULT 'PENDING',
            license_key TEXT,
            license_tier VARCHAR(32) DEFAULT 'ENTERPRISE',
            expires_at DOUBLE PRECISION,
            max_nodes INTEGER DEFAULT 50,
            api_key_hash VARCHAR(128),
            created_at DOUBLE PRECISION,
            approved_by VARCHAR(64)
        );
        """)

        # Migration safe check for license columns
        for col, col_type in [("license_key", "TEXT"), ("license_tier", "VARCHAR(32)"), ("expires_at", "DOUBLE PRECISION" if self.is_postgres_connected else "REAL"), ("max_nodes", "INTEGER")]:
            try:
                cursor.execute(f"ALTER TABLE client_admissions ADD COLUMN {col} {col_type}")
                conn.commit()
            except Exception:
                pass

        # Seed default super admin user if not exists
        check_user_q = "SELECT id FROM users WHERE username = %s" if self.is_postgres_connected else "SELECT id FROM users WHERE username = ?"
        cursor.execute(check_user_q, ("admin",))
        if not cursor.fetchone():
            default_hash = hash_password("aetheris2026!")
            if not self.is_postgres_connected:
                cursor.execute(
                    "INSERT INTO users (username, email, password_hash, role, client_id, is_active, created_at) VALUES (?, ?, ?, ?, NULL, 1, ?)",
                    ("admin", "admin@aetheris.internal", default_hash, "admin", time.time())
                )
            else:
                cursor.execute(
                    "INSERT INTO users (username, email, password_hash, role, client_id, is_active, created_at) VALUES (%s, %s, %s, %s, NULL, 1, %s)",
                    ("admin", "admin@aetheris.internal", default_hash, "admin", time.time())
                )
            conn.commit()
            logger.info("Created default administrator account: admin")

        # Seed demo client admission with generated cryptographic enterprise license
        check_client_q = "SELECT id, license_key FROM client_admissions WHERE client_id = %s" if self.is_postgres_connected else "SELECT id, license_key FROM client_admissions WHERE client_id = ?"
        cursor.execute(check_client_q, ("conf-demo-corp",))
        row = cursor.fetchone()
        if not row:
            lic = AetherisLicenseEngine.generate_license(
                client_id="conf-demo-corp",
                client_name="Conference Demo Corporation",
                tier="ENTERPRISE",
                duration_days=365,
                max_nodes=100
            )
            expires_ts = lic["expiry_date_in_millis"] / 1000.0
            if not self.is_postgres_connected:
                cursor.execute(
                    "INSERT INTO client_admissions (client_id, name, environment, status, license_key, license_tier, expires_at, max_nodes, created_at, approved_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    ("conf-demo-corp", "Conference Demo Corporation", "production", "APPROVED", lic["license_key"], "ENTERPRISE", expires_ts, 100, time.time(), "admin")
                )
            else:
                cursor.execute(
                    "INSERT INTO client_admissions (client_id, name, environment, status, license_key, license_tier, expires_at, max_nodes, created_at, approved_by) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    ("conf-demo-corp", "Conference Demo Corporation", "production", "APPROVED", lic["license_key"], "ENTERPRISE", expires_ts, 100, time.time(), "admin")
                )
            conn.commit()
            logger.info("Created demo client 'conf-demo-corp' with 1-Year Enterprise License")

        conn.close()

    def authenticate_user(self, username: str, password: str) -> Optional[Dict[str, Any]]:
        conn = self._get_connection()
        cursor = conn.cursor()
        q = "SELECT id, username, email, password_hash, role, client_id, is_active FROM users WHERE username = %s" if self.is_postgres_connected else "SELECT id, username, email, password_hash, role, client_id, is_active FROM users WHERE username = ?"
        cursor.execute(q, (username,))
        row = cursor.fetchone()
        conn.close()

        if row:
            if not self.is_postgres_connected:
                user = dict(row)
            else:
                user = {
                    "id": row[0],
                    "username": row[1],
                    "email": row[2],
                    "password_hash": row[3],
                    "role": row[4],
                    "client_id": row[5],
                    "is_active": row[6]
                }

            if user["is_active"] and verify_password(password, user["password_hash"]):
                user.pop("password_hash", None)
                return user
        return None

    def list_clients(self) -> List[Dict[str, Any]]:
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id, client_id, name, environment, status, license_key, license_tier, expires_at, max_nodes, created_at, approved_by FROM client_admissions ORDER BY created_at DESC")
        rows = cursor.fetchall()
        conn.close()

        result = []
        now = time.time()
        for r in rows:
            if not self.is_postgres_connected:
                d = dict(r)
            else:
                d = {
                    "id": r[0],
                    "client_id": r[1],
                    "name": r[2],
                    "environment": r[3],
                    "status": r[4],
                    "license_key": r[5],
                    "license_tier": r[6],
                    "expires_at": r[7],
                    "max_nodes": r[8],
                    "created_at": r[9],
                    "approved_by": r[10]
                }

            # Calculate remaining days and expiration state
            exp = d.get("expires_at") or (now + 86400 * 30)
            d["days_left"] = max(0, int((exp - now) / 86400))
            d["is_expired"] = now > exp
            result.append(d)
        return result

    def get_client(self, client_id: str) -> Optional[Dict[str, Any]]:
        conn = self._get_connection()
        cursor = conn.cursor()
        q = "SELECT id, client_id, name, environment, status, license_key, license_tier, expires_at, max_nodes, created_at, approved_by FROM client_admissions WHERE client_id = %s" if self.is_postgres_connected else "SELECT id, client_id, name, environment, status, license_key, license_tier, expires_at, max_nodes, created_at, approved_by FROM client_admissions WHERE client_id = ?"
        cursor.execute(q, (client_id,))
        r = cursor.fetchone()
        conn.close()

        if not r:
            return None

        if not self.is_postgres_connected:
            d = dict(r)
        else:
            d = {
                "id": r[0], "client_id": r[1], "name": r[2], "environment": r[3], "status": r[4],
                "license_key": r[5], "license_tier": r[6], "expires_at": r[7], "max_nodes": r[8],
                "created_at": r[9], "approved_by": r[10]
            }
        now = time.time()
        exp = d.get("expires_at") or (now + 86400 * 30)
        d["days_left"] = max(0, int((exp - now) / 86400))
        d["is_expired"] = now > exp
        return d

    def create_client_with_license(
        self,
        client_id: str,
        name: str,
        environment: str = "production",
        tier: str = "ENTERPRISE",
        duration_days: int = 365,
        max_nodes: int = 50,
        user_password: Optional[str] = None
    ) -> Dict[str, Any]:
        """Creates client admission, generates cryptographic Elastic-style license, and provisions client user."""
        lic = AetherisLicenseEngine.generate_license(
            client_id=client_id,
            client_name=name,
            tier=tier,
            duration_days=duration_days,
            max_nodes=max_nodes
        )
        expires_ts = lic["expiry_date_in_millis"] / 1000.0

        conn = self._get_connection()
        cursor = conn.cursor()

        # Insert client admission
        if not self.is_postgres_connected:
            cursor.execute(
                "INSERT OR REPLACE INTO client_admissions (client_id, name, environment, status, license_key, license_tier, expires_at, max_nodes, created_at, approved_by) VALUES (?, ?, ?, 'APPROVED', ?, ?, ?, ?, ?, 'admin')",
                (client_id, name, environment, lic["license_key"], tier, expires_ts, max_nodes, time.time())
            )
        else:
            cursor.execute("""
                INSERT INTO client_admissions (client_id, name, environment, status, license_key, license_tier, expires_at, max_nodes, created_at, approved_by)
                VALUES (%s, %s, %s, 'APPROVED', %s, %s, %s, %s, %s, 'admin')
                ON CONFLICT (client_id) DO UPDATE SET
                    license_key = EXCLUDED.license_key,
                    license_tier = EXCLUDED.license_tier,
                    expires_at = EXCLUDED.expires_at,
                    max_nodes = EXCLUDED.max_nodes,
                    status = 'APPROVED';
            """, (client_id, name, environment, lic["license_key"], tier, expires_ts, max_nodes, time.time()))

        # If user_password provided, provision a client tenant user
        if user_password:
            username = f"client-{client_id}"
            pwd_hash = hash_password(user_password)
            if not self.is_postgres_connected:
                cursor.execute(
                    "INSERT OR REPLACE INTO users (username, email, password_hash, role, client_id, is_active, created_at) VALUES (?, ?, ?, 'client', ?, 1, ?)",
                    (username, f"{client_id}@client.aetheris", pwd_hash, client_id, time.time())
                )
            else:
                cursor.execute("""
                    INSERT INTO users (username, email, password_hash, role, client_id, is_active, created_at)
                    VALUES (%s, %s, %s, 'client', %s, 1, %s)
                    ON CONFLICT (username) DO UPDATE SET
                        password_hash = EXCLUDED.password_hash,
                        client_id = EXCLUDED.client_id;
                """, (username, f"{client_id}@client.aetheris", pwd_hash, client_id, time.time()))

        conn.commit()
        conn.close()

        return {
            "client_id": client_id,
            "license_key": lic["license_key"],
            "tier": tier,
            "expires_at": expires_ts,
            "duration_days": duration_days,
            "client_username": f"client-{client_id}" if user_password else None
        }

    def extend_client_license(self, client_id: str, extra_days: int) -> Optional[Dict[str, Any]]:
        """Extends license duration by N days and updates database record."""
        client = self.get_client(client_id)
        if not client:
            return None

        current_token = client.get("license_key")
        if not current_token:
            new_lic = AetherisLicenseEngine.generate_license(client_id, client.get("name", client_id), duration_days=extra_days)
        else:
            new_lic = AetherisLicenseEngine.extend_license(current_token, extra_days=extra_days)

        new_expires_ts = new_lic["expiry_date_in_millis"] / 1000.0
        conn = self._get_connection()
        cursor = conn.cursor()
        q = "UPDATE client_admissions SET license_key = %s, expires_at = %s, status = 'APPROVED' WHERE client_id = %s" if self.is_postgres_connected else "UPDATE client_admissions SET license_key = ?, expires_at = ?, status = 'APPROVED' WHERE client_id = ?"
        cursor.execute(q, (new_lic["license_key"], new_expires_ts, client_id))
        conn.commit()
        conn.close()

        return {
            "client_id": client_id,
            "license_key": new_lic["license_key"],
            "expires_at": new_expires_ts,
            "extended_by_days": extra_days
        }

    def set_client_status(self, client_id: str, status: str, approved_by: str = "admin") -> bool:
        conn = self._get_connection()
        cursor = conn.cursor()
        q = "UPDATE client_admissions SET status = %s, approved_by = %s WHERE client_id = %s" if self.is_postgres_connected else "UPDATE client_admissions SET status = ?, approved_by = ? WHERE client_id = ?"
        cursor.execute(q, (status, approved_by, client_id))
        updated = cursor.rowcount > 0
        conn.commit()
        conn.close()
        return updated

    def is_client_admitted(self, client_id: str) -> bool:
        client = self.get_client(client_id)
        if not client:
            self.request_admission(client_id=client_id, name=f"Auto-Discovered ({client_id})")
            return False

        if client.get("status") != "APPROVED":
            return False

        # Verify license is not expired
        if client.get("is_expired"):
            logger.warning(f"Client {client_id} rejected: License expired on {client.get('expires_at')}")
            return False

        return True

    def request_admission(self, client_id: str, name: str, environment: str = "production") -> bool:
        conn = self._get_connection()
        cursor = conn.cursor()
        lic = AetherisLicenseEngine.generate_license(client_id, name, tier="TRIAL", duration_days=30)
        expires_ts = lic["expiry_date_in_millis"] / 1000.0
        try:
            q = "INSERT INTO client_admissions (client_id, name, environment, status, license_key, license_tier, expires_at, max_nodes, created_at) VALUES (%s, %s, %s, 'PENDING', %s, 'TRIAL', %s, 10, %s)" if self.is_postgres_connected else "INSERT INTO client_admissions (client_id, name, environment, status, license_key, license_tier, expires_at, max_nodes, created_at) VALUES (?, ?, ?, 'PENDING', ?, 'TRIAL', ?, 10, ?)"
            cursor.execute(q, (client_id, name, environment, lic["license_key"], expires_ts, time.time()))
            conn.commit()
            conn.close()
            return True
        except Exception:
            conn.close()
            return False
