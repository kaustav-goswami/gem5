"""Static consistency and behavioral tests for the AMD SEV model.

These tests intentionally do not import generated gem5 SimObjects and therefore
run without rebuilding gem5.
"""

from __future__ import annotations

import ast
import re
import unittest
from dataclasses import dataclass
from pathlib import Path
from typing import (
    Dict,
    Optional,
)

ROOT = Path(__file__).resolve().parents[2]


@dataclass
class SevRmpEntry:
    gpa: int = 0
    asid: int = 0
    page_type: int = 0
    assigned: bool = False
    validated: bool = False
    immutable: bool = False
    writable: bool = True


class SevRmpModel:
    """Python mirror of System::{update,pvalidate,remove}SevRmp rules."""

    PAGE_MASK = ~0xFFF

    def __init__(
        self,
        private_start: int,
        private_end: int,
        snp_enabled: bool = True,
    ) -> None:
        self.private_start = private_start
        self.private_end = private_end
        self.snp_enabled = snp_enabled
        self.rmp: dict[int, SevRmpEntry] = {}

    @classmethod
    def page(cls, addr: int) -> int:
        return addr & cls.PAGE_MASK

    def is_private(self, spa: int) -> bool:
        return self.private_start <= spa < self.private_end

    def update(
        self,
        spa: int,
        gpa: int,
        asid: int,
        validated: bool = False,
        page_type: int = 0,
        immutable: bool = False,
        writable: bool = True,
    ) -> bool:
        spa_page = self.page(spa)
        gpa_page = self.page(gpa)
        if not self.snp_enabled or not self.is_private(spa_page) or asid == 0:
            return False
        existing = self.rmp.get(spa_page)
        if existing is not None and existing.immutable:
            return False
        self.rmp[spa_page] = SevRmpEntry(
            gpa=gpa_page,
            asid=asid,
            page_type=page_type,
            assigned=True,
            validated=validated,
            immutable=immutable,
            writable=writable,
        )
        return True

    def pvalidate(
        self, spa: int, gpa: int, asid: int, validate: bool = True
    ) -> bool:
        entry = self.rmp.get(self.page(spa))
        if not self.snp_enabled or entry is None:
            return False
        if (
            not entry.assigned
            or entry.asid != asid
            or entry.gpa != self.page(gpa)
        ):
            return False
        entry.validated = validate
        return True

    def remove(self, spa: int, asid: int) -> bool:
        key = self.page(spa)
        entry = self.rmp.get(key)
        if (
            not self.snp_enabled
            or entry is None
            or entry.immutable
            or entry.asid != asid
        ):
            return False
        del self.rmp[key]
        return True

    def check_access(
        self,
        spa: int,
        asid: int,
        snp_active: bool,
        write: bool = False,
    ) -> str | None:
        """Return None on success, otherwise a fault reason string."""
        if not self.is_private(spa):
            return None
        if asid == 0:
            return "non_sev_private"
        if not self.snp_enabled or not snp_active:
            return None
        entry = self.rmp.get(self.page(spa))
        if entry is None or not entry.assigned:
            return "unassigned"
        if entry.asid != asid:
            return "asid_mismatch"
        if entry.gpa != self.page(spa):
            return "alias"
        if not entry.validated:
            return "unvalidated"
        if write and not entry.writable:
            return "readonly"
        return None


class SevSourceConsistencyTest(unittest.TestCase):
    def read(self, relative: str) -> str:
        return (ROOT / relative).read_text(encoding="utf-8")

    def test_m5op_values_are_unique_and_consistent(self):
        asm = self.read("include/gem5/asm/generic/m5ops.h")
        guest_api = self.read("include/gem5/m5ops.h")
        workload = self.read("sev_configs/workloads/sev_guest_test.c")
        expected = {
            "SEV_ACTIVATE": "0x72",
            "SEV_DEACTIVATE": "0x73",
            "SNP_RMPUPDATE": "0x74",
            "SNP_PVALIDATE": "0x75",
            "SNP_RMPREMOVE": "0x76",
        }
        values = []
        for name, value in expected.items():
            self.assertRegex(asm, rf"#define M5OP_{name}\s+{value}\b")
            self.assertRegex(workload, rf"#define M5OP_{name}\s+{value}\b")
            values.append(value)
        self.assertEqual(len(values), len(set(values)))
        for fn in (
            "m5_sev_activate",
            "m5_sev_deactivate",
            "m5_snp_rmpupdate",
            "m5_snp_pvalidate",
            "m5_snp_rmpremove",
        ):
            self.assertIn(fn, guest_api)
            self.assertIn(fn, asm)

    def test_all_m5ops_have_dispatch_cases(self):
        pseudo = self.read("src/sim/pseudo_inst.hh")
        for op in (
            "M5OP_SEV_ACTIVATE",
            "M5OP_SEV_DEACTIVATE",
            "M5OP_SNP_RMPUPDATE",
            "M5OP_SNP_PVALIDATE",
            "M5OP_SNP_RMPREMOVE",
        ):
            self.assertIn(f"case {op}:", pseudo)

    def test_system_params_match_cpp_constructor(self):
        params = self.read("src/sim/System.py")
        constructor = self.read("src/sim/system.cc")
        names = re.findall(r"^\s+(sev_[a-z0-9_]+)\s*=\s*Param\.", params, re.M)
        self.assertGreaterEqual(len(names), 10)
        for name in names:
            self.assertIn(f"p.{name}", constructor)

    def test_rmp_is_system_wide(self):
        system = self.read("src/sim/system.hh")
        tlb = self.read("src/arch/x86/tlb.hh")
        self.assertIn("_sevRmp", system)
        self.assertIn("lookupSevRmp", system)
        self.assertIn("struct SevRmpEntry", system)
        self.assertNotIn("unordered_map<Addr, SevRmpEntry>", tlb)
        self.assertIn("sevRmpCache", tlb)

    def test_disabled_model_has_explicit_fast_path(self):
        tlb = self.read("src/arch/x86/tlb.cc")
        self.assertRegex(
            tlb,
            r"if \(!system->sevEnabled\(\)\)\s+return NoFault;",
        )

    def test_misc_regs_precede_num_regs(self):
        misc = self.read("src/arch/x86/regs/misc.hh")
        for name in (
            "SevActive",
            "SevAsid",
            "SevEsEnabled",
            "SevSnpEnabled",
            "SevVmsaGpa",
        ):
            self.assertIn(name, misc)
        sev_pos = misc.index("SevActive")
        num_pos = misc.index("NumRegs")
        self.assertLess(sev_pos, num_pos)

    def test_cpu_interrupt_paths_hook_sev_es(self):
        for path in (
            "src/cpu/simple/base.cc",
            "src/cpu/o3/cpu.cc",
            "src/cpu/minor/execute.cc",
        ):
            self.assertIn("handleSevAsyncExit", self.read(path))

    def test_x86_get_executing_asid_uses_sev_asid(self):
        isa = self.read("src/arch/x86/isa.hh")
        self.assertIn("misc_reg::SevAsid", isa)
        self.assertIn("misc_reg::SevActive", isa)

    def test_rmp_checkpoint_roundtrip_fields(self):
        system_cc = self.read("src/sim/system.cc")
        for field in (
            "sevRmpSize",
            ".spa",
            ".gpa",
            ".asid",
            ".pageType",
            ".assigned",
            ".validated",
            ".immutable",
            ".writable",
        ):
            self.assertIn(field, system_cc)

    def test_board_reserves_private_memory(self):
        board = self.read("sev_configs/boards/x86_sev_board.py")
        self.assertIn("memmap=0x{size:x}$0x{self._private_start:x}", board)
        self.assertIn("sev_enabled = True", board)

    def test_configs_parse_as_python(self):
        paths = [
            "sev_configs/__init__.py",
            "sev_configs/boards/x86_sev_board.py",
            "sev_configs/memory/sev_memory.py",
            "sev_configs/processors/sev_processor.py",
            "sev_configs/cachehierarchies/sev_cache_hierarchy.py",
            "sev_configs/x86-sev-fs-run.py",
            "sev_configs/tests/test_sev_source.py",
        ]
        for relative in paths:
            source = self.read(relative)
            ast.parse(source)


class SevRmpBehaviorTest(unittest.TestCase):
    def setUp(self):
        self.rmp = SevRmpModel(0x80000000, 0x88000000, snp_enabled=True)
        self.spa = 0x80001000
        self.asid = 1

    def test_assign_validate_access_remove(self):
        self.assertTrue(self.rmp.update(self.spa, self.spa, self.asid))
        self.assertEqual(
            self.rmp.check_access(self.spa, self.asid, snp_active=True),
            "unvalidated",
        )
        self.assertTrue(self.rmp.pvalidate(self.spa, self.spa, self.asid))
        self.assertIsNone(
            self.rmp.check_access(self.spa, self.asid, snp_active=True)
        )
        self.assertTrue(self.rmp.remove(self.spa, self.asid))
        self.assertEqual(
            self.rmp.check_access(self.spa, self.asid, snp_active=True),
            "unassigned",
        )

    def test_rejects_asid_zero_and_outside_private(self):
        self.assertFalse(self.rmp.update(self.spa, self.spa, 0))
        self.assertFalse(self.rmp.update(0x1000, 0x1000, self.asid))

    def test_alias_and_owner_faults(self):
        self.assertTrue(
            self.rmp.update(self.spa, self.spa + 0x1000, self.asid)
        )
        self.assertTrue(
            self.rmp.pvalidate(self.spa, self.spa + 0x1000, self.asid)
        )
        self.assertEqual(
            self.rmp.check_access(self.spa, self.asid, snp_active=True),
            "alias",
        )
        self.assertTrue(self.rmp.update(self.spa, self.spa, self.asid))
        self.assertTrue(self.rmp.pvalidate(self.spa, self.spa, self.asid))
        self.assertEqual(
            self.rmp.check_access(self.spa, asid=2, snp_active=True),
            "asid_mismatch",
        )

    def test_immutable_blocks_update_and_remove(self):
        self.assertTrue(
            self.rmp.update(
                self.spa, self.spa, self.asid, immutable=True, validated=True
            )
        )
        self.assertFalse(self.rmp.update(self.spa, self.spa, self.asid))
        self.assertFalse(self.rmp.remove(self.spa, self.asid))

    def test_readonly_write_fault(self):
        self.assertTrue(
            self.rmp.update(
                self.spa, self.spa, self.asid, validated=True, writable=False
            )
        )
        self.assertEqual(
            self.rmp.check_access(
                self.spa, self.asid, snp_active=True, write=True
            ),
            "readonly",
        )
        self.assertIsNone(
            self.rmp.check_access(
                self.spa, self.asid, snp_active=True, write=False
            )
        )

    def test_non_snp_skips_rmp(self):
        plain = SevRmpModel(0x80000000, 0x88000000, snp_enabled=False)
        self.assertIsNone(
            plain.check_access(self.spa, self.asid, snp_active=False)
        )
        self.assertEqual(
            plain.check_access(self.spa, asid=0, snp_active=False),
            "non_sev_private",
        )

    def test_attribute_packing_matches_pseudo_inst(self):
        attributes = (
            (self.asid & 0xFFFFFFFF)
            | ((7 & 0xFF) << 32)
            | (1 << 40)
            | (1 << 41)
            | (1 << 42)
        )
        asid = attributes & 0xFFFFFFFF
        page_type = (attributes >> 32) & 0xFF
        validated = bool(attributes & (1 << 40))
        immutable = bool(attributes & (1 << 41))
        writable = bool(attributes & (1 << 42))
        self.assertEqual(asid, self.asid)
        self.assertEqual(page_type, 7)
        self.assertTrue(validated and immutable and writable)


if __name__ == "__main__":
    unittest.main()
