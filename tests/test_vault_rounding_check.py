import io
import json
import os
import unittest
from typing import Any, Dict, List, Optional, Tuple, Union

from vault_rounding_check.cli import main
from vault_rounding_check.formulas import convert, mul_div
from vault_rounding_check.model import Vault

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES = os.path.join(ROOT, "samples")
NL = chr(10)
Doc = Dict[str, Any]


def obs(oid: str, fn: str, value: int, output: int, assets: int = 1000, supply: int = 999, pair: Optional[str] = None) -> Doc:
    found: Doc = {"id": oid, "total_assets": str(assets), "total_supply": str(supply), "fn": fn, "input": str(value), "output": str(output)}
    if pair is not None:
        found["pair"] = pair
    return found


def vault(mode: str = "plain", observations: Optional[List[Doc]] = None, offset: Optional[int] = None, probe: Optional[int] = None) -> Doc:
    found: Doc = {"id": "V1", "mode": mode, "observations": observations or []}
    if offset is not None:
        found["decimals_offset"] = offset
    if probe is not None:
        found["probe_deposit"] = str(probe)
    return found


def run(source: Union[Doc, str, bytes], *flags: str) -> Tuple[int, str, str]:
    if isinstance(source, dict):
        source = json.dumps({"vaults": [source]})
    data = source if isinstance(source, bytes) else source.encode("utf-8")
    out, err = io.StringIO(), io.StringIO()
    code = main(list(flags) + ["t.json"], out, err, lambda path: data)
    return code, out.getvalue(), err.getvalue()


def has(out: str, scope: str, check: str, severity: str, fragment: str = "") -> bool:
    prefix = "t.json:V1/%s %s %s: " % (scope, check, severity)
    return any(row.startswith(prefix) and fragment in row for row in out.split(NL))


def count(out: str, check: str, severity: Optional[str] = None) -> int:
    return sum(1 for row in out.split(NL) if (" %s " % check) in row and row.startswith("t.json:") and (severity is None or (" %s: " % severity) in row))


def sample(name: str, *flags: str) -> Tuple[int, str]:
    out, err = io.StringIO(), io.StringIO()
    code = main(list(flags) + [os.path.join(SAMPLES, name)], out, err)
    return code, out.getvalue().replace(SAMPLES + os.sep, "")


def one(observation: Doc, mode: str = "plain", offset: Optional[int] = None) -> Tuple[int, str, str]:
    return run(vault(mode, [observation], offset))


class VaultRoundingCheckTests(unittest.TestCase):
    def assert_exit2(self, source: Union[Doc, str, bytes], fragment: str, *flags: str) -> None:
        code, out, err = run(source, *flags)
        self.assertEqual((code, out), (2, ""), out)
        self.assertTrue(err.startswith("error: t.json: ") and fragment in err and err.count(NL) == 1, err)

    def test_clean_sample_exits_0_with_no_findings(self) -> None:
        code, out = sample("clean.json")
        self.assertEqual((code, out), (0, "files: 1, vaults: 2, observations: 8, errors: 0, warnings: 0" + NL))

    def test_wrong_direction_sample_gives_four_rounding_errors(self) -> None:
        code, out = sample("wrong-direction.json")
        self.assertEqual(code, 1)
        self.assertEqual(out.count("rounding-direction error: rounds toward the user: "), 4, out)

    def test_probe_sample_exits_1_with_error_warning_and_two_infos(self) -> None:
        code, out = sample("probe.json")
        self.assertEqual(code, 1)
        self.assertIn("V-PLAIN/probe inflation-exposure error: the donation attack profits: attacker put in 10001 and took out 20001, the victim put in 10000 and took out 0", out)
        self.assertIn("V-VIRT0/probe inflation-exposure warning: the victim loses more than 100 bps: attacker put in 10001 and took out 6667, the victim put in 10000 and took out 6667 (loss 3333 bps)", out)
        self.assertIn("the victim put in 10000 and took out 9998 (loss 2 bps)", out)
        self.assertIn("the victim put in 10000 and took out 9999 (loss 1 bps)", out)

    def test_probe_sample_with_a_higher_limit_drops_offset_0_to_info(self) -> None:
        code, out = sample("probe.json", "--max-victim-loss-bps", "5000")
        self.assertEqual(code, 1)
        self.assertIn("V-VIRT0/probe inflation-exposure info: ", out)
        self.assertTrue(out.strip().endswith("errors: 1, warnings: 0"), out)

    def test_mixed_sample_exits_1(self) -> None:
        code, out = sample("mixed.json")
        self.assertEqual(code, 1)
        self.assertTrue(out.strip().endswith("observations: 6, errors: 4, warnings: 4"), out)

    def test_mul_div_floor_and_ceil(self) -> None:
        self.assertEqual((mul_div(10, 999, 1000, False), mul_div(10, 999, 1000, True), mul_div(10, 100, 10, True)), (9, 10, 100))

    def test_convert_plain_is_the_identity_when_supply_is_0(self) -> None:
        plain = Vault("V1", "plain", 0, None, [])
        self.assertEqual((convert(plain, 7, 0, 5, True, False), convert(plain, 0, 0, 5, False, True)), (5, 5))

    def test_convert_plain_is_undefined_with_supply_and_no_assets(self) -> None:
        self.assertIsNone(convert(Vault("V1", "plain", 0, None, []), 0, 5, 1, True, False))

    def test_plain_previews_that_round_for_the_vault_pass(self) -> None:
        code, out, _ = run(vault(observations=[obs("pd", "previewDeposit", 10, 9), obs("pm", "previewMint", 10, 11), obs("pw", "previewWithdraw", 10, 10), obs("pr", "previewRedeem", 10, 10)]))
        self.assertEqual((code, out.count(NL)), (0, 1), out)

    def test_virtual_offset_0_previews_that_round_for_the_vault_pass(self) -> None:
        code, out, _ = run(vault("virtual", [obs("pd", "previewDeposit", 10, 9), obs("pm", "previewMint", 10, 11), obs("pw", "previewWithdraw", 10, 10), obs("pr", "previewRedeem", 10, 10)], 0))
        self.assertEqual((code, out.count(NL)), (0, 1), out)

    def test_convert_functions_round_down(self) -> None:
        code, out, _ = run(vault(observations=[obs("cs", "convertToShares", 10, 9), obs("ca", "convertToAssets", 10, 10)]))
        self.assertEqual((code, out.count(NL)), (0, 1), out)

    def test_deposit_rounding_up_is_an_error(self) -> None:
        code, out, _ = one(obs("d", "deposit", 10, 10))
        self.assertEqual(code, 1, out)
        self.assertTrue(has(out, "d", "rounding-direction", "error", "rounds toward the user: deposit(10) returned 10, expected 9 (rounding down)"), out)

    def test_mint_rounding_down_is_an_error(self) -> None:
        self.assertTrue(has(one(obs("m", "mint", 10, 10))[1], "m", "rounding-direction", "error", "rounds toward the user"))

    def test_withdraw_rounding_down_is_an_error(self) -> None:
        self.assertTrue(has(one(obs("w", "withdraw", 10, 9))[1], "w", "rounding-direction", "error", "rounds toward the user"))

    def test_redeem_rounding_up_is_an_error(self) -> None:
        self.assertTrue(has(one(obs("r", "redeem", 10, 11))[1], "r", "rounding-direction", "error", "rounds toward the user"))

    def test_mismatch_in_the_users_favor_by_more_than_one_is_an_error(self) -> None:
        code, out, _ = one(obs("d", "previewDeposit", 10, 15))
        self.assertEqual(code, 1, out)
        self.assertTrue(has(out, "d", "rounding-direction", "error", "mismatch in the user's favor"), out)

    def test_fee_like_gap_in_the_vaults_favor_is_only_a_warning(self) -> None:
        code, out, _ = one(obs("d", "previewDeposit", 10, 8))
        self.assertEqual(code, 0, out)
        self.assertTrue(has(out, "d", "rounding-direction", "warning", "differs from recomputation in the vault's favor (fees?)"), out)

    def test_withdraw_costing_more_than_expected_is_only_a_warning(self) -> None:
        code, out, _ = one(obs("w", "previewWithdraw", 10, 12))
        self.assertEqual(code, 0, out)
        self.assertTrue(has(out, "w", "rounding-direction", "warning"), out)

    def test_exact_division_has_one_valid_answer(self) -> None:
        code, out, _ = one(obs("d", "previewDeposit", 10, 10, assets=1000, supply=1000))
        self.assertEqual((code, out.count(NL)), (0, 1), out)

    def test_offset_3_previews_pass_and_a_zero_redeem_is_only_a_warning(self) -> None:
        code, out, _ = run(vault("virtual", [obs("pd", "previewDeposit", 10, 9990, 1000, 999000), obs("pw", "previewWithdraw", 10, 9991, 1000, 999000),
                                             obs("pm", "previewMint", 10, 1, 1000, 999000), obs("pr", "previewRedeem", 10, 0, 1000, 999000)], 3))
        self.assertEqual(code, 0, out)
        self.assertEqual((count(out, "rounding-direction"), count(out, "zero-result", "warning"), count(out, "zero-result", "error")), (0, 1, 0), out)

    def test_empty_state_plain_deposit_is_the_identity(self) -> None:
        code, out, _ = one(obs("d", "previewDeposit", 5, 5, 0, 0))
        self.assertEqual((code, out.count(NL)), (0, 1), out)

    def test_empty_state_virtual_offset_3_deposit_and_mint(self) -> None:
        code, out, _ = run(vault("virtual", [obs("pd", "previewDeposit", 5, 5000, 0, 0), obs("pm", "previewMint", 5, 1, 0, 0)], 3))
        self.assertEqual((code, out.count(NL)), (0, 1), out)

    def test_zero_share_withdraw_is_a_rounding_error_and_a_zero_error(self) -> None:
        self.assertEqual(one(obs("w", "previewWithdraw", 2, 1, 3000, 1000))[0], 0)
        code, out, _ = one(obs("w", "previewWithdraw", 2, 0, 3000, 1000))
        self.assertEqual(code, 1, out)
        self.assertTrue(has(out, "w", "rounding-direction", "error", "rounds toward the user"), out)
        self.assertTrue(has(out, "w", "zero-result", "error", "a free withdraw"), out)

    def test_inflated_deposit_is_a_zero_error_with_no_rounding_finding(self) -> None:
        code, out, _ = one(obs("d", "deposit", 10000, 0, 20001, 1))
        self.assertEqual(code, 1, out)
        self.assertTrue(has(out, "d", "zero-result", "error", "assets are taken and no shares come back"), out)
        self.assertEqual(count(out, "rounding-direction"), 0, out)

    def test_zero_mint_is_a_free_shares_error(self) -> None:
        self.assertTrue(has(one(obs("m", "previewMint", 10, 0, 1, 1000000))[1], "m", "zero-result", "error", "free shares"))

    def test_zero_preview_deposit_is_an_error(self) -> None:
        self.assertTrue(has(one(obs("d", "previewDeposit", 1, 0, 3, 1))[1], "d", "zero-result", "error"))

    def test_zero_convert_to_shares_is_a_warning(self) -> None:
        code, out, _ = one(obs("c", "convertToShares", 1, 0, 3, 1))
        self.assertEqual(code, 0, out)
        self.assertTrue(has(out, "c", "zero-result", "warning", "dust"), out)

    def test_zero_input_gets_no_zero_result_finding(self) -> None:
        self.assertEqual(count(one(obs("d", "deposit", 0, 0))[1], "zero-result"), 0)

    def test_preview_deposit_paired_with_a_smaller_deposit_is_an_error(self) -> None:
        code, out, _ = run(vault(observations=[obs("p", "previewDeposit", 10, 9), obs("a", "deposit", 10, 8, pair="p")]))
        self.assertEqual(code, 1, out)
        self.assertTrue(has(out, "a", "preview-vs-action", "error", "deposit returned 8 but previewDeposit (p) promised 9"), out)

    def test_preview_deposit_paired_with_an_equal_deposit_passes(self) -> None:
        code, out, _ = run(vault(observations=[obs("p", "previewDeposit", 10, 9), obs("a", "deposit", 10, 9, pair="p")]))
        self.assertEqual((code, out.count(NL)), (0, 1), out)

    def test_preview_withdraw_paired_with_a_larger_withdraw_is_an_error(self) -> None:
        code, out, _ = run(vault(observations=[obs("p", "previewWithdraw", 10, 10), obs("a", "withdraw", 10, 11, pair="p")]))
        self.assertEqual(code, 1, out)
        self.assertTrue(has(out, "a", "preview-vs-action", "error", "withdraw returned 11 but previewWithdraw (p) promised 10"), out)

    def test_preview_mint_paired_with_a_larger_mint_is_an_error(self) -> None:
        code, out, _ = run(vault(observations=[obs("p", "previewMint", 10, 11), obs("a", "mint", 10, 12, pair="p")]))
        self.assertTrue(has(out, "a", "preview-vs-action", "error") and code == 1, out)

    def test_preview_redeem_paired_with_a_smaller_redeem_is_an_error(self) -> None:
        code, out, _ = run(vault(observations=[obs("p", "previewRedeem", 10, 10), obs("a", "redeem", 10, 9, pair="p")]))
        self.assertTrue(has(out, "a", "preview-vs-action", "error") and code == 1, out)

    def test_plain_with_assets_0_and_supply_5_is_undefined(self) -> None:
        code, out, _ = one(obs("d", "previewDeposit", 10, 10, 0, 5))
        self.assertEqual(code, 1, out)
        self.assertTrue(has(out, "d", "rounding-direction", "error", "plain formula undefined for this state"), out)

    def test_plain_probe_is_an_error(self) -> None:
        code, out, _ = run(vault(probe=10000))
        self.assertEqual(code, 1, out)
        self.assertTrue(has(out, "probe", "inflation-exposure", "error", "took out 20001, the victim put in 10000 and took out 0 (loss 10000 bps)"), out)

    def test_virtual_offset_0_probe_is_a_warning(self) -> None:
        code, out, _ = run(vault("virtual", offset=0, probe=10000))
        self.assertEqual(code, 0, out)
        self.assertTrue(has(out, "probe", "inflation-exposure", "warning", "took out 6667, the victim put in 10000 and took out 6667 (loss 3333 bps)"), out)

    def test_virtual_offset_3_probe_is_info(self) -> None:
        self.assertTrue(has(run(vault("virtual", offset=3, probe=10000))[1], "probe", "inflation-exposure", "info", "took out 9998 (loss 2 bps)"))

    def test_virtual_offset_6_probe_is_info(self) -> None:
        self.assertTrue(has(run(vault("virtual", offset=6, probe=10000))[1], "probe", "inflation-exposure", "info", "took out 9999 (loss 1 bps)"))

    def test_limit_of_5000_bps_drops_offset_0_to_info(self) -> None:
        code, out, _ = run(vault("virtual", offset=0, probe=10000), "--max-victim-loss-bps", "5000")
        self.assertTrue(has(out, "probe", "inflation-exposure", "info") and code == 0, out)

    def test_loss_exactly_at_the_limit_is_info(self) -> None:
        self.assertTrue(has(run(vault("virtual", offset=0, probe=10000), "--max-victim-loss-bps", "3333")[1], "probe", "inflation-exposure", "info"))

    def test_vault_without_a_probe_has_no_probe_finding(self) -> None:
        self.assertEqual(count(run(vault())[1], "inflation-exposure"), 0)

    def test_json_number_input_exits_2(self) -> None:
        bad = obs("d", "deposit", 10, 9)
        bad["input"] = 10
        self.assert_exit2(vault(observations=[bad]), "input: expected a string of decimal digits below 2^256 (JSON numbers are refused)")

    def test_value_of_2_to_the_256_exits_2(self) -> None:
        bad = obs("d", "deposit", 10, 9)
        bad["output"] = str(2 ** 256)
        self.assert_exit2(vault(observations=[bad]), "output: expected a string of decimal digits below 2^256")

    def test_value_just_below_2_to_the_256_is_read(self) -> None:
        self.assertIn(run(vault(observations=[obs("d", "deposit", 10, 2 ** 256 - 1)]))[0], (0, 1))

    def test_number_with_a_sign_or_a_space_exits_2(self) -> None:
        for text in ("-5", " 5", "5 ", "1e3", "0x10", ""):
            bad = obs("d", "deposit", 10, 9)
            bad["total_assets"] = text
            self.assert_exit2(vault(observations=[bad]), "total_assets: expected a string of decimal digits")

    def test_unknown_fn_exits_2(self) -> None:
        self.assert_exit2(vault(observations=[obs("d", "maxDeposit", 10, 9)]), "fn: expected one of")

    def test_virtual_without_decimals_offset_exits_2(self) -> None:
        self.assert_exit2(vault("virtual"), "missing key 'decimals_offset'")

    def test_decimals_offset_of_19_exits_2(self) -> None:
        self.assert_exit2(vault("virtual", offset=19), "decimals_offset: expected a whole number from 0 to 18")

    def test_unknown_mode_exits_2(self) -> None:
        self.assert_exit2(vault("fancy"), "mode: expected one of plain, virtual")

    def test_zero_probe_deposit_exits_2(self) -> None:
        self.assert_exit2(vault(probe=0), "probe_deposit: expected a number above 0")

    def test_pair_to_a_missing_observation_exits_2(self) -> None:
        self.assert_exit2(vault(observations=[obs("a", "deposit", 10, 9, pair="nope")]), "no observation with id nope")

    def test_pair_with_a_different_state_exits_2(self) -> None:
        self.assert_exit2(vault(observations=[obs("p", "previewDeposit", 10, 9, assets=1001), obs("a", "deposit", 10, 9, pair="p")]), "different state or input")

    def test_pair_with_a_non_matching_function_exits_2(self) -> None:
        self.assert_exit2(vault(observations=[obs("p", "previewMint", 10, 9), obs("a", "deposit", 10, 9, pair="p")]), "expected a previewDeposit observation")

    def test_pair_on_a_preview_exits_2(self) -> None:
        self.assert_exit2(vault(observations=[obs("p", "previewDeposit", 10, 9), obs("q", "previewDeposit", 10, 9, pair="p")]), "only deposit, mint, withdraw and redeem take a pair")

    def test_duplicate_observation_ids_exit_2(self) -> None:
        self.assert_exit2(vault(observations=[obs("a", "deposit", 10, 9), obs("a", "deposit", 10, 9)]), "ids must be unique")

    def test_invalid_json_exits_2(self) -> None:
        self.assert_exit2("{not json", "not valid JSON")

    def test_nan_exits_2(self) -> None:
        self.assert_exit2('{"vaults": NaN}', "not valid JSON")

    def test_very_deep_nesting_exits_2(self) -> None:
        self.assert_exit2("[" * 200000, "not valid JSON")

    def test_missing_vault_id_exits_2(self) -> None:
        bad = vault()
        del bad["id"]
        self.assert_exit2(bad, "vaults[0]: missing key 'id'")

    def test_observation_id_with_a_space_exits_2(self) -> None:
        self.assert_exit2(vault(observations=[obs("a b", "deposit", 10, 9)]), "id: expected a short word")

    def test_empty_vaults_list_exits_2(self) -> None:
        self.assert_exit2('{"vaults": []}', "at least one vault")

    def test_empty_file_exits_2(self) -> None:
        self.assert_exit2("  ", "the file is empty")

    def test_invalid_utf8_exits_2(self) -> None:
        self.assert_exit2(b"{" + bytes([255]) + b"}", "not valid UTF-8")

    def test_unreadable_file_exits_2(self) -> None:
        out, err = io.StringIO(), io.StringIO()
        code = main(["no-such-file.json"], out, err)
        self.assertEqual((code, out.getvalue(), err.getvalue()), (2, "", "error: no-such-file.json: cannot read the file" + NL))

    def test_usage_errors_exit_2_with_one_stderr_line(self) -> None:
        usage = "error: expected [--json] [--max-victim-loss-bps N] FILE..." + NL
        for argv in ([], ["--json"], ["--nope", "a.json"], ["--json", "--json", "a.json"], ["--max-victim-loss-bps", "x", "a.json"],
                     ["--max-victim-loss-bps", "1", "--max-victim-loss-bps", "2", "a.json"], ["a.json", "--max-victim-loss-bps"], ["--max-victim-loss-bps", "12345678", "a.json"]):
            out, err = io.StringIO(), io.StringIO()
            code = main(argv, out, err, lambda path: b"")
            self.assertEqual((code, out.getvalue(), err.getvalue()), (2, "", usage), argv)

    def test_json_output_has_summary_and_findings(self) -> None:
        code, out, _ = run(vault(observations=[obs("d", "deposit", 10, 10)]), "--json")
        data = json.loads(out)
        self.assertEqual(code, 1)
        self.assertEqual(sorted(data), ["findings", "summary"])
        self.assertEqual(data["summary"], "files: 1, vaults: 1, observations: 1, errors: 1, warnings: 0")
        self.assertEqual(sorted(data["findings"][0]), ["check", "file", "message", "scope", "severity"])

    def test_two_files_are_both_counted_and_a_bad_second_file_exits_2(self) -> None:
        good = json.dumps({"vaults": [vault(observations=[obs("d", "deposit", 10, 9)])]}).encode("utf-8")
        files: Dict[str, bytes] = {"a.json": good, "b.json": good, "c.json": b"[]"}
        out, err = io.StringIO(), io.StringIO()
        self.assertEqual(main(["a.json", "b.json"], out, err, lambda path: files[path]), 0)
        self.assertEqual(out.getvalue().strip(), "files: 2, vaults: 2, observations: 2, errors: 0, warnings: 0")
        out, err = io.StringIO(), io.StringIO()
        self.assertEqual(main(["a.json", "c.json"], out, err, lambda path: files[path]), 2)
        self.assertEqual((out.getvalue(), err.getvalue()), ("", "error: c.json: the file: expected an object" + NL))


if __name__ == "__main__":
    unittest.main()
