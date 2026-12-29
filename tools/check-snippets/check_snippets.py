#!/usr/bin/env python3
"""Checks every snippet in snippets/snippets.json against the EK9 compiler.

Each snippet is expanded into a small program, once for every choice in its dropdown, and compiled. The programs are
in cases.py. A snippet without a case is a failure, so a new snippet needs a case too.

    tools/check-snippets/check_snippets.py
    tools/check-snippets/check_snippets.py --only 'Operator|Switch'
    tools/check-snippets/check_snippets.py --ek9 path/to/ek9 --ek9-home path/to/compiler-cli/target --java-home path

Exit code: 0 all passed, 1 a snippet failed, 2 the compiler could not be run.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from cases import EXPECTED_OUTPUT, all_cases, behaviour_program
from snippets import Snippets

ROOT = Path(__file__).resolve().parents[2]
# The last phase before code generation, all the checks on the source have run by then.
COMPILE = ["-Cp", "PRE_IR_CHECKS"]
PREFLIGHT = '#!ek9\ndefines module preflight\n\n  defines program\n\n    Main()\n      Stdout().println("ok")\n'
# The package templates name a made-up dependency. The compiler checks the package and then fails to find it.
UNRESOLVED_DEPENDENCY = 17
TIMEOUT = 60
# Each compiler uses several threads.
JOBS = max(2, min(8, (os.cpu_count() or 4) // 2))


def options():
    parser = argparse.ArgumentParser(description="Checks the snippets against the EK9 compiler.")
    parser.add_argument("--snippets", type=Path, default=ROOT / "snippets/snippets.json")
    parser.add_argument("--ek9", default="ek9", help="the ek9 command (default: ek9 on the PATH)")
    parser.add_argument("--ek9-home", help="the folder with the compiler jar (default: EK9_HOME)")
    parser.add_argument("--java-home", help="the Java to run the compiler with (default: java on the PATH)")
    parser.add_argument("--only", default="", metavar="REGEX", help="only the snippets whose name matches")
    parser.add_argument("--keep", type=Path, metavar="DIR", help="write the programs to this new folder and keep them")
    parser.add_argument("--jobs", type=int, default=JOBS, help=f"compilers to run at once (default: {JOBS})")
    return parser.parse_args()


class Compiler:

    def __init__(self, args):
        self.command = shutil.which(args.ek9)
        if not self.command:
            could_not_run(f"'{args.ek9}' not found, give its path with --ek9")
            sys.exit(2)
        self.command = os.path.abspath(self.command)
        self.environment = dict(os.environ)
        if args.ek9_home:
            self.environment["EK9_HOME"] = os.path.abspath(args.ek9_home)
        if args.java_home:
            java = os.path.join(os.path.abspath(args.java_home), "bin")
            self.environment["PATH"] = java + os.pathsep + self.environment["PATH"]

    def run(self, folder, source, *arguments):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "snippet.ek9").write_text(source, encoding="utf-8")
        try:
            result = subprocess.run([self.command, *arguments, "snippet.ek9"], cwd=folder, env=self.environment,
                                    stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            return -1, "", f"no answer in {TIMEOUT}s"
        return result.returncode, result.stdout, result.stderr


def could_not_run(reason):
    print(f"Could not run the EK9 compiler: {reason}", file=sys.stderr)
    return 2


def passed(case, code, output):
    if code == UNRESOLVED_DEPENDENCY:
        return case.has_dependency and "dependency 'dep1'" in output
    return code == 0 and "Error" not in output


def errors(output):
    """The lines that say what is wrong, or everything when there are none."""
    lines = [line.strip() for line in output.splitlines()]
    found = [line for line in lines if re.search(r"\bE\d{5}\b", line) and "See:" not in line]
    found = found or [line for line in lines if line.startswith("Syntax")] or lines
    return [re.sub(r"^(EK9\s*:\s*)?(Error\s*:\s*)?", "", line)[:220] for line in found if line][:6]


def check(args, folder):
    snippets = Snippets(json.loads(args.snippets.read_text(encoding="utf-8")))
    compiler = Compiler(args)
    code, out, err = compiler.run(folder / "preflight", PREFLIGHT, *COMPILE)
    if code != 0:
        return could_not_run((out + err).strip())

    broken = [name for name in snippets.names() if snippets.has_broken_choice(name)]
    if broken:
        for name in broken:
            print(f"FAIL {name}\n     a '|' in a dropdown choice must be written \\\\| in the JSON")
        print("Correct the dropdowns first, nothing was compiled")
        return 1

    failures = {}

    try:
        every_case = all_cases(snippets)
    except KeyError as missing:
        print(f"FAIL cases.py uses the snippet {missing}, which is not in {args.snippets}")
        return 1
    for name in sorted(set(snippets.names()) - {case.name for case in every_case}):
        failures.setdefault(name, []).append("no case in cases.py")

    cases = [case for case in every_case if re.search(args.only, case.name)]
    with ThreadPoolExecutor(args.jobs) as pool:
        results = pool.map(lambda item: compiler.run(folder / f"{item[0]:03d}", item[1].source, *COMPILE),
                           enumerate(cases))
        for number, (case, (code, out, err)) in enumerate(zip(cases, results)):
            if not passed(case, code, out + err):
                label = f"[{case.variant}] " if case.variant else ""
                failures.setdefault(case.name, []).extend(f"{label}{line}" for line in errors(out + err))
                if args.keep:
                    failures[case.name].append(f"program: {folder / f'{number:03d}' / 'snippet.ek9'}")

    failures = {name: lines for name, lines in failures.items() if re.search(args.only, name)}
    if not args.only and not failures:
        code, out, err = compiler.run(folder / "behaviour", behaviour_program(snippets))
        if code != 0 or out.splitlines() != EXPECTED_OUTPUT:
            failures["(running the snippets)"] = [f"expected {EXPECTED_OUTPUT}", f"got {out.splitlines()}",
                                                  *errors(err)]

    for name, lines in failures.items():
        print(f"FAIL {name}")
        for line in lines:
            print(f"     {line}")
    print(f"{len({case.name for case in cases})} snippets, {len(cases)} programs, {len(failures)} failed")
    return 1 if failures else 0


def main():
    args = options()
    started = time.time()
    if args.keep:
        if args.keep.exists() and any(args.keep.iterdir()):
            sys.exit(f"{args.keep} is not empty")
        code = check(args, args.keep.resolve())
    else:
        with tempfile.TemporaryDirectory(prefix="ek9-snippets-") as folder:
            code = check(args, Path(folder))
    print(f"{time.time() - started:.0f}s")
    sys.exit(code)


if __name__ == "__main__":
    main()
