# vault-rounding-check

Catch ERC-4626 vault conversions that round the wrong way, from recorded snapshots and with no RPC.

[![Checks](https://github.com/bde-labs/vault-rounding-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/vault-rounding-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

An offline checker for recorded snapshots of ERC-4626 "vaults". A vault is a smart contract that takes deposits of one token and hands out "shares". Each snapshot records the vault's total assets and total shares and what one of its conversion functions returned for some input. The checker redoes the math exactly, with whole numbers, and lists each result that is wrong in a way that matters. It only reads the files you name: no network, no RPC, nothing is written or fixed.

**This is an engineering demo on made-up numbers. It is not an audit and not financial advice. A clean run only means the recorded numbers match the formula for the stated mode.** Fee models, strategy accounting, price-oracle use and the `max*` limit functions are not checked. No real vault, token or address appears in the samples. The formulas were written fresh from EIP-4626 (CC0) and OpenZeppelin v5.7.0 `ERC4626.sol` (MIT); nothing is copied from the AGPL property-test suites.

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/vault-rounding-check vault-rounding-check FILE.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/vault-rounding-check
vault-rounding-check FILE.json

# Or clone the repository and run the module on the bundled synthetic samples
git clone https://github.com/bde-labs/vault-rounding-check.git && cd vault-rounding-check
python3 -B -m vault_rounding_check samples/clean.json
bash check
```

Output of `python3 -B -m vault_rounding_check samples/wrong-direction.json` (exit code 1):

```text
samples/wrong-direction.json:V-PLAIN/pd rounding-direction error: rounds toward the user: previewDeposit(10) returned 10, expected 9 (rounding down)
samples/wrong-direction.json:V-PLAIN/pm rounding-direction error: rounds toward the user: previewMint(10) returned 10, expected 11 (rounding up)
samples/wrong-direction.json:V-PLAIN/pw rounding-direction error: rounds toward the user: previewWithdraw(10) returned 9, expected 10 (rounding up)
samples/wrong-direction.json:V-PLAIN/pr rounding-direction error: rounds toward the user: previewRedeem(10) returned 11, expected 10 (rounding down)
files: 1, vaults: 1, observations: 4, errors: 4, warnings: 0
```

## Run

```
python3 -B -m vault_rounding_check [--json] [--max-victim-loss-bps N] FILE...
bash check
```

Each file is JSON: `{"vaults": [ ... ]}`. **Every integer is a JSON string of decimal digits below 2^256**; a JSON number is refused so that float parsers cannot silently round it. Output is one line per finding, `<file>:<vault_id>/<observation_id> <check-id> <severity>: <message>` (the probe uses `<vault_id>/probe`), then a summary line. Exit 1 if any finding is an `error`, 0 otherwise, and 2 (nothing on stdout) for an unreadable, empty, oversized or invalid file, a usage error, or an input that breaks the shape above. `--max-victim-loss-bps N` (default 100) sets the loss that makes the probe a warning.

## Formulas

Let A be the vault's total assets and S its total supply. In `virtual` mode (OpenZeppelin style, with `decimals_offset` d): shares = mulDiv(assets, S + 10^d, A + 1) and assets = mulDiv(shares, A + 1, S + 10^d). In `plain` mode (solmate style): when S is 0 the conversion is the identity; when S is above 0 and A is 0 the formula is undefined and the observation is an `error`; otherwise shares = mulDiv(assets, S, A) and assets = mulDiv(shares, A, S). EIP-4626 requires every conversion to round in the vault's favor: down for `convertToShares`, `convertToAssets`, `previewDeposit`, `deposit`, `previewRedeem` and `redeem`; up for `previewMint`, `mint`, `previewWithdraw` and `withdraw`.

## Checks

- `rounding-direction`: an output equal to the recomputation passes. An output equal to the opposite rounding "rounds toward the user" (`error`). Any other difference in the user's favor is an `error`; in the vault's favor it is a `warning`, because fees can legitimately cause it.
- `zero-result`: for an input above 0, a zero output from `deposit` or `previewDeposit` (assets taken, no shares), `withdraw` or `previewWithdraw` (a free withdraw) or `mint` or `previewMint` (free shares) is an `error`; a zero from `redeem`, `previewRedeem` or a `convertTo` function is a `warning` (dust).
- `preview-vs-action`: an action may name a `pair`, the preview of the same function with the same state and input. A deposit or redeem must return at least what the preview promised, and a mint or withdraw at most.
- `inflation-exposure`: for a vault with `probe_deposit` P, starting empty, an attacker deposits 1, donates P, the victim deposits P, and both redeem everything (all rounding down). It is an `error` if the attacker takes out more than 1 + P, a `warning` if the victim's loss in basis points exceeds the limit, and otherwise an `info` with the numbers. Only this one attack shape is simulated.

Not covered: chains, indexers, ABIs, `max*` functions, events, fees, ERC-7540 async vaults, oracle integrations and fixing contracts.

## Contributing

Bug reports, false positives and new sample files are welcome. Open an issue at
https://github.com/bde-labs/vault-rounding-check/issues or start a thread at
https://github.com/bde-labs/vault-rounding-check/discussions. Run `bash check` before you send a pull request.
