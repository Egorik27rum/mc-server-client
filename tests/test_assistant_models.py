import json
from threading import Event
import unittest
from unittest.mock import MagicMock, mock_open, patch

from mc_client.assistant import ask


class ProviderModelTest(unittest.TestCase):
    result = {"reply": "ok", "action": "none", "argument": "", "text": ""}

    def test_cli_models_and_default(self):
        for provider, model in (("codex", "gpt-6.2-sol"), ("claude", "sonnet"),
                                ("claude", "claude-sonnet-5"), ("codex", ""), ("claude", "")):
            with self.subTest(provider=provider, model=model):
                process = MagicMock(returncode=0)
                data = self.result if provider == "codex" else {"structured_output": self.result}
                process.communicate.return_value = (json.dumps(data), "")
                with (
                    patch("mc_client.assistant.executable", return_value=[provider]),
                    patch("mc_client.assistant.subprocess.Popen") as launch,
                ):
                    launch.return_value.__enter__.return_value = process
                    self.assertEqual(ask(provider, "", model, [], Event()), self.result)
                args = launch.call_args.args[0]
                if model:
                    self.assertEqual(args[args.index("--model") + 1], model)
                else:
                    self.assertNotIn("--model", args)

    def test_api_sends_exact_model_id_or_default(self):
        response = {"output": [{"type": "message", "content": [
            {"type": "output_text", "text": json.dumps(self.result)},
        ]}]}
        for entry, expected in (("", "gpt-5-mini"), ("ft:gpt-example:org:model", "ft:gpt-example:org:model")):
            with patch("mc_client.assistant.urlopen", mock_open(read_data=json.dumps(response))) as send:
                self.assertEqual(ask("api", "test-token", entry, [], Event()), self.result)
                self.assertEqual(json.loads(send.call_args.args[0].data)["model"], expected)

    def test_rejects_invalid_id_before_launch(self):
        with patch("mc_client.assistant.subprocess.Popen") as launch:
            with self.assertRaises(ValueError):
                ask("codex", "", "--unexpected-flag", [], Event())
            launch.assert_not_called()
