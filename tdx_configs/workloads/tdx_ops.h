/*
 * Guest-side wrappers for the gem5 TDX pseudo-ops (x86 magic instruction).
 *
 * The magic instruction does not serialize the O3 pipeline, so every wrapper
 * that changes state is followed by mfence: without it a younger load can
 * execute before the operation takes effect.
 */
#ifndef TDX_OPS_H
#define TDX_OPS_H

#include <stdint.h>

#define M5OP_RPNS        0x07
#define M5OP_RESET_STATS 0x40
#define M5OP_DUMP_STATS  0x41
#define M5OP_TDX_ENTER   0x78
#define M5OP_TDX_EXIT    0x79
#define M5OP_TDX_VMCALL  0x7a
#define M5OP_TDX_MAP_GPA 0x7b

#define TDX_M5OP(func, a0, a1, a2)                                        \
    ({                                                                    \
        uint64_t ret_;                                                    \
        register uint64_t d_ __asm__("rdx") = (uint64_t)(a2);             \
        __asm__ volatile(".byte 0x0F, 0x04; .word %c[op]"                 \
                         : "=a"(ret_), "+r"(d_)                           \
                         : "D"((uint64_t)(a0)), "S"((uint64_t)(a1)),      \
                           [op] "i"(func)                                 \
                         : "memory", "rcx", "r8", "r9", "r10", "r11");    \
        __asm__ volatile("mfence" ::: "memory");                          \
        ret_;                                                             \
    })

static inline uint64_t m5_time_ns(void)
{ return TDX_M5OP(M5OP_RPNS, 0, 0, 0); }
static inline void m5_stats_reset(void)
{ TDX_M5OP(M5OP_RESET_STATS, 0, 0, 0); }
static inline void m5_stats_dump(void)
{ TDX_M5OP(M5OP_DUMP_STATS, 0, 0, 0); }
static inline void tdx_enter(void)
{ TDX_M5OP(M5OP_TDX_ENTER, 0, 0, 0); }
static inline void tdx_exit(void)
{ TDX_M5OP(M5OP_TDX_EXIT, 0, 0, 0); }
/* kind: 0 = direct TDCALL, 1 = through #VE. */
static inline void tdx_vmcall(uint64_t kind)
{ TDX_M5OP(M5OP_TDX_VMCALL, kind, 0, 0); }
static inline void tdx_map_gpa(void *p, uint64_t size, int shared)
{ TDX_M5OP(M5OP_TDX_MAP_GPA, p, size, shared); }

#endif
