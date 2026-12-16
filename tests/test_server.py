import json
import unittest
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock, patch

import numpy as np
from fastapi.testclient import TestClient


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = (
            Path(__file__).resolve().parents[1] / "components/onnx-runtime/server"
        ).read_text()
        python_source = source.split("exec python3 << 'EOF'\n", 1)[1].rsplit(
            "\nEOF", 1
        )[0]
        cls.classifier = Mock()
        transformers = ModuleType("transformers")
        transformers.pipeline = Mock(return_value=cls.classifier)
        cls.server = {"__name__": "server_under_test"}
        with patch.dict(
            "sys.modules",
            {"transformers": transformers, "uvicorn": ModuleType("uvicorn")},
        ):
            exec(compile(python_source, "components/onnx-runtime/server", "exec"), cls.server)
        cls.client = TestClient(cls.server["app"])

    def setUp(self):
        self.classifier.reset_mock()
        self.server["mappings_store"].clear()
        self.original_config = self.server["config"].copy()
        self.addCleanup(self.server["config"].update, self.original_config)
        for key in self.server["config"]:
            if key == "detect_networks" or key.endswith("_enabled"):
                self.server["config"][key] = False

    def enable_network_detection(self, *types):
        self.server["config"]["detect_networks"] = True
        for entity_type in types:
            self.server["config"][f"{entity_type}_enabled"] = True

    def assert_restores(self, body, original):
        response = self.client.post(
            "/v1/deanonymize",
            json={"text": body["masked_text"], "request_id": body["request_id"]},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["text"], original)

    def test_anonymize_serializes_numpy_scores_and_offsets(self):
        self.classifier.return_value = [{
            "entity_group": "private_person",
            "word": "Alice",
            "score": np.float32(0.95),
            "start": np.int64(0),
            "end": np.int64(5),
        }]
        response = self.client.post("/v1/anonymize", json={"text": "Alice"})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertAlmostEqual(body["entities"][0]["score"], 0.95, places=6)
        self.assertEqual(body["entities"][0]["start"], 0)
        self.assertEqual(body["entities"][0]["end"], 5)
        self.assertEqual(body["mapping"], {"[PERSON_0]": "Alice"})
        self.assertEqual(body["masked_text"], "[PERSON_0]")
        self.assertIn(body["request_id"], self.server["mappings_store"])

    def test_grouped_label_preserves_reported_span(self):
        text = "Database server at 192.168.1.50"
        self.classifier.return_value = [{
            "entity_group": "private_url",
            "word": ".",
            "score": np.float32(0.577),
            "start": 28,
            "end": 29,
        }]
        response = self.client.post("/v1/anonymize", json={"text": text})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["mapping"], {"[URL_0]": "."})
        self.assertEqual(body["masked_text"], text[:28] + "[URL_0]" + text[29:])
        restored = self.client.post(
            "/v1/deanonymize",
            json={"text": body["masked_text"], "request_id": body["request_id"]},
        )
        self.assertEqual(restored.status_code, 200)
        self.assertEqual(restored.json()["text"], text)

    def test_unaggregated_labels_use_entity_and_strip_boundary_tag(self):
        for prefix in ("B-", "I-", "E-", "S-"):
            with self.subTest(prefix=prefix):
                self.classifier.return_value = [{
                    "entity": prefix + "private_person",
                    "word": "Alice",
                    "score": np.float32(0.95),
                    "start": 0,
                    "end": 5,
                }]
                response = self.client.post(
                    "/v1/anonymize",
                    json={"text": "Alice", "aggregation_strategy": "none"},
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["mapping"], {"[PERSON_0]": "Alice"})
                self.assertEqual(response.json()["masked_text"], "[PERSON_0]")

    def test_classification_serializes_unaggregated_numpy_values(self):
        self.classifier.return_value = [{
            "entity": "B-private_person",
            "word": "Alice",
            "score": np.float32(0.95),
            "index": np.int64(1),
            "start": 0,
            "end": 5,
        }]
        response = self.client.post(
            "/v1/token-classification",
            json={"text": "Alice", "aggregation_strategy": "none"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]["index"], 1)
        self.assertAlmostEqual(response.json()[0]["score"], 0.95, places=6)
        self.classifier.assert_called_once_with("Alice", aggregation_strategy="none")

    def test_empty_entities_preserve_text(self):
        self.classifier.return_value = []
        response = self.client.post("/v1/anonymize", json={"text": "Hello"})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["masked_text"], "Hello")
        self.assertEqual(body["entities"], [])
        self.assertEqual(body["mapping"], {})
        json.dumps(body, allow_nan=False)

    def test_network_spans_replace_partial_model_detection(self):
        self.enable_network_detection("ipv4", "cidr", "hostname")
        text = (
            "Database server at 192.168.1.50 (db.prod.internal) is down. "
            "Also check 10.0.0.5 on network 10.0.0.0/8"
        )
        self.classifier.return_value = [{
            "entity_group": "private_url",
            "word": ".",
            "score": np.float32(0.577),
            "start": 28,
            "end": 29,
        }]
        response = self.client.post("/v1/anonymize", json={"text": text})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(
            body["masked_text"],
            "Database server at [IP_0] ([HOSTNAME_0]) is down. "
            "Also check [IP_1] on network [CIDR_0]",
        )
        self.assertEqual(body["mapping"], {
            "[IP_0]": "192.168.1.50",
            "[HOSTNAME_0]": "db.prod.internal",
            "[IP_1]": "10.0.0.5",
            "[CIDR_0]": "10.0.0.0/8",
        })
        self.assert_restores(body, text)

    def test_network_detection_honors_master_and_type_switches(self):
        self.classifier.return_value = []
        text = "192.168.1.50 db.prod.internal"
        self.server["config"]["ipv4_enabled"] = True
        disabled = self.client.post("/v1/anonymize", json={"text": text})
        self.assertEqual(disabled.json()["masked_text"], text)
        self.server["config"]["detect_networks"] = True
        enabled = self.client.post("/v1/anonymize", json={"text": text})
        self.assertEqual(enabled.json()["masked_text"], "[IP_0] db.prod.internal")
        self.assert_restores(enabled.json(), text)

    def test_validated_network_candidates_and_punctuation(self):
        self.enable_network_detection("ipv4", "ipv6", "cidr", "hostname", "mac_address")
        self.classifier.return_value = []
        cases = [
            ("(192.168.1.50):9090.", "([IP_0]):9090.", {"[IP_0]": "192.168.1.50"}),
            ("[2001:db8::1]:443", "[[IP_0]]:443", {"[IP_0]": "2001:db8::1"}),
            ("::ffff:192.0.2.1", "[IP_0]", {"[IP_0]": "::ffff:192.0.2.1"}),
            ("fe80::1%eth0", "[IP_0]", {"[IP_0]": "fe80::1%eth0"}),
            ("2001:db8::/32", "[CIDR_0]", {"[CIDR_0]": "2001:db8::/32"}),
            ("10.0.0.5/24", "[CIDR_0]", {"[CIDR_0]": "10.0.0.5/24"}),
            ("DB.Prod.Internal.", "[HOSTNAME_0].", {"[HOSTNAME_0]": "DB.Prod.Internal"}),
            ("prod-db-01", "[HOSTNAME_0]", {"[HOSTNAME_0]": "prod-db-01"}),
            ("aa:bb:cc:dd:ee:ff", "[MAC_0]", {"[MAC_0]": "aa:bb:cc:dd:ee:ff"}),
            ("aa-bb-cc-dd-ee-ff", "[MAC_0]", {"[MAC_0]": "aa-bb-cc-dd-ee-ff"}),
            ("999.168.1.50 1.2.3 2026-12-16", "999.168.1.50 1.2.3 2026-12-16", {}),
        ]
        for text, masked, mapping in cases:
            with self.subTest(text=text):
                response = self.client.post("/v1/anonymize", json={"text": text})
                self.assertEqual(response.status_code, 200)
                body = response.json()
                self.assertEqual(body["masked_text"], masked)
                self.assertEqual(body["mapping"], mapping)
                if mapping:
                    self.assert_restores(body, text)

    def test_cidr_switch_is_independent_of_ip_switches(self):
        self.enable_network_detection("cidr")
        self.classifier.return_value = []
        response = self.client.post("/v1/anonymize", json={
            "text": "10.0.0.5/24 2001:db8::/32 10.0.0.5",
        })
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["masked_text"], "[CIDR_0] [CIDR_1] 10.0.0.5")
        self.assert_restores(body, "10.0.0.5/24 2001:db8::/32 10.0.0.5")

    def test_partial_overlaps_mask_union_and_use_original_text(self):
        self.enable_network_detection("ipv4")
        text = "IP 192.168.1.50 secret!"
        self.classifier.return_value = [{
            "entity_group": "secret",
            "word": "normalized model output",
            "score": np.float32(0.8),
            "start": 12,
            "end": len(text) - 1,
        }]
        response = self.client.post("/v1/anonymize", json={"text": text})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["masked_text"], "IP [IP_0]!")
        self.assertEqual(body["mapping"], {"[IP_0]": "192.168.1.50 secret"})
        self.assert_restores(body, text)

    def test_network_detection_keeps_other_model_detections(self):
        self.enable_network_detection("ipv4")
        self.classifier.return_value = [{
            "entity_group": "private_person",
            "word": "Alice",
            "score": np.float32(0.1),
            "start": 0,
            "end": 5,
        }]
        text = "Alice uses 192.168.1.50"
        response = self.client.post("/v1/anonymize", json={"text": text})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["masked_text"], "[PERSON_0] uses [IP_0]")
        self.assert_restores(body, text)

    def test_invalid_detected_offsets_fail_explicitly(self):
        self.classifier.return_value = [{
            "entity_group": "private_person", "word": "Alice",
            "score": 0.9, "start": None, "end": 5,
        }]
        response = self.client.post("/v1/anonymize", json={"text": "Alice"})
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json()["detail"], "Invalid detected entity offsets")

    def test_query_sends_only_masked_user_messages_and_reuses_detections(self):
        self.enable_network_detection("ipv4", "hostname")
        self.classifier.return_value = []
        llm_response = Mock(
            json=Mock(return_value={
                "choices": [{"message": {"content": "Check [IP_0] and [HOSTNAME_0]"}}],
            }),
        )
        self.server["config"].update({
            "llm_endpoint": "https://openrouter.ai/api/v1/chat/completions",
            "llm_api_key": "test-key",
            "llm_model": "test-model",
        })
        messages = [
            {"role": "user", "content": "Check 192.168.1.50 at db.prod.internal"},
            {"role": "assistant", "content": "Checking [IP_0]."},
            {"role": "user", "content": "Retry 192.168.1.50"},
        ]
        with patch("requests.post", return_value=llm_response) as post:
            response = self.client.post("/v1/query", json={
                "messages": messages,
            })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(post.call_args.args[0], self.server["config"]["llm_endpoint"])
        self.assertEqual(post.call_args.kwargs["headers"], {"Authorization": "Bearer test-key"})
        self.assertEqual(post.call_args.kwargs["json"]["model"], "test-model")
        outgoing = post.call_args.kwargs["json"]["messages"]
        self.assertEqual(outgoing, [
            {"role": "user", "content": "Check [IP_0] at [HOSTNAME_0]"},
            {"role": "assistant", "content": "Checking [IP_0]."},
            {"role": "user", "content": "Retry [IP_0]"},
        ])
        self.assertEqual(self.classifier.call_count, 2)
        self.assertEqual(
            response.json()["deanonymized_response"],
            "Check 192.168.1.50 and db.prod.internal",
        )


if __name__ == "__main__":
    unittest.main()
