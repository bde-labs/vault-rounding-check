import json
from typing import Any, Dict, List, Optional

from .model import ACTIONS, FUNCTIONS, MODES, InputError, Observation, Vault, is_word, parse_int


def need(obj: Any, keys: Any, where: str) -> Dict[str, Any]:
    if not isinstance(obj, dict):
        raise InputError("%s: expected an object" % where)
    for key in keys:
        if key not in obj:
            raise InputError("%s: missing key '%s'" % (where, key))
    return obj


def need_int(value: Any, where: str) -> int:
    found = parse_int(value)
    if found is None:
        raise InputError("%s: expected a string of decimal digits below 2^256 (JSON numbers are refused)" % where)
    return found


def need_word(value: Any, where: str) -> str:
    if not is_word(value):
        raise InputError("%s: expected a short word with no spaces" % where)
    return str(value)


def load_observation(index: int, raw: Any, where: str) -> Observation:
    where = "%s.observations[%d]" % (where, index)
    obj = need(raw, ("id", "total_assets", "total_supply", "fn", "input", "output"), where)
    fn = obj["fn"]
    if not isinstance(fn, str) or fn not in FUNCTIONS:
        raise InputError("%s.fn: expected one of %s" % (where, ", ".join(FUNCTIONS)))
    pair = obj.get("pair")
    if pair is not None:
        pair = need_word(pair, where + ".pair")
    return Observation(need_word(obj["id"], where + ".id"), need_int(obj["total_assets"], where + ".total_assets"), need_int(obj["total_supply"], where + ".total_supply"),
                       fn, need_int(obj["input"], where + ".input"), need_int(obj["output"], where + ".output"), pair)


def check_pairs(observations: List[Observation], where: str) -> None:
    ids = [o.oid for o in observations]
    if len(set(ids)) != len(ids):
        raise InputError("%s.observations: ids must be unique" % where)
    by_id = {o.oid: o for o in observations}
    for o in observations:
        if o.pair is None:
            continue
        here = "%s.observations[%s].pair" % (where, o.oid)
        if o.fn not in ACTIONS:
            raise InputError("%s: only deposit, mint, withdraw and redeem take a pair" % here)
        other = by_id.get(o.pair)
        if other is None:
            raise InputError("%s: no observation with id %s" % (here, o.pair))
        if other.fn != ACTIONS[o.fn][0]:
            raise InputError("%s: expected a %s observation" % (here, ACTIONS[o.fn][0]))
        if (other.assets, other.supply, other.value) != (o.assets, o.supply, o.value):
            raise InputError("%s: the pair has a different state or input" % here)


def load_vault(index: int, raw: Any) -> Vault:
    where = "vaults[%d]" % index
    obj = need(raw, ("id", "mode", "observations"), where)
    mode = obj["mode"]
    if not isinstance(mode, str) or mode not in MODES:
        raise InputError("%s.mode: expected one of %s" % (where, ", ".join(MODES)))
    offset = 0
    if mode == "virtual" or "decimals_offset" in obj:
        raw_offset = need(obj, ("decimals_offset",), where)["decimals_offset"]
        if isinstance(raw_offset, bool) or not isinstance(raw_offset, int) or not 0 <= raw_offset <= 18:
            raise InputError("%s.decimals_offset: expected a whole number from 0 to 18" % where)
        offset = raw_offset
    probe: Optional[int] = None
    if obj.get("probe_deposit") is not None:
        probe = need_int(obj["probe_deposit"], where + ".probe_deposit")
        if probe == 0:
            raise InputError("%s.probe_deposit: expected a number above 0" % where)
    if not isinstance(obj["observations"], list):
        raise InputError("%s.observations: expected a list" % where)
    observations = [load_observation(i, o, where) for i, o in enumerate(obj["observations"])]
    check_pairs(observations, where)
    return Vault(need_word(obj["id"], where + ".id"), mode, offset, probe, observations)


def reject_constant(name: str) -> Any:
    raise ValueError(name)


def load_vaults(text: str) -> List[Vault]:
    """Parse one file's text. Anything that is not the documented shape raises InputError."""
    try:
        doc = json.loads(text, parse_constant=reject_constant)
    except (ValueError, RecursionError):
        raise InputError("not valid JSON")
    obj = need(doc, ("vaults",), "the file")
    if not isinstance(obj["vaults"], list) or not obj["vaults"]:
        raise InputError("vaults: expected a list with at least one vault")
    return [load_vault(i, v) for i, v in enumerate(obj["vaults"])]
