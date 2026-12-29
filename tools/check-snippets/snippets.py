"""Reads VS Code snippets and expands them the way the editor does."""
import re

CHOICE = re.compile(r"\$\{(\d+)\|((?:\\.|[^\\|])*)\|\}")
DEFAULT = re.compile(r"\$\{(\d+):([^}]*)\}")
PLAIN = re.compile(r"\$(\d+)")


def indent(text, columns):
    return "\n".join(" " * columns + line if line.strip() else "" for line in text.split("\n"))


def split_choices(text):
    return [re.sub(r"\\([\\,|])", r"\1", choice) for choice in re.split(r"(?<!\\),", text)]


class Snippets:

    def __init__(self, snippets):
        self.snippets = snippets

    def names(self):
        return list(self.snippets)

    def body(self, name):
        return "\n".join(self.snippets[name]["body"]).replace("\t", "  ")

    def choices(self, name):
        """The number of the field with a dropdown, and its choices."""
        match = CHOICE.search(self.body(name))
        return int(match[1]), split_choices(match[2])

    def default(self, name, number):
        """The text a field starts with, so the programs use the names the snippet suggests."""
        return next(text for field, text in DEFAULT.findall(self.body(name)) if int(field) == number)

    def has_broken_choice(self, name):
        """An unescaped '|' ends the list of choices early, and VS Code then inserts the snippet as plain text."""
        body = self.body(name)
        return len(re.findall(r"\$\{\d+\|", body)) != len(CHOICE.findall(body))

    def expand(self, name, fields=None, columns=0):
        """The snippet with {number: text} in its fields. The others keep their default, or stay empty."""
        fields = fields or {}
        lines = []
        for line in self.body(name).split("\n"):
            margin = " " * (len(line) - len(line.lstrip(" ")))

            def field(number, default):
                return fields.get(int(number), default).replace("\n", "\n" + margin)

            line = CHOICE.sub(lambda m: field(m[1], split_choices(m[2])[0]), line)
            line = DEFAULT.sub(lambda m: field(m[1], m[2]), line)
            line = PLAIN.sub(lambda m: field(m[1], ""), line)
            lines.append(line.replace("\\$", "$"))
        return indent("\n".join(lines), columns)
