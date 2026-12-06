import unittest

from mc_client.catalog import Command
from mc_client.completion import suggestions


CATALOG = (
    Command("difficulty", ("/difficulty [peaceful|easy|normal|hard]",)),
    Command("execute", ("/execute (run|if|unless|as)",)),
    Command("gamemode", ("/gamemode <gamemode> [<target>]",)),
    Command("list", ("/list [uuids]",)),
    Command("example:show", ("/example:show view (all|private)",)),
    Command("example:select", ("/example:select <target> (add|remove)",)),
    Command("example:info", ()),
)


class CompletionTest(unittest.TestCase):
    def choices(self, value, cursor=None):
        cursor = len(value) if cursor is None else cursor
        return [item.text for item in suggestions(CATALOG, value, cursor)]

    def test_names_use_catalog_and_preserve_slash(self):
        self.assertEqual(self.choices("/LI"), ["/list"])
        self.assertEqual(self.choices("DI"), ["difficulty"])
        self.assertEqual(self.choices("EXAMPLE:"), ["example:info", "example:select", "example:show"])
        self.assertEqual(self.choices("list"), [])
        self.assertEqual(self.choices(""), [])

    def test_known_literal_arguments_only(self):
        self.assertEqual(self.choices("/difficulty "), ["easy", "hard", "normal", "peaceful"])
        self.assertEqual(self.choices("execute u"), ["unless"])
        self.assertEqual(self.choices("list "), ["uuids"])
        self.assertEqual(self.choices("example:show view "), ["all", "private"])
        self.assertEqual(self.choices("example:show other "), [])
        self.assertEqual(self.choices("gamemode cr"), [])
        self.assertEqual(self.choices("example:select @s "), [])
        self.assertEqual(self.choices("example:info anything"), [])

    def test_replaces_word_at_caret_without_overwriting_other_arguments(self):
        text = "/diXYZ   easy"
        suggestion, = suggestions(CATALOG, text, 3)
        self.assertEqual(suggestion.apply(text), ("/difficulty   easy", len("/difficulty")))
        text = "/difficulty peaZZ  custom"
        suggestion, = suggestions(CATALOG, text, len("/difficulty pea"))
        self.assertEqual(suggestion.apply(text), ("/difficulty peaceful  custom", len("/difficulty peaceful")))
