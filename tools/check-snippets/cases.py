"""The programs that check_snippets.py compiles: every snippet, in the smallest program that uses it properly.

Fields are given by number, as in the snippet: {1: "name", 0: "body"}. The rest keep their default text. EK9 has rules
about quality as well as syntax, so the programs use descriptive names and use everything they declare.
"""
import re
from textwrap import dedent
from typing import NamedTuple

from snippets import indent


class Case(NamedTuple):
    name: str
    source: str
    variant: str = ""
    has_dependency: bool = False


# --- Building programs ------------------------------------------------------------------------------------------------

def code(text):
    return dedent(text).strip("\n")


def module(*blocks):
    return "#!ek9\ndefines module snippet.check\n\n" + "\n\n".join(indent(block, 2) for block in blocks) + "\n\n//EOF\n"


def block(construct, *parts):
    return f"defines {construct}\n\n" + indent("\n\n".join(parts), 2)


def program(statements, *blocks):
    """The statements in a program, with stdout when they use it."""
    if re.search(r"\bstdout\b", statements):
        statements = "stdout <- Stdout()\n" + statements
    return module(*blocks, block("program", "Main()\n" + indent(statements, 2)))


def show(expression):
    return f"stdout.println({expression})"


HELLO = 'Stdout().println("hello")'
A_FUNCTION = block("function", "hello()\n  " + HELLO)

# Values the compiler cannot work out, or it reports conditions that are always true or false.
VALUES = block("function", code("""
    getValue()
      <- rtn as String: String("v")
    """), code("""
    check()
      <- rtn as Boolean: getValue()?
    """), code("""
    getItems()
      <- rtn as List of String: ["a", "b"]
    """))


def all_cases(snippets):
    groups = (source_files, constructs, packages, inheritance, dynamic_functions, functions_and_methods, operators,
              conditionals, exceptions, loops, streams)
    return [case for group in groups for case in group(snippets)]


# --- Files, constructs and packages -----------------------------------------------------------------------------------

def source_files(s):
    yield Case("Doc comment", module(A_FUNCTION).replace("#!ek9\n", "#!ek9\n" + s.expand("Doc comment") + "\n"))
    yield Case("New EK9 Source", s.expand("New EK9 Source", {0: A_FUNCTION}) + "\n")
    yield Case("Hello World", s.expand("Hello World") + "\n")
    yield Case("Defines Module", "#!ek9\n" + s.expand("Defines Module", {0: A_FUNCTION}) + "\n")
    yield Case("Print line", module(block("function", "hello()\n" + s.expand("Print line", columns=2))))


def constructs(s):
    bodies = {
        "Constant": "PI <- 3.14",
        "Program": "Main()\n  " + HELLO,
        "Type": "Shade\n  Red\n  Blue",
        "Function": "hello()\n  " + HELLO,
        "Record": """
            Person
              name <- String()

              Person()
                -> name as String
                this.name :=: name

              default operator ?
            """,
        "Class": "Greeter\n  hello()\n    " + HELLO,
        "Trait": """
            Named
              name() as pure
                <- rtn as String: "x"
            """,
        "Component": "Greeter\n  hello()\n    " + HELLO,
        "Service": """
            Status for :/status open

              index() as GET for :/
                <- response as HTTPResponse: (status: 200) with trait of HTTPResponse
                  override status() as pure
                    <- rtn as Integer: status
                  override cacheControl() as pure
                    <- rtn as String: "no-store"
                  default operator ?
            """,
    }
    for construct, body in bodies.items():
        name = f"Defines {construct}"
        yield Case(name, module(s.expand(name, {0: code(body)})))

    text = {0: 'Greeting\n  hello()\n    "Hello"'}
    yield Case("Defines Text", module(s.expand("Defines Text", {1: "en", **text})))
    yield Case("Defines Text", module(s.expand("Defines Text", text)), "default language")

    components = block("component", code("""
        Base as abstract
          hello() as abstract
        """), code(f"""
        Greeter is Base
          override hello()
            {HELLO}
        """))
    application = s.expand("Defines Application", {0: "app\n  register Greeter() as Base"})
    yield Case("Defines Application", module(components, application))


def packages(s):
    # The files a package lists must exist, snippet.ek9 is the name the program is saved as.
    files = {"Basic Package": {3: "snippet.ek9"}, "Full Package": {7: "snippet.ek9"}}
    for name in ("Basic Package", "Simple Project Package", "Project Package", "Full Package"):
        yield Case(name, module(s.expand(name, files.get(name)), A_FUNCTION),
                   has_dependency=name in ("Project Package", "Full Package"))


# --- Inheritance ------------------------------------------------------------------------------------------------------

EXTEND = "Extend Class/Component/Record/Function"
ABSTRACT = "Abstract Class/Component/Record"
ABSTRACT_EXTEND = "Abstract Class/Component/Record extending"
OPEN_EXTEND = "Open Class/Component/Record extending"

BASE = "Base as open\n  hello()\n    " + HELLO
OVERRIDE = 'override hello()\n  Stdout().println("derived")'
FIELDS = "name <- String()\n\ndefault operator ?"
MORE_FIELDS = "other <- String()\n\ndefault operator ?"

TRAITS = block("trait", code("""
    First
      one() as pure abstract
        <- rtn as String?
    """), code("""
    Second
      two() as pure abstract
        <- rtn as String?
    """))
FIRST_METHOD = 'override one() as pure\n  <- rtn as String: "1"'


def inheritance(s):
    derived = {1: "Derived", 2: "Base"}
    for construct in ("class", "component"):
        yield Case(EXTEND, module(block(construct, BASE, s.expand(EXTEND, {**derived, 0: OVERRIDE}))), construct)
        yield Case(OPEN_EXTEND, module(block(construct, BASE, s.expand(OPEN_EXTEND, {**derived, 0: OVERRIDE}))),
                   construct)
        yield Case(ABSTRACT, module(block(construct, s.expand(ABSTRACT, {1: "Base", 0: "more() as abstract"}))),
                   construct)
        extended = s.expand(ABSTRACT_EXTEND, {**derived, 0: "more() as abstract"})
        yield Case(ABSTRACT_EXTEND, module(block(construct, BASE, extended)), construct)

    record = "Base as open\n" + indent(FIELDS, 2)
    for name in (EXTEND, ABSTRACT_EXTEND, OPEN_EXTEND):
        yield Case(name, module(block("record", record, s.expand(name, {**derived, 0: MORE_FIELDS}))), "record")
    yield Case(ABSTRACT, module(block("record", s.expand(ABSTRACT, {1: "Base", 0: FIELDS}))), "record")

    function = s.expand(EXTEND, {1: "derived", 2: "base", 0: HELLO})
    yield Case(EXTEND, module(block("function", "base() as open\n  " + HELLO, function)), "function")

    third = "three() as pure abstract\n  <- rtn as String?"
    yield Case("Extend Trait", module(TRAITS, block("trait", s.expand("Extend Trait", {1: "Third", 2: "First", 0: third}))))

    def with_traits(name, fields, *classes):
        return Case(name, module(TRAITS, block("class", *classes, s.expand(name, fields))))

    yield with_traits("Class with Traits", {1: "Derived", 2: "First", 0: FIRST_METHOD})
    yield with_traits("Extend Class adding Traits", {**derived, 3: "First", 0: FIRST_METHOD}, BASE)
    yield with_traits("Abstract Extend Class adding Traits",
                      {**derived, 3: "First", 0: FIRST_METHOD + "\n\nmore() as abstract"}, BASE)
    yield with_traits("Class with Trait delegation", {1: "Derived", 2: "First", 3: "first", 0: code("""
        first as First?

        default private Derived() as pure

        Derived() as pure
          -> first as First
          this.first :=? first

        default operator ?
        """)})
    yield with_traits("Class with multiple Trait delegation",
                      {1: "Derived", 2: "First", 3: "first", 4: "Second", 5: "second", 0: code("""
        first as First?
        second as Second?

        default private Derived() as pure

        Derived() as pure
          ->
            first as First
            second as Second
          this.first :=? first
          this.second :=? second

        default operator ?
        """)})


# --- Functions and methods --------------------------------------------------------------------------------------------

def dynamic_functions(s):
    fields = {1: "action", 2: "", 3: "base", 5: 'message + "!"'}
    for purity in ("", "Pure "):
        base = f"base() as {purity.lower()}abstract\n  -> message as String"
        returns = block("function", base + "\n  <- rtn as String?")
        body = "require message?" if purity else "Stdout().println(message)"

        name = f"Dynamic {purity}Function"
        yield Case(name, program(s.expand(name, {**fields, 0: body}) + '\naction("a")', block("function", base)))

        name = f"Dynamic {purity}Single Line Function"
        yield Case(name, program(s.expand(name, fields) + "\n" + show('action("a")'), returns))

        name = f"Dynamic {purity}Function with return"
        yield Case(name, program(s.expand(name, fields) + "\n" + show('action("a")'), returns))
        captured = s.expand(name, {**fields, 2: "suffix", 5: "message + suffix"})
        yield Case(name, program('suffix <- "!"\n' + captured + "\n" + show('action("a")'), returns), "capture")


def functions_and_methods(s):
    for suffix, count, returns in (("", 0, False), (" with return", 0, True),
                                   (" one param", 1, False), (" one param with return", 1, True),
                                   (" two params", 2, False), (" two params and return", 2, True)):
        plain = f"Method/Function{suffix}" if suffix else "Method/Function/Text"
        # The names the snippet suggests, because the compiler rejects names such as 'arg'.
        names = [s.default(plain, 2 + 2 * position) for position in range(count)]
        value = " + ".join(names) if count == 2 else f'{names[0]} + "x"' if names else '"x"'

        def fields(first):
            """Name and type of each parameter, then of the return and its value, from the given field on."""
            texts = [text for name in names for text in (name, "String")]
            texts += ["rtn", "String", value] if returns else []
            body = {} if returns else {0: f"Stdout().println({value})"}
            return {1: "thing", **dict(enumerate(texts, first)), **body}

        parameters = {0: "", 1: "\n  -> {} as String", 2: "\n  ->\n    {} as String\n    {} as String"}[count]
        signature = parameters.format(*names) + ("\n  <- rtn as String?" if returns else "")

        yield Case(plain, module(block("function", s.expand(plain, fields(2)))), "function")
        yield Case(plain, module(block("class", "Holder\n" + s.expand(plain, fields(2), 2))), "method")

        name = f"Override Method{suffix}"
        base = "Base as abstract\n" + indent("thing() as abstract" + signature, 2)
        yield Case(name, module(block("class", base, "Derived is Base\n" + s.expand(name, fields(2), 2))))

        name = f"Abstract Method/Function{suffix}"
        declaration = {number: text for number, text in fields(2).items() if number}
        yield Case(name, module(block("class", "Base as abstract\n" + s.expand(name, declaration, 2))), "method")

        if suffix:
            # An abstract function needs a parameter or a return.
            yield Case(name, module(block("function", s.expand(name, declaration))), "function")
            name = f"Extends Function{suffix}"
            yield Case(name, module(block("function", "base() as abstract" + signature,
                                          s.expand(name, {**fields(3), 2: "base"}))))
        else:
            greeting = "Greeting\n" + s.expand(plain, {1: "hello", 0: '"Hello"'}, 2)
            yield Case(plain, module(block('text for "en"', greeting)), "text")


# --- Operators --------------------------------------------------------------------------------------------------------

RETURN_TYPES = {"$": "String", "$$": "JSON", "?": "Boolean", "#<": "String", "#>": "String", "#?": "Integer",
                "#^": "String", "length": "Integer", "empty": "Boolean",
                **dict.fromkeys(("<", "<=", ">", ">=", "==", "<>", "contains", "matches"), "Boolean"),
                **dict.fromkeys(("<=>", "<~>", "mod", "rem"), "Integer")}
RETURN_VALUES = {"$": "name", "$$": "$$ name", "#<": "name", "#>": "name", "#?": "#? name", "#^": "name",
                 "length": "length name", "empty": "name is empty"}
# EK9 generates these for the type itself, so they are only written for another type.
GENERATED = ("<", "<=", ">", ">=", "<>")
SAMENESS = ("==", "<=>")
HASH = "operator #? as pure\n  <- rtn as Integer: #? name"
EQUALS = "operator == as pure\n  -> other as Named\n  <- rtn as Boolean: name == other.name()"


def named(*operators):
    """A class with a name, and the operators."""
    return block("class", "Named\n" + indent("\n\n".join((code("""
        name <- String()

        default Named() as pure

        Named() as pure
          -> name as String
          this.name :=: name

        name() as pure
          <- rtn as String: name
        """), *operators)), 2))


def operators(s):
    is_set = s.expand("Operator is set", {2: "name?"})
    yield Case("Operator is set", module(named(is_set)))

    def concrete(name, fields, choice, *needed, variant=None):
        text = s.expand(name, fields)
        return Case(name, module(named(*needed, text, "default operator ?")), variant or choice)

    def abstract(name, fields, choice):
        return Case(name, module(block("class", "Named as abstract\n" + s.expand(name, fields, 2))), choice)

    for name, make in (("Operator", concrete), ("Abstract Operator", abstract)):
        number, choices = s.choices(name)
        for choice in choices:
            body = {0: 'name :=: name + "+"'} if make is concrete else {}
            yield make(name, {number: choice, **body}, choice)

        with_return = f"{name} and return"
        number, choices = s.choices(with_return)
        for choice in choices:
            fields = {number: choice, 3: RETURN_TYPES.get(choice, "Named"),
                      4: RETURN_VALUES.get(choice, "Named(name)")}
            needed = (EQUALS,) if choice == "#?" and make is concrete else ()
            yield make(with_return, fields, choice, *needed)

        one = f"{name} one param"
        number, choices = s.choices(one)
        for choice in choices:
            body = {0: f"name :=: {s.default(one, 2)}.name()"} if make is concrete else {}
            yield make(one, {number: choice, 3: "Named", **body}, choice)

        both = f"{name} one param and return"
        number, choices = s.choices(both)
        other = s.default(both, 2)
        for choice in choices:
            returned = RETURN_TYPES.get(choice, "Named")
            compare = "<=>" if returned == "Integer" else "=="
            fields = {number: choice, 5: returned}
            if choice in GENERATED + SAMENESS:
                yield make(both, {**fields, 3: "String", 6: f"name {compare} {other}"}, choice)
            if choice in SAMENESS and make is concrete:
                yield make(both, {**fields, 3: "Named", 6: f"name {compare} {other}.name()"}, choice, HASH,
                           variant=f"{choice} own type")
            if choice not in GENERATED + SAMENESS:
                value = f"Named(name + {other}.name())" if returned == "Named" else f"name {compare} {other}.name()"
                yield make(both, {**fields, 3: "Named", 6: value}, choice)


# --- Statements -------------------------------------------------------------------------------------------------------

def conditionals(s):
    yes, no = show('"yes"'), show('"no"')
    condition = "condition <- check()\n"
    yield Case("If statement", program(condition + s.expand("If statement", {0: yes}), VALUES))
    yield Case("If else statement", program(condition + s.expand("If else statement", {2: yes, 0: no}), VALUES))
    yield Case("Else if clause", program(
        condition + 'other <- getValue() == "v"\n' + s.expand("If statement", {0: yes}) + "\n"
        + s.expand("Else if clause", {1: "other", 0: no}), VALUES))
    yield Case("If with declaration", program(s.expand("If with declaration", {0: show("value")}), VALUES))

    word = {1: "word", 2: "getValue()"}
    yield Case("If with assignment", program(
        "word <- String()\n" + s.expand("If with assignment", {**word, 3: 'word == "v"', 4: show("word")}), VALUES))
    yield Case("If with guarded assignment", program(
        "word <- String()\n" + s.expand("If with guarded assignment", {**word, 3: show("word")}), VALUES))

    yield Case("Switch statement", program(
        "word <- getValue()\n" + s.expand("Switch statement", {1: "word", 2: '"v"', 3: yes, 0: no}), VALUES))
    yield Case("Switch expression", program(
        "word <- getValue()\n" + s.expand("Switch expression", {
            2: "word", 4: "String", 5: "String()", 6: '"v"', 7: 'rtn: "yes"', 0: 'rtn: "no"'}) + "\n" + show("result"),
        VALUES))


def exceptions(s):
    risky, caught, done = show("getValue()"), show("$ex"), show('"done"')
    file_a, file_b = 'TextFile("a.txt").input()', 'TextFile("b.txt").input()'
    attempt = "try\n  " + risky + "\n"

    def case(name, fields, before="", after=""):
        return Case(name, program(before + s.expand(name, fields) + after, VALUES))

    yield case("Try statement", {0: risky}, after="\n" + s.expand("Catch statement", {0: caught}))
    yield case("Try one param statement", {2: file_a, 0: show("param.next()")})
    yield case("Try two params statement",
               {2: file_a, 4: file_b, 0: show("param1.next()") + "\n" + show("param2.next()")})

    result = "\n" + show("result")
    yield case("Try and return statement", {3: "String", 0: "rtn: getValue()"}, after=result)
    yield case("Try one param and return statement", {3: file_a, 5: "String", 0: "rtn: param.next()"}, after=result)
    yield case("Try two params and return statement",
               {3: file_a, 5: file_b, 7: "String", 0: "rtn: param1.next() + param2.next()"}, after=result)

    yield case("Catch statement", {0: caught}, before=attempt)
    yield case("Finally statement", {0: done}, before=attempt)
    yield case("Try catch statement", {1: risky, 0: caught})
    yield case("Try catch finally statement", {1: risky, 4: caught, 0: done})
    yield Case("Throw Exception", program("if check()\n" + s.expand("Throw Exception", {2: '"bad"'}, 2), VALUES))


def loops(s):
    iterator = "item <- getItems().iterator()\n"
    yield Case("While Loop", program(iterator + s.expand("While Loop", {0: show("item.next()")}), VALUES))
    yield Case("Do/While Loop", program(
        iterator + s.expand("Do/While Loop", {0: "if item?\n  " + show("item.next()")}), VALUES))
    yield Case("For Loop In", program(
        "collection <- getItems()\n" + s.expand("For Loop In", {0: show("item")}), VALUES))
    yield Case("For Loop", program(s.expand("For Loop", {0: show("$i")})))
    yield Case("For Loop By Increment", program(s.expand("For Loop By Increment", {0: show("$i")})))


# --- Streams ----------------------------------------------------------------------------------------------------------

def stream_functions(item):
    """The functions the stream operations use, for a stream of this type."""
    return block("function", code(f"""
        test() as pure
          -> v as {item}
          <- rtn as Boolean: v?
        """), code(f"""
        convert() as pure
          -> v as {item}
          <- rtn as String: `[${{v}}]`
        """), code(f"""
        compare() as pure
          ->
            a as {item}
            b as {item}
          <- rtn as Integer: a <=> b
        """), code(f"""
        hash() as pure
          -> v as {item}
          <- rtn as Integer: #? v
        """), code(f"""
        combine() as pure
          ->
            a as {item}
            b as {item}
          <- rtn as {item}: a + b
        """), code("""
        supplier() as pure abstract
          <- rtn as String?
        """), code(f"""
        supply() as pure
          -> v as {item}
          <- rtn as supplier: (v) is supplier as pure (rtn: `p${{v}}`)
        """), code("""
        getItems()
          <- rtn as List of String: ["a", "b"]
        """))


# What to write for each choice, so that items of the stream's own type come out unless it is in TO_STRING.
STREAM_OPERATIONS = {
    "filter by ": "filter by test",
    "reject by ": "reject by test",
    "map by ": "map by convert",
    "sort by ": "sort by compare",
    "sort | group by ": "sort | group by hash | flatten",
    "join with ": "join with combine",
    "split by ": "split by test | flatten",
    "uniq by ": "uniq by hash",
    "tee in ": "tee in store",
    "head ": "head 2",
    "tail ": "tail 2",
    "skip ": "skip 1",
    "flatten": "sort | group by hash | flatten",
    "call": "map with supply | call",
    "async": "map with supply | async",
}
TO_STRING = ("map by ", "call", "async")


def streams(s):
    for source, item, before in (("For Loop", "Integer", ""), ("Cat", "String", "collection <- getItems()\n")):
        for name in (f"{source} To Stream", f"{source} To Stream and Collect"):
            collects = name.endswith("Collect")
            number, choices = s.choices(name)
            for choice in choices:
                # A choice that is not listed is compiled as it is, and fails if it needs more.
                operation = STREAM_OPERATIONS.get(choice, choice)
                produced = "String" if choice in TO_STRING else item
                store = f"store <- List() of {item}\n" if choice == "tee in " else ""
                after = "\n" + show("$store") if store else ""
                fields = {number: operation}
                if collects:
                    fields[number + 1] = f"List of {produced}"
                    after = "\n" + show("$result") + after
                elif produced != "String":
                    fields[number] += " | map with convert"
                yield Case(name, program(store + before + s.expand(name, fields) + after, stream_functions(item)),
                           choice.strip())


# --- Behaviour --------------------------------------------------------------------------------------------------------

EXPECTED_OUTPUT = ["set: v", "switch: yes", "dynamic!", "true false", "v!", "b", "b", '[["a"], ["b", "b"]]']


def behaviour_program(s):
    """Runs the snippets whose meaning matters as well as their syntax, see EXPECTED_OUTPUT."""
    functions = block("function", code("""
        getValue()
          <- rtn as String: String("v")
        """), code("""
        getUnset()
          <- rtn as String: String()
        """), code("""
        isA() as pure
          -> word as String
          <- rtn as Boolean: word == "a"
        """), code("""
        hash() as pure
          -> word as String
          <- rtn as Integer: #? word
        """), code("""
        base() as pure abstract
          -> message as String
          <- rtn as String?
        """))
    guard, words = "If with guarded assignment", '["b", "a", "b"]'
    statements = [
        'word <- "start"',
        s.expand(guard, {1: "word", 2: "getValue()", 3: show('"set: " + word')}),
        s.expand(guard, {1: "word", 2: "getUnset()", 3: show('"wrong, it is not set"')}),
        "choice <- getValue()",
        s.expand("Switch expression", {2: "choice", 4: "String", 5: "String()", 6: '"v"', 7: 'rtn: "switch: yes"',
                                       0: 'rtn: "wrong case"'}),
        show("result"),
        s.expand("Dynamic Pure Function with return", {1: "shout", 2: "", 3: "base", 5: 'message + "!"'}),
        show('shout("dynamic")'),
        'item <- Named("n")',
        show("`${item?} ${Named()?}`"),
        s.expand("Try and return statement", {1: "attempt", 3: "String", 0: 'rtn: getValue() + "!"'}),
        show("attempt"),
        s.expand("Cat To Stream", {1: words, 2: "reject by isA"}),
        s.expand("Cat To Stream and Collect", {1: "grouped", 2: words, 3: "sort | group by hash",
                                               4: "List of List of String"}),
        show("$grouped"),
    ]
    return program("\n".join(statements), named(s.expand("Operator is set", {2: "name?"})), functions)
