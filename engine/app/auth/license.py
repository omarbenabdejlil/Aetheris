import hmac
import hashlib
import json
import base64
import uuid
import time
from typing import Dict, Any, Optional

# Master Secret used for signing licenses (stored in server env or secure vault)
LICENSE_MASTER_SECRET = "aetheris-sentinel-master-license-secret-2026-rsa-sha256"

class AetherisLicenseEngine:
    """
    Enterprise License Generator & Verifier modeled after Elastic's license architecture.
    Provides structured, tamper-proof, cryptographically signed JSON & token formats.
    """

    @staticmethod
    def generate_license(
        client_id: str,
        client_name: str,
        tier: str = "ENTERPRISE",
        duration_days: int = 365,
        max_nodes: int = 50,
        features: Optional[list] = None
    ) -> Dict[str, Any]:
        tier = tier.upper()
        now_ms = int(time.time() * 1000)
        expiry_ms = now_ms + (duration_days * 86400 * 1000)
        lic_uid = f"aeth-lic-{uuid.uuid4()}"

        default_features = ["threat_detection", "data_streams", "ilm_automation", "multi_channel_alerts"]
        if tier == "ENTERPRISE":
            default_features.extend(["predictive_ml", "unlimited_nodes", "ebpf_kernel_probe"])
        elif tier == "PRO":
            default_features.extend(["ebpf_kernel_probe"])

        license_doc = {
            "uid": lic_uid,
            "type": tier.lower(),
            "issued_to": client_id,
            "organization": client_name,
            "issuer": "Aetheris Sentinel Global Licensing Authority",
            "issue_date_in_millis": now_ms,
            "expiry_date_in_millis": expiry_ms,
            "max_nodes": max_nodes,
            "features": features or default_features,
            "status": "active"
        }

        # Canonical signature payload
        sign_string = f"{lic_uid}:{client_id}:{tier}:{now_ms}:{expiry_ms}:{max_nodes}"
        signature = hmac.new(
            LICENSE_MASTER_SECRET.encode("utf-8"),
            sign_string.encode("utf-8"),
            hashlib.sha256
        ).hexdigest()

        license_doc["signature"] = signature

        # Generate single-line portable token string (like Elastic License base64 block)
        payload_bytes = json.dumps(license_doc).encode("utf-8")
        raw_b64 = base64.urlsafe_b64encode(payload_bytes).decode("utf-8").rstrip("=")
        token = f"AETH-V1.{raw_b64}.{signature[:16]}"

        return {
            "license_key": token,
            "license_doc": license_doc,
            "expiry_date_in_millis": expiry_ms,
            "tier": tier
        }

    @staticmethod
    def verify_license(token: str) -> Dict[str, Any]:
        """
        Cryptographically validates an Aetheris license token string.
        Returns: { 'valid': bool, 'expired': bool, 'license': dict, 'reason': str }
        """
        if not token or not token.startswith("AETH-V1."):
            return {"valid": False, "expired": True, "reason": "Invalid license prefix/format"}

        parts = token.split(".")
        if len(parts) != 3:
            return {"valid": False, "expired": True, "reason": "Malformed license token format"}

        _, b64_payload, short_sig = parts

        # Restore padding
        padding = 4 - (len(b64_payload) % 4)
        if padding != 4:
            b64_payload += "=" * padding

        try:
            payload_json = base64.urlsafe_b64decode(b64_payload.encode("utf-8")).decode("utf-8")
            lic = json.loads(payload_json)
        except Exception:
            return {"valid": False, "expired": True, "reason": "Corrupted license payload"}

        # Verify signature integrity
        lic_uid = lic.get("uid")
        client_id = lic.get("issued_to")
        tier = lic.get("type", "").upper()
        now_ms = lic.get("issue_date_in_millis")
        expiry_ms = lic.get("expiry_date_in_millis")
        max_nodes = lic.get("max_nodes")

        expected_string = f"{lic_uid}:{client_id}:{tier}:{now_ms}:{expiry_ms}:{max_nodes}"
        expected_sig = hmac.new(
            LICENSE_MASTER_SECRET.encode("utf-8"),
            expected_string.encode("utf-8"),
            hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(lic.get("signature", ""), expected_sig):
            return {"valid": False, "expired": True, "reason": "Tampered or forged license signature"}

        # Check expiration
        current_time_ms = int(time.time() * 1000)
        is_expired = current_time_ms > expiry_ms
        days_left = max(0, int((expiry_ms - current_time_ms) / (86400 * 1000)))

        return {
            "valid": not is_expired,
            "expired": is_expired,
            "days_left": days_left,
            "license": lic,
            "reason": "Expired" if is_expired else "License active and verified"
        }

    @staticmethod
    def extend_license(current_token: str, extra_days: int) -> Dict[str, Any]:
        """Extends an existing license by adding N days to its expiration date."""
        verification = AetherisLicenseEngine.verify_license(current_token)
        lic = verification.get("license") or {}

        client_id = lic.get("issued_to", "unknown")
        client_name = lic.get("organization", client_id)
        tier = lic.get("type", "ENTERPRISE").upper()
        max_nodes = lic.get("max_nodes", 50)

        # Calculate new expiration from current expiration or now (whichever is later)
        now_ms = int(time.time() * 1000)
        base_ms = max(now_ms, lic.get("expiry_date_in_millis", now_ms))
        remaining_days = max(0, int((base_ms - now_ms) / (86400 * 1000)))
        total_days = remaining_days + extra_days

        return AetherisLicenseEngine.generate_license(
            client_id=client_id,
            client_name=client_name,
            tier=tier,
            duration_days=total_days,
            max_nodes=max_nodes,
            features=lic.get("features")
        )
