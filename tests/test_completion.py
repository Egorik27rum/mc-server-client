import unittest

from mc_client.catalog import Command
from mc_client.completion import command_colors, suggestions


CATALOG = (
    Command("difficulty", ("/difficulty [peaceful|easy|normal|hard]",)),
    Command("execute", ("/execute (run|if|unless|as)", "/execute run <command>")),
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

    def test_literal_and_typed_arguments(self):
        self.assertEqual(self.choices("/difficulty "), ["easy", "hard", "normal", "peaceful"])
        self.assertEqual(self.choices("execute u"), ["unless"])
        self.assertEqual(self.choices("list "), ["uuids"])
        self.assertEqual(self.choices("example:show view "), ["all", "private"])
        self.assertEqual(self.choices("example:show other "), [])
        self.assertEqual(self.choices("gamemode cr"), ["creative"])
        self.assertEqual(self.choices("gamemode creative @p"), [])
        self.assertIn("@p", self.choices("gamemode creative @"))
        self.assertEqual(self.choices('example:select @e[name="Alex Smith"] '), ["add", "remove"])
        self.assertEqual(self.choices("execute run diff"), ["difficulty"])
        self.assertEqual(self.choices("execute run difficulty pe"), ["peaceful"])
        self.assertEqual(self.choices("example:info anything"), [])

    def test_replaces_word_at_caret_without_overwriting_other_arguments(self):
        text = "/diXYZ   easy"
        suggestion, = suggestions(CATALOG, text, 3)
        self.assertEqual(suggestion.apply(text), ("/difficulty   easy", len("/difficulty")))
        text = "/difficulty peaZZ  custom"
        suggestion, = suggestions(CATALOG, text, len("/difficulty pea"))
        self.assertEqual(suggestion.apply(text), ("/difficulty peaceful  custom", len("/difficulty peaceful")))

    def test_java_colors_preserve_selectors_and_mark_invalid_literals(self):
        catalog = (*CATALOG, Command("give", ("/give <target> <item> [<count>]",)))
        text = '/give @e[name="Alex Smith"] minecraft:stone 2'
        self.assertEqual([(text[start:end], color) for start, end, color in command_colors(catalog, text)],
                         [("/give", "#aaaaaa"), ('@e[name="Alex Smith"]', "#55ffff"),
                          ("minecraft:stone", "#ffff55"), ("2", "#55ff55")])
        literal = list(command_colors(catalog, "/difficulty normal"))
        invalid = list(command_colors(catalog, "/difficulty wrong"))
        self.assertEqual(literal[-1][-1], "#aaaaaa")
        self.assertEqual(invalid[-1][-1], "#ff5555")
        say = (Command("say", ("/say <message>",)),)
        self.assertEqual(list(command_colors(say, "/say hello world"))[-1], (5, 16, "#55ffff"))
