from typing import Dict, List, NamedTuple, Optional, Tuple

MAX_FILE_BYTES = 1000000
LIMIT = 2 ** 256
DIGITS = "0123456789"
MODES = ("plain", "virtual")
# fn -> (turns assets into shares, rounds up)
FUNCTIONS: Dict[str, Tuple[bool, bool]] = {
    "convertToShares": (True, False), "convertToAssets": (False, False),
    "previewDeposit": (True, False), "previewMint": (False, True), "previewWithdraw": (True, True), "previewRedeem": (False, False),
    "deposit": (True, False), "mint": (False, True), "withdraw": (True, True), "redeem": (False, False)}
# action -> (its preview, True when the action output must be at least the preview's)
ACTIONS: Dict[str, Tuple[str, bool]] = {"deposit": ("previewDeposit", True), "mint": ("previewMint", False), "withdraw": ("previewWithdraw", False), "redeem": ("previewRedeem", True)}


class InputError(Exception):
    """The run exits 2 with one stderr line."""


class Finding(NamedTuple):
    file: str
    scope: str
    check: str
    severity: str
    message: str


class Observation(NamedTuple):
    oid: str
    assets: int
    supply: int
    fn: str
    value: int
    output: int
    pair: Optional[str]


class Vault(NamedTuple):
    vid: str
    mode: str
    offset: int
    probe: Optional[int]
    observations: List[Observation]


def is_word(value: object) -> bool:
    """A non-empty printable string with no space, safe to print on one output line."""
    return isinstance(value, str) and value != "" and value.isprintable() and " " not in value and len(value) <= 64


def parse_int(value: object) -> Optional[int]:
    """A string of at most 100 ASCII digits below 2^256, or None. JSON numbers are never accepted."""
    if not isinstance(value, str) or value == "" or len(value) > 100 or not all(c in DIGITS for c in value):
        return None
    number = int(value)
    return number if number < LIMIT else None
