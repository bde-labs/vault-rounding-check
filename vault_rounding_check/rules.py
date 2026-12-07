from typing import Dict, List, Optional, Tuple

from .formulas import convert, expected
from .model import ACTIONS, FUNCTIONS, Observation, Vault

Row = Tuple[str, str, str, str]
ZERO_ERRORS = {"deposit": "assets are taken and no shares come back", "previewDeposit": "assets are taken and no shares come back",
               "withdraw": "a free withdraw", "previewWithdraw": "a free withdraw", "mint": "free shares", "previewMint": "free shares"}
ZERO_WARNINGS = ("redeem", "previewRedeem", "convertToAssets", "convertToShares")


def rounding_rows(vault: Vault, o: Observation) -> List[Row]:
    scope = "%s/%s" % (vault.vid, o.oid)
    want = expected(vault, o.assets, o.supply, o.fn, o.value)
    if want is None:
        return [(scope, "rounding-direction", "error", "plain formula undefined for this state (supply above 0 and no assets)")]
    if o.output == want:
        return []
    up = FUNCTIONS[o.fn][1]
    user_favor = o.output < want if up else o.output > want
    call = "%s(%s) returned %d, expected %d (rounding %s)" % (o.fn, o.value, o.output, want, "up" if up else "down")
    if user_favor and o.output == expected(vault, o.assets, o.supply, o.fn, o.value, True):
        return [(scope, "rounding-direction", "error", "rounds toward the user: " + call)]
    if user_favor:
        return [(scope, "rounding-direction", "error", "mismatch in the user's favor: " + call)]
    return [(scope, "rounding-direction", "warning", "differs from recomputation in the vault's favor (fees?): " + call)]


def zero_rows(vault: Vault, o: Observation) -> List[Row]:
    scope = "%s/%s" % (vault.vid, o.oid)
    if o.value == 0 or o.output != 0:
        return []
    if o.fn in ZERO_ERRORS:
        return [(scope, "zero-result", "error", "%s(%s) returned 0: %s" % (o.fn, o.value, ZERO_ERRORS[o.fn]))]
    return [(scope, "zero-result", "warning", "%s(%s) returned 0: the amount is dust that rounds to nothing" % (o.fn, o.value))]


def pair_rows(vault: Vault, o: Observation, by_id: Dict[str, Observation]) -> List[Row]:
    if o.pair is None:
        return []
    preview_fn, at_least = ACTIONS[o.fn]
    preview = by_id[o.pair]
    if (o.output >= preview.output) if at_least else (o.output <= preview.output):
        return []
    return [("%s/%s" % (vault.vid, o.oid), "preview-vs-action", "error",
             "%s returned %d but %s (%s) promised %d; the preview must never be better than the action" % (o.fn, o.output, preview_fn, o.pair, preview.output))]


def step(vault: Vault, assets: int, supply: int, amount: int, to_shares: bool) -> int:
    """One floor conversion in the probe. The plain formula cannot be undefined on the probe's path; 0 stands in if it ever were."""
    return convert(vault, assets, supply, amount, to_shares, False) or 0


def probe_rows(vault: Vault, max_bps: int) -> List[Row]:
    if vault.probe is None:
        return []
    p = vault.probe
    assets, supply = 0, 0
    attacker = step(vault, assets, supply, 1, True)
    assets, supply = 1 + p, attacker
    victim = step(vault, assets, supply, p, True)
    assets, supply = assets + p, supply + victim
    attacker_out = step(vault, assets, supply, attacker, False)
    assets, supply = assets - attacker_out, supply - attacker
    victim_out = step(vault, assets, supply, victim, False)
    loss = max(0, (p - victim_out) * 10000 // p)
    scope = "%s/probe" % vault.vid
    numbers = "attacker put in %d and took out %d, the victim put in %d and took out %d (loss %d bps)" % (1 + p, attacker_out, p, victim_out, loss)
    if attacker_out > 1 + p:
        return [(scope, "inflation-exposure", "error", "the donation attack profits: " + numbers)]
    if loss > max_bps:
        return [(scope, "inflation-exposure", "warning", "the victim loses more than %d bps: %s" % (max_bps, numbers))]
    return [(scope, "inflation-exposure", "info", "the donation attack does not profit: " + numbers)]


def check_vault(vault: Vault, max_bps: int) -> List[Row]:
    by_id = {o.oid: o for o in vault.observations}
    rows: List[Row] = []
    for o in vault.observations:
        rows.extend(rounding_rows(vault, o) + zero_rows(vault, o) + pair_rows(vault, o, by_id))
    return rows + probe_rows(vault, max_bps)
