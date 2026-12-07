import json
import sys
from typing import Callable, List, NamedTuple, Optional, TextIO

from .load import load_vaults
from .model import DIGITS, MAX_FILE_BYTES, Finding, InputError
from .rules import check_vault

USAGE = "expected [--json] [--max-victim-loss-bps N] FILE..."
Reader = Callable[[str], bytes]


class Options(NamedTuple):
    as_json: bool
    max_bps: int
    files: List[str]


def read_file(path: str) -> bytes:
    try:
        with open(path, "rb") as handle:
            return handle.read(MAX_FILE_BYTES + 1)
    except OSError:
        raise InputError("cannot read the file")


def parse_args(argv: List[str]) -> Options:
    as_json, max_bps = False, None
    files: List[str] = []
    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg == "--json" and not as_json:
            as_json = True
        elif arg == "--max-victim-loss-bps" and max_bps is None and index + 1 < len(argv) and argv[index + 1] != "" and len(argv[index + 1]) <= 7 and all(c in DIGITS for c in argv[index + 1]):
            max_bps = int(argv[index + 1])
            index += 1
        elif arg.startswith("--"):
            raise InputError(USAGE)
        else:
            files.append(arg)
        index += 1
    if not files:
        raise InputError(USAGE)
    return Options(as_json, 100 if max_bps is None else max_bps, files)


def decode(raw: bytes) -> str:
    if len(raw) > MAX_FILE_BYTES:
        raise InputError("the file is over %d bytes" % MAX_FILE_BYTES)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise InputError("the file is not valid UTF-8")
    text = text[1:] if text.startswith(chr(0xFEFF)) else text
    if text.strip() == "":
        raise InputError("the file is empty")
    return text


def main(argv: List[str], out: Optional[TextIO] = None, err: Optional[TextIO] = None, reader: Reader = read_file) -> int:
    out = out if out is not None else sys.stdout
    err = err if err is not None else sys.stderr
    current = ""
    found: List[Finding] = []
    vaults = observations = 0
    try:
        options = parse_args(argv)
        for path in options.files:
            current = path
            for vault in load_vaults(decode(reader(path))):
                vaults += 1
                observations += len(vault.observations)
                found.extend(Finding(path, s, c, v, m) for s, c, v, m in check_vault(vault, options.max_bps))
    except InputError as problem:
        err.write("error: %s%s%s" % (current + ": " if current else "", problem, chr(10)))
        return 2
    errors = sum(1 for f in found if f.severity == "error")
    warnings = sum(1 for f in found if f.severity == "warning")
    line = "files: %d, vaults: %d, observations: %d, errors: %d, warnings: %d" % (len(options.files), vaults, observations, errors, warnings)
    if options.as_json:
        rows = [{"file": f.file, "scope": f.scope, "check": f.check, "severity": f.severity, "message": f.message} for f in found]
        out.write(json.dumps({"summary": line, "findings": rows}, indent=2) + chr(10))
    else:
        out.write("".join("%s:%s %s %s: %s" % (f.file, f.scope, f.check, f.severity, f.message) + chr(10) for f in found) + line + chr(10))
    return 1 if errors else 0


def main_cli() -> int:
    """Console-script entry point: run main() on the process arguments."""
    return main(sys.argv[1:])
