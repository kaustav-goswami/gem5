"""Source consistency checks for the TDX model. No gem5 build needed.

  python3 -m unittest tdx_configs.tests.test_tdx_source -v
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def defines(path):
    text = (ROOT / path).read_text()
    return {
        name: int(value, 16)
        for name, value in re.findall(
            r"#define\s+(M5OP_\w+)\s+(0x[0-9a-fA-F]+)", text
        )
    }


class TdxSourceTest(unittest.TestCase):
    def test_guest_op_numbers_match_gem5(self):
        gem5 = defines("include/gem5/asm/generic/m5ops.h")
        for name, value in defines("tdx_configs/workloads/tdx_ops.h").items():
            self.assertEqual(gem5[name], value, name)

    def test_every_tdx_op_is_dispatched(self):
        dispatch = (ROOT / "src/sim/pseudo_inst.hh").read_text()
        for name in defines("include/gem5/asm/generic/m5ops.h"):
            if name.startswith("M5OP_TDX_"):
                self.assertIn(f"case {name}:", dispatch)

    def test_every_system_parameter_is_read(self):
        params = (ROOT / "src/sim/System.py").read_text()
        source = (ROOT / "src/sim/system.cc").read_text()
        names = re.findall(r"^    ((?:tdx_\w+|vm_exit_latency)) = Param",
                           params, re.M)
        self.assertTrue(names)
        for name in names:
            self.assertIn(f"p.{name}", source)


if __name__ == "__main__":
    unittest.main()
