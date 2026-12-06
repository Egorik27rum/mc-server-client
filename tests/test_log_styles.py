import unittest

from mc_client.log_styles import PREFIX_LIMIT, log_level, split_log


class LogStyleTest(unittest.TestCase):
    def test_only_structured_levels_change_color(self):
        cases = {
            "[05:18:42] [Server thread/WARN]: Slow tick": "warning",
            "[04Dec2026 04:53:19.566] [main/INFO] [logger/]: [ERROR] payload": "info",
            "[04Dec2026 04:53:19.566] [main/FATAL] [logger/]: startup failed": "error",
            "[WARNING]: reported by a wrapper": "warning",
            "[ERROR] reported by a wrapper": "error",
            "[05:18:42] [Server thread/DEBUG]: debugging": "neutral",
            "<player> [ERROR] a message": "neutral",
            "[05:18:42] [Server thread/INFO]: <player> ERROR": "info",
            "  at org.example.Method.run(Method.java:7)": "neutral",
            "[Журнал] Переподключение": "neutral",
        }
        for line, expected in cases.items():
            with self.subTest(line=line):
                self.assertEqual(log_level(line), expected)

    def test_continuation_does_not_start_a_new_level(self):
        initial = "[01:02:03] [main/ERROR]: " + "x" * 4096
        segments, pending, correction = split_log(initial, "")
        self.assertEqual(segments, [(initial, "error")])
        self.assertEqual(len(pending), PREFIX_LIMIT)
        self.assertIsNone(correction)

        continuation = "[WARN] still part of the preceding line\n"
        source = continuation + "[INFO] new line\nuntagged"
        segments, pending, correction = split_log(source, pending)
        self.assertEqual(segments, [
            (continuation, "error"), ("[INFO] new line\n", "info"), ("untagged", "neutral"),
        ])
        self.assertEqual(pending, "untagged")
        self.assertIsNone(correction)
        self.assertEqual("".join(segment for segment, _ in segments), source)

    def test_level_prefix_can_span_two_chunks(self):
        segments, pending, correction = split_log("[15:37:09] [main/WA", "")
        self.assertEqual(segments, [("[15:37:09] [main/WA", "neutral")])
        self.assertIsNone(correction)

        segments, pending, correction = split_log("RN]: test\n", pending)
        self.assertEqual(segments, [("RN]: test\n", "warning")])
        self.assertEqual(pending, "")
        self.assertEqual(correction, "warning")
