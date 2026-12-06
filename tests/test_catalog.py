import unittest

from mc_client.catalog import Command, load_catalog, parse_catalog


class CatalogTest(unittest.TestCase):
    def test_only_server_help_rows_are_grouped_sorted_and_deduplicated(self):
        log = """[12:00:00] [Async Chat/INFO]: /fake
[12:00:00] [Server thread/WARN]: /fake
[12:00:00] [Server thread/INFO]: [Server] /fake
[12:00:01] [Server thread/INFO]: /weather (clear|rain|thunder)
[12:00:01] [Server thread/INFO]: /list
[12:00:01] [Server thread/INFO]: /?
[12:00:01] [Server thread/INFO]: /list
[04Dec2026 12:00:01.504] [Server thread/INFO] [my.mod/]: /mod:status — Status details
[04Dec2026 12:00:01.504] [Server thread/INFO] [my.mod/]: /mod:reload (all|config)
[04Dec2026 12:00:01.504] [Server thread/INFO] [my.mod/]: /mod:status <target>
[12:00:01] [Server thread/INFO]: /tp -> teleport"""
        commands = parse_catalog(log)
        self.assertEqual(
            commands,
            (Command("?", ("/?",)), Command("list", ("/list",)),
             Command("tp", ("/tp -> teleport",)), Command("weather", ("/weather (clear|rain|thunder)",)),
             Command("mod:reload", ("/mod:reload (all|config)",)),
             Command("mod:status", ("/mod:status", "/mod:status <target>"), "Status details")),
        )
        self.assertEqual(commands[-1].group, "mod")

    def test_no_help_is_reported_as_unavailable(self):
        class Session:
            def send(self, action):
                self.action = action
                return "[12:00:00] [Server thread/INFO]: Started"

        session = Session()
        with self.assertRaises(RuntimeError):
            load_catalog(session)
        self.assertEqual(session.action, "catalog")
