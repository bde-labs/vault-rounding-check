from typing import Optional

from .model import FUNCTIONS, Vault


def mul_div(a: int, b: int, c: int, up: bool) -> int:
    return (a * b + c - 1) // c if up else a * b // c


def convert(vault: Vault, assets: int, supply: int, amount: int, to_shares: bool, up: bool) -> Optional[int]:
    """Exact integer conversion in the vault's mode, or None when the plain formula is undefined (supply above 0 with no assets)."""
    if vault.mode == "virtual":
        virtual_supply, virtual_assets = supply + 10 ** vault.offset, assets + 1
    elif supply == 0:
        return amount
    elif assets == 0:
        return None
    else:
        virtual_supply, virtual_assets = supply, assets
    if to_shares:
        return mul_div(amount, virtual_supply, virtual_assets, up)
    return mul_div(amount, virtual_assets, virtual_supply, up)


def expected(vault: Vault, assets: int, supply: int, fn: str, value: int, flip: bool = False) -> Optional[int]:
    """What the named function should return; flip asks for the opposite rounding."""
    to_shares, up = FUNCTIONS[fn]
    return convert(vault, assets, supply, value, to_shares, up != flip)
