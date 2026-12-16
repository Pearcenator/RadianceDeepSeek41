"""The ISA gate never reads a missing kernel count as 0, and a unit with no device code is reported as such.

Drives `radisa_pr_report.py isa-gate` through `main()` with the compiler and radisa replaced by
fixtures: `one_kernel.gfx1201.s` (one kernel with full `.s` metadata) and `host_only.gfx1201.s`
(a real clang 22 / ROCm 7.2 compile of libr4d/r4d_ar_entry.hip: `amdhsa.kernels: []` and a CUID byte).
The fake radisa reports copy the shape radisa returns for those inputs.
"""
import contextlib
import copy
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data" / "radisa_pr_report"
sys.path.insert(0, str(ROOT / "scripts" / "ci"))
import radisa_pr_report as rpr

KERNEL = "_Z6k_testPf"
SHORT = rpr._shorten_kernel_name(KERNEL)  # messages name kernels the way the report table does
FULL_META = {
    ".group_segment_fixed_size": 0, ".max_flat_workgroup_size": 256, ".private_segment_fixed_size": 0,
    ".sgpr_count": 4, ".sgpr_spill_count": 0, ".vgpr_count": 1, ".vgpr_spill_count": 0, ".wavefront_size": 32,
}


def kernel_rep(meta=None, name=KERNEL, instructions=3, findings=()):
    return {"name": name, "instructions": instructions, "metadata": dict(FULL_META if meta is None else meta),
            "findings": list(findings)}


def report(*kernels):
    return {"schema": "radisa-check-v1", "status": "PASS", "findings": [], "kernels": list(kernels)}


# What radisa returns for host_only.gfx1201.s (radisa-check-v1, rel-ci-suite ec779d8).
SNIPPET = {
    "name": "<snippet>", "instructions": 0,
    "metadata": {".group_segment_fixed_size": 0, ".max_flat_workgroup_size": None,
                 ".private_segment_fixed_size": 0, ".sgpr_count": 0, ".sgpr_spill_count": None,
                 ".vgpr_count": 0, ".vgpr_spill_count": None, ".wavefront_size": 32},
    "findings": [{"rule": "BYTE_COVERAGE", "severity": "incomplete",
                  "message": "not every kernel byte was decoded", "pc": None}],
}


class IsaGateTest(unittest.TestCase):
    def run_gate(self, units):
        """units: {relative .hip path: (.s text, radisa report)}. Returns (rc, report json, markdown, stderr)."""
        with tempfile.TemporaryDirectory() as tmp:
            src, out = Path(tmp) / "src", Path(tmp) / "out"
            by_stem = {}
            for rel, (asm, rep) in units.items():
                p = src / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("// fixture\n")
                by_stem[p.stem] = (asm, rep)

            def fake_compile(hip_path, out_asm, **_kw):
                out_asm.parent.mkdir(parents=True, exist_ok=True)
                out_asm.write_text(by_stem[Path(hip_path).stem][0])
                return True, "", ["clang++", "-S", "--cuda-device-only", "-o", str(out_asm), str(hip_path)]

            def fake_radisa(asm_path, **_kw):
                rep = by_stem[Path(asm_path).name.split(".")[0]][1]
                return 0, copy.deepcopy(rep), ""

            md = Path(tmp) / "summary.md"
            argv = ["isa-gate", "--radiance-dir", str(src), "--suite-dir", str(src), "--clangxx", "/none/clang++",
                    "--rocm-include", str(src), "--out-dir", str(out), "--summary-md", str(md),
                    *[str(src / rel) for rel in units]]
            err = io.StringIO()
            with patch.object(rpr, "_compile_hip_to_gfx1201_asm", fake_compile), \
                    patch.object(rpr, "_run_radisa_check", fake_radisa), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                rc = rpr.main(argv)
            return rc, json.loads((out / "radisa_pr_report.json").read_text()), md.read_text(), err.getvalue()

    @classmethod
    def setUpClass(cls):
        cls.kernel_s = (DATA / "one_kernel.gfx1201.s").read_text()
        cls.host_s = (DATA / "host_only.gfx1201.s").read_text()

    def test_null_spill_count_filled_from_asm_metadata(self):
        meta = dict(FULL_META, **{".vgpr_spill_count": None})
        rc, rep, _, err = self.run_gate({"lib/k.hip": (self.kernel_s, report(kernel_rep(meta)))})
        self.assertEqual(rc, 0, rep["failures"])
        row = rep["kernels"][0]
        self.assertEqual(row["vgpr_spills"], 0)
        self.assertEqual(row["meta_from_asm"], [".vgpr_spill_count"])
        self.assertIn(f"[radisa-gate] lib/k.hip::{SHORT}", err)

    def test_null_in_both_sources_fails_naming_unit_kernel_field(self):
        meta = dict(FULL_META, **{".vgpr_spill_count": None})
        asm = self.kernel_s.replace("    .vgpr_spill_count: 0\n", "")
        rc, rep, _, _ = self.run_gate({"lib/k.hip": (asm, report(kernel_rep(meta)))})
        self.assertEqual(rc, 1)
        self.assertEqual(rep["status"], "FAIL")
        self.assertIn(f"lib/k.hip::{SHORT}: .vgpr_spill_count is missing in radisa's report and in the .s metadata",
                      rep["failures"])
        self.assertIsNone(rep["kernels"][0]["vgpr_spills"])

    def test_numeric_counts_unchanged(self):
        rc, rep, _, _ = self.run_gate({"lib/k.hip": (self.kernel_s, report(kernel_rep()))})
        self.assertEqual(rc, 0, rep["failures"])
        row = rep["kernels"][0]
        self.assertEqual((row["vgprs"], row["sgprs"], row["private_bytes"], row["vgpr_spills"], row["sgpr_spills"]),
                         (1, 4, 0, 0, 0))
        self.assertEqual(row["meta_from_asm"], [])
        self.assertEqual(rep["kernels_checked"], 1)
        # A real VGPR spill still fails the way it did before.
        meta = dict(FULL_META, **{".vgpr_spill_count": 2, ".private_segment_fixed_size": 8})
        rc, rep, _, _ = self.run_gate({"lib/k.hip": (self.kernel_s, report(kernel_rep(meta)))})
        self.assertEqual(rc, 1)
        self.assertIn("unexpected scratch spill (private=8B, vgpr_spills=2, sgpr_spills=0)", rep["failures"][0])

    def test_host_only_unit_is_a_visible_row(self):
        rc, rep, md, err = self.run_gate({"libr4d/r4d_ar_entry.hip": (self.host_s, report(SNIPPET))})
        self.assertEqual(rc, 0, rep["failures"])
        self.assertEqual(rep["host_only_units"], ["libr4d/r4d_ar_entry.hip"])
        self.assertEqual(rep["kernels_checked"], 0)
        self.assertIn("| `libr4d/r4d_ar_entry.hip` | 0 kernels (host-only) |", md)
        self.assertIn("Host-only units (0 kernels):** 1", md)
        self.assertIn("libr4d/r4d_ar_entry.hip: 0 kernels (host-only)", err)

    def test_empty_kernel_list_but_snippet_has_an_instruction_fails(self):
        snip = dict(SNIPPET, instructions=1)
        rc, rep, _, _ = self.run_gate({"libr4d/r4d_ar_entry.hip": (self.host_s, report(snip))})
        self.assertEqual(rc, 1)
        self.assertEqual(rep["host_only_units"], [])
        self.assertTrue(any("BYTE_COVERAGE" in f for f in rep["failures"]), rep["failures"])
        self.assertTrue(any(".vgpr_spill_count is missing" in f for f in rep["failures"]), rep["failures"])

    def test_other_near_misses_fail(self):
        two = report(SNIPPET, dict(SNIPPET, name="<snippet2>"))
        rc, rep, _, _ = self.run_gate({"libr4d/r4d_ar_entry.hip": (self.host_s, two)})
        self.assertEqual(rc, 1, "a second pseudo-kernel is not host-only")
        unreadable = self.host_s.replace("amdhsa.kernels:  []", "amdhsa.kernls:  []")
        rc, rep, _, _ = self.run_gate({"libr4d/r4d_ar_entry.hip": (unreadable, report(SNIPPET))})
        self.assertEqual(rc, 1)
        self.assertTrue(any("cannot read the amdhsa.kernels list" in f for f in rep["failures"]), rep["failures"])
        bare = self.host_s.replace("amdhsa.kernels:  []", "amdhsa.kernels:")
        rc, rep, _, _ = self.run_gate({"libr4d/r4d_ar_entry.hip": (bare, report(SNIPPET))})
        self.assertEqual(rc, 1, "a bare `amdhsa.kernels:` is null, not an explicit empty list")
        # An empty kernel list with no radisa entry at all is not host-only either: no silent skip.
        rc, rep, md, _ = self.run_gate({"libr4d/r4d_ar_entry.hip": (self.host_s, report())})
        self.assertEqual(rc, 1)
        self.assertIn("libr4d/r4d_ar_entry.hip: the .s lists no kernels, but it is not a host-only unit "
                      "(radisa returned 0 entries; host-only needs one 0-instruction <snippet> and no kernel "
                      "symbol in the .s)", rep["failures"])

    def test_asm_kernel_radisa_did_not_return_fails(self):
        rc, rep, _, _ = self.run_gate({"lib/k.hip": (self.kernel_s, report())})
        self.assertEqual(rc, 1)
        self.assertIn(f"lib/k.hip::{SHORT}: kernel is in the .s metadata but radisa did not report it",
                      rep["failures"])

    def test_two_units_are_both_audited(self):
        rc, rep, md, _ = self.run_gate({
            "libr4d/r4d_ar_entry.hip": (self.host_s, report(SNIPPET)),
            "lib/k.hip": (self.kernel_s, report(kernel_rep())),
        })
        self.assertEqual(rc, 0, rep["failures"])
        self.assertEqual(rep["units_checked"], 2)
        self.assertEqual(sorted({r["unit"] for r in rep["kernels"]}), ["lib/k.hip", "libr4d/r4d_ar_entry.hip"])
        self.assertEqual((rep["kernels_checked"], len(rep["host_only_units"])), (1, 1))
        self.assertIn("Units compiled on CPU (`--offload-arch=gfx1201`):** 2", md)


if __name__ == "__main__":
    unittest.main()
