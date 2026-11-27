import unittest
from app.storage.es_templates import get_aetheris_ilm_policy, get_aetheris_index_template
from app.storage.elasticsearch import ElasticsearchDataStreamClient
from app.storage.loki import LokiClient

class TestStorageIntegrations(unittest.TestCase):

    def test_ilm_policy_structure(self):
        policy = get_aetheris_ilm_policy()
        phases = policy["policy"]["phases"]
        self.assertIn("hot", phases)
        self.assertIn("warm", phases)
        self.assertIn("cold", phases)
        self.assertIn("delete", phases)

        # Check production rollover best practices
        hot_rollover = phases["hot"]["actions"]["rollover"]
        self.assertEqual(hot_rollover["max_primary_shard_size"], "30gb")
        self.assertEqual(hot_rollover["max_docs"], 20000000)
        self.assertEqual(hot_rollover["max_age"], "7d")

        # Check warm shrink/forcemerge
        self.assertEqual(phases["warm"]["actions"]["forcemerge"]["max_num_segments"], 1)

    def test_index_template_data_stream_mapping(self):
        template = get_aetheris_index_template("test-policy")
        self.assertIn("data_stream", template)
        self.assertIn("logs-aetheris.*", template["index_patterns"])
        self.assertIn("alerts-aetheris.*", template["index_patterns"])

        settings = template["template"]["settings"]
        self.assertEqual(settings["index.number_of_shards"], 1)
        self.assertEqual(settings["index.codec"], "best_compression")
        self.assertEqual(settings["index.lifecycle.name"], "test-policy")

        mappings = template["template"]["mappings"]["properties"]
        self.assertEqual(mappings["@timestamp"]["type"], "date")
        self.assertEqual(mappings["source_ip"]["type"], "ip")
        self.assertEqual(mappings["status_code"]["type"], "integer")

    def test_es_client_tls_config(self):
        # verify_tls=False must configure ssl context with CERT_NONE
        client_insecure = ElasticsearchDataStreamClient(endpoint=None, verify_tls=False)
        self.assertFalse(client_insecure.verify_tls)
        import ssl
        self.assertEqual(client_insecure.ssl_context.verify_mode, ssl.CERT_NONE)

    def test_es_client_queue_buffering(self):
        # Initialize without endpoint to test local non-blocking buffering
        client = ElasticsearchDataStreamClient(endpoint=None)
        client.index_event({
            "client_id": "test_corp",
            "host": "srv-01",
            "message": "User login ok"
        }, is_alert=False)

        client.index_event({
            "client_id": "test_corp",
            "title": "Brute force attack",
            "severity": "CRITICAL"
        }, is_alert=True)

        self.assertEqual(len(client._queue), 2)
        self.assertEqual(client._queue[0]["stream"], "logs-aetheris.test_corp")
        self.assertEqual(client._queue[1]["stream"], "alerts-aetheris.test_corp")
        self.assertIn("@timestamp", client._queue[0]["doc"])

    def test_loki_client_buffering(self):
        client = LokiClient(endpoint="http://mock-loki:3100")
        client.push_event({
            "client_id": "test_corp",
            "host": "srv-01",
            "level": "ERROR",
            "message": "Database connection refused"
        })
        self.assertEqual(len(client._queue), 1)

if __name__ == "__main__":
    unittest.main()
