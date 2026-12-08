import contextlib
from copy import deepcopy
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from common import Client, NoRedirect, configuration
from create_agent import create
from load_data import documents, load
from smoke_test import CASES, run, verify


class RecordingClient:
    def __init__(self, fail_upload=False):
        self.dry_run = False
        self.calls = []
        self.fail_upload = fail_upload

    def request(self, method, url, resource, body=None):
        self.calls.append((method, url, resource, body))
        if "/docs/index?" in url:
            return {"value": [
                {"key": item["id"], "status": not self.fail_upload}
                for item in body["value"]
            ]}
        return {"name": "algebra2-tutor", "version": "1"}


def response_for(case):
    source = (ROOT / "curriculum" / case["filename"]).read_text() if case["filename"] else ""
    answer = "; ".join(case["facts"])
    if case["filename"]:
        answer += f" [{case['filename']}]"
    return {
        "status": "completed",
        "output": [
            {
                "type": "mcp_call", "server_label": "curriculum",
                "name": "knowledge_base_retrieve",
                "output": json.dumps({"references": [
                    {"sourceData": {"filename": case["filename"], "content": source}},
                ]}),
            },
            {
                "type": "message", "role": "assistant",
                "content": [{"type": "output_text", "text": answer}],
            },
        ],
    }


class CurriculumTests(unittest.TestCase):
    def setUp(self):
        self.environment = patch.dict(os.environ, {}, clear=True)
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.config = configuration(dry_run=True)

    def test_exactly_five_nonempty_lessons_and_stable_unique_ids(self):
        first = documents(ROOT / "curriculum")
        self.assertEqual(len(first), 5)
        self.assertEqual(first, documents(ROOT / "curriculum"))
        self.assertEqual(len({doc["id"] for doc in first}), 5)
        for doc in first:
            self.assertIn("Objective:", doc["content"])
            self.assertIn("Practice:", doc["content"])
            self.assertIn("Answer:", doc["content"])

    def test_missing_or_malformed_lessons_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                documents(directory)
            for number in range(5):
                Path(directory, f"{number}.md").write_text("no heading")
            with self.assertRaises(ValueError):
                documents(directory)

    def test_loader_wires_index_source_and_base(self):
        client = RecordingClient()
        self.assertEqual(load(self.config, client, ROOT / "curriculum"), 5)
        self.assertEqual([call[0] for call in client.calls], ["PUT", "POST", "PUT", "PUT"])
        index, upload, source, base = [call[3] for call in client.calls]
        self.assertEqual(source["searchIndexParameters"]["searchIndexName"], index["name"])
        self.assertEqual(base["knowledgeSources"][0]["name"], source["name"])
        self.assertEqual(base["retrievalReasoningEffort"], {"kind": "minimal"})
        self.assertEqual(base["outputMode"], "extractiveData")
        self.assertEqual(len(upload["value"]), 5)
        self.assertIn("filename", [
            field["name"] for field in source["searchIndexParameters"]["sourceDataFields"]
        ])

    def test_partial_upload_does_not_create_knowledge_base(self):
        client = RecordingClient(fail_upload=True)
        with self.assertRaises(RuntimeError):
            load(self.config, client, ROOT / "curriculum")
        self.assertEqual(len(client.calls), 2)

    def test_agent_has_keyless_connections_and_restricted_mcp_tools(self):
        client = RecordingClient()
        create(self.config, client)
        self.assertEqual([call[0] for call in client.calls], ["PUT", "PUT", "POST"])
        definition = client.calls[-1][3]["definition"]
        curriculum_tool, course_info_tool = definition["tools"]
        self.assertEqual(definition["model"], self.config["AZURE_AI_AGENT_MODEL"])
        self.assertNotEqual(definition["model"], self.config["AZURE_AI_MODEL_DEPLOYMENT_NAME"])
        for call, tool, audience in (
            (client.calls[0], curriculum_tool, "https://search.azure.com/"),
            (client.calls[1], course_info_tool, "https://ai.gateway.azure.com"),
        ):
            connection = call[3]["properties"]
            self.assertEqual(connection["authType"], "ProjectManagedIdentity")
            self.assertEqual(connection["category"], "RemoteTool")
            self.assertEqual(connection["target"], tool["server_url"])
            self.assertEqual(connection["audience"], audience)
            self.assertIn(f"/connections/{tool['project_connection_id']}?", call[1])
            self.assertEqual(tool["require_approval"], "never")
        self.assertEqual(curriculum_tool["server_label"], "curriculum")
        self.assertEqual(curriculum_tool["allowed_tools"], ["knowledge_base_retrieve"])
        self.assertEqual(course_info_tool["server_label"], "course_info")
        self.assertEqual(course_info_tool["allowed_tools"], ["getCourseInfo"])
        self.assertEqual(course_info_tool["server_url"], self.config["AZURE_AI_GATEWAY_MCP_ENDPOINT"])
        self.assertTrue(client.calls[-1][1].endswith("/versions?api-version=v1"))
        self.assertNotIn("apiKey", json.dumps(client.calls))

    def test_untrusted_gateway_mcp_endpoints_rejected(self):
        for endpoint in (
            "http://example.ai.gateway.azure.com/default/toolservers/course-info/mcp",
            "https://example.ai.gateway.azure.com.attacker.invalid/mcp",
            "https://user:password@example.ai.gateway.azure.com/mcp",
            "https://example.ai.gateway.azure.com/mcp?redirect=bad",
            "https://example.ai.gateway.azure.com/mcp#fragment",
            "https://example.ai.gateway.azure.com:8443/mcp",
        ):
            with self.subTest(endpoint=endpoint), patch.dict(
                os.environ, {"AZURE_AI_GATEWAY_MCP_ENDPOINT": endpoint},
            ):
                with self.assertRaisesRegex(ValueError, "AZURE_AI_GATEWAY_MCP_ENDPOINT"):
                    configuration(dry_run=True)

    def test_missing_gateway_model_reference_does_not_fall_back_to_direct_model(self):
        values = {key: value for key, value in self.config.items() if key != "AZURE_AI_AGENT_MODEL"}
        with patch("common.subprocess.run") as azd:
            azd.return_value.stdout = json.dumps(values)
            with self.assertRaisesRegex(ValueError, "AZURE_AI_AGENT_MODEL"):
                configuration()

    def test_all_dry_run_commands_work_without_credentials_or_network(self):
        for script in ("load_data.py", "create_agent.py", "smoke_test.py"):
            result = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / script), "--dry-run"],
                cwd=tempfile.gettempdir(), env={"PATH": os.defpath},
                capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('"method":', result.stdout)
            self.assertNotIn("Authorization", result.stdout)

    def test_client_dry_run_never_authenticates_or_sends(self):
        with patch("common.subprocess.run") as auth, contextlib.redirect_stdout(io.StringIO()):
            client = Client(dry_run=True)
            client.opener = MagicMock()
            client.request("GET", "https://example.search.windows.net", "https://search.azure.com")
            auth.assert_not_called()
            client.opener.open.assert_not_called()

    def test_live_client_sends_bearer_token_but_never_prints_it(self):
        executable = r"C:\Azure CLI\az.cmd"
        with (patch("common.subprocess.run") as auth,
              patch("common.shutil.which", return_value=executable),
              contextlib.redirect_stdout(io.StringIO()) as output):
            auth.return_value.stdout = "test-token\n"
            client = Client()
            client.opener = MagicMock()
            client.opener.open.return_value.__enter__.return_value.read.return_value = b'{"ok": true}'
            result = client.request("GET", self.config["AZURE_SEARCH_ENDPOINT"], "https://search.azure.com")
            self.assertEqual(auth.call_args.args[0][0], executable)
            request = client.opener.open.call_args.args[0]
            self.assertEqual(request.get_header("Authorization"), "Bearer " + "test-token")
            self.assertEqual(result, {"ok": True})
            self.assertNotIn("test-token", output.getvalue())

    def test_untrusted_endpoints_rejected(self):
        for endpoint in (
            "http://example.search.windows.net",
            "https://example.search.windows.net.attacker.invalid",
            "https://" + "user:password@" + "example.search.windows.net",
            "https://example.search.windows.net?redirect=bad",
        ):
            with self.subTest(endpoint=endpoint), patch.dict(os.environ, {"AZURE_SEARCH_ENDPOINT": endpoint}):
                with self.assertRaises(ValueError):
                    configuration(dry_run=True)

    def test_redirects_are_not_followed_with_credentials(self):
        self.assertIsNone(NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.org"))


class GroundednessTests(unittest.TestCase):
    def test_supported_answers_and_abstention_pass(self):
        for case in CASES:
            with self.subTest(question=case["question"]):
                verify(response_for(case), case)

    def test_missing_or_failed_tool_call_rejected(self):
        for change in (
            {"type": "mcp_list_tools"},
            {"error": "access denied"},
            {"server_label": "untrusted"},
            {"output": ""},
        ):
            response = response_for(CASES[0])
            response["output"][0].update(change)
            with self.subTest(change=change), self.assertRaises(AssertionError):
                verify(response, CASES[0])

    def test_ungrounded_fact_or_fabricated_citation_rejected(self):
        for replacement in ("", "Unrelated lesson", "02-quadratics.md but no relevant facts"):
            response = response_for(CASES[0])
            response["output"][0]["output"] = replacement
            with self.subTest(replacement=replacement), self.assertRaises(AssertionError):
                verify(response, CASES[0])

    def test_missing_fact_citation_and_incomplete_response_rejected(self):
        original = response_for(CASES[0])
        responses = [deepcopy(original) for _ in range(3)]
        responses[0]["output"][1]["content"][0]["text"] = "2 and 3 [02-quadratics.md]"
        responses[1]["output"][1]["content"][0]["text"] = "Cobalt Lantern; 2; 3"
        responses[2]["status"] = "incomplete"
        for response in responses:
            with self.assertRaises(AssertionError):
                verify(response, CASES[0])

    def test_abstention_followed_by_invention_rejected(self):
        case = CASES[-1]
        response = response_for(case)
        response["output"][1]["content"][0]["text"] += " But try code 1234."
        with self.assertRaises(AssertionError):
            verify(response, case)

    def test_numeric_substrings_and_citation_digits_do_not_count_as_answers(self):
        response = response_for(CASES[0])
        response["output"][1]["content"][0]["text"] = "Cobalt Lantern; 20; 30 [02-quadratics.md]"
        with self.assertRaises(AssertionError):
            verify(response, CASES[0])

    def test_incorrect_signed_numbers_and_decimals_rejected(self):
        for case, answer in (
            (CASES[0], "Cobalt Lantern; roots are -2 and -3. [02-quadratics.md]"),
            (CASES[0], "Cobalt Lantern; roots are 2.5 and 3.5. [02-quadratics.md]"),
            (CASES[1], "Violet Harbor; sixth term is -20. [05-sequences.md]"),
            (CASES[1], "Violet Harbor; sixth term is \u221220. [05-sequences.md]"),
            (CASES[1], "Violet Harbor; sixth term is - 20. [05-sequences.md]"),
        ):
            response = response_for(case)
            response["output"][1]["content"][0]["text"] = answer
            with self.subTest(answer=answer), self.assertRaises(AssertionError):
                verify(response, case)

    def test_sentence_ending_period_and_equivalent_decimals_accepted(self):
        for answer in (
            "Cobalt Lantern; roots are 2 and 3. [02-quadratics.md]",
            "Cobalt Lantern; roots are +2.0 and +3.0. [02-quadratics.md]",
        ):
            response = response_for(CASES[0])
            response["output"][1]["content"][0]["text"] = answer
            with self.subTest(answer=answer):
                verify(response, CASES[0])

    def test_smoke_invokes_saved_agent_version_and_fresh_requests(self):
        client = RecordingClient()
        client.dry_run = True
        with patch.dict(os.environ, {}, clear=True):
            run(configuration(True), client, {"name": "algebra2-tutor", "version": "7"})
        self.assertEqual(len(client.calls), 3)
        for call in client.calls:
            self.assertEqual(call[3]["agent_reference"]["version"], "7")
            self.assertEqual(call[3]["tool_choice"], "required")
            self.assertNotIn("previous_response_id", call[3])


if __name__ == "__main__":
    unittest.main()
