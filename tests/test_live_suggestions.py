import json
import unittest
from base64 import urlsafe_b64decode

try:
    from mc_client.qt_connection import live_suggestions
except ImportError:
    live_suggestions = None


@unittest.skipIf(live_suggestions is None, "requires PySide6")
class LiveSuggestionsTest(unittest.TestCase):
    def test_brigadier_ranges_include_slash_and_utf16_and_preserve_suffix(self):
        value = '/execute if entity @e[name="😀"] run function te suffix'
        prefix = value.removesuffix(' suffix')
        cursor = len(prefix.encode("utf-16-le")) // 2

        class Session:
            def send(self, action, request):
                assert action == "suggest"
                _, encoded = request.split()
                assert urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)).decode() == prefix[1:]
                return json.dumps([{"start": cursor - 3, "end": cursor - 1, "text": "test:example"}])

        suggestion, = live_suggestions(Session(), value, cursor)
        completed, _ = suggestion.apply(value)
        self.assertEqual(completed, value.replace("te suffix", "test:example suffix"))
