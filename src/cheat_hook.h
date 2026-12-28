/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef GOW3_CHEAT_HOOK_H
#define GOW3_CHEAT_HOOK_H
#include "guest_cpu.h"
#include <stdint.h>
#include <string.h>

enum { GOW3_CHEAT_HEALTH, GOW3_CHEAT_MAGIC, GOW3_CHEAT_ITEM, GOW3_CHEAT_RAGE,
       GOW3_CHEAT_ORBS, GOW3_CHEAT_VERY_HARD, GOW3_CHEAT_DOUBLE_JUMPS, GOW3_CHEAT_COUNT };
typedef struct {
    uint32_t offset;
    unsigned id, length, replacement_length;
    unsigned char original[9], replacement[40];
} Gow3CheatHook;
/* Celogamez's GoldHEN data for CUSA01715 v01.02, adapted to the runtime's live toggles.
 * https://github.com/GoldHEN/GoldHEN_Cheat_Repository/blob/main/json/CUSA01715_01.02.json */
static const Gow3CheatHook gow3_cheat_hooks[] = {
    {0x503fe,GOW3_CHEAT_HEALTH,9,30,
     {0xc4,0xc1,0x7a,0x11,0x85,0xcc,0x01,0,0},
     {0x9c,0x41,0x80,0xbd,0x98,0x02,0,0,0,0x75,9,
      0xc4,0xc1,0x7a,0x10,0x85,0xd0,0x01,0,0,0x9d,
      0xc4,0xc1,0x7a,0x11,0x85,0xcc,0x01,0,0}},
    {0x72ccc,GOW3_CHEAT_MAGIC,8,16,
     {0xc5,0xfa,0x11,0x83,0xd0,0x01,0,0},
     {0xc5,0xfa,0x10,0x83,0xd0,0x01,0,0,
      0xc5,0xfa,0x11,0x83,0xd0,0x01,0,0}},
    {0x72d87,GOW3_CHEAT_ITEM,8,16,
     {0xc5,0xfa,0x11,0x87,0xd4,0x01,0,0},
     {0xc5,0xfa,0x10,0x87,0xd4,0x01,0,0,
      0xc5,0xfa,0x11,0x87,0xd4,0x01,0,0}},
    {0x6a9a8,GOW3_CHEAT_RAGE,8,10,
     {0xc5,0xfa,0x11,0x8b,0xd8,0x01,0,0},
     {0xc7,0x83,0xd8,0x01,0,0,0x28,0x6b,0x6e,0x4e}},
    {0x6a9ec,GOW3_CHEAT_ORBS,8,10,
     {0xc5,0xfa,0x11,0x87,0xe8,0x01,0,0},
     {0xc7,0x87,0xe8,0x01,0,0,0xf0,0x23,0x74,0x49}}
};
#define GOW3_CHEAT_HOOK_COUNT (sizeof(gow3_cheat_hooks)/sizeof(gow3_cheat_hooks[0]))

/* FEX traps the original instruction and performs its equivalent scalar operation here.
 * This avoids transferring execution from the JIT into a separately generated guest stub. */
static inline void gow3_cheat_set_xmm_scalar(GuestRegs *regs, unsigned reg, uint32_t value) {
    regs->xmm[reg][0] = value;
    regs->xmm[reg][1] = 0;
    regs->xmm[reg][2] = 0;
    regs->xmm[reg][3] = 0;
}

static inline void gow3_cheat_emulate_fex(GuestRegs *regs, const Gow3CheatHook *hook) {
    uintptr_t base = 0;
    uint32_t displacement = 0;
    unsigned value_reg = 0;
    switch (hook->id) {
    case GOW3_CHEAT_HEALTH:
        base = (uintptr_t)regs->gpr[GUEST_R13]; displacement = 0x1cc; value_reg = 0; break;
    case GOW3_CHEAT_MAGIC:
        base = (uintptr_t)regs->gpr[GUEST_RBX]; displacement = 0x1d0; value_reg = 0; break;
    case GOW3_CHEAT_ITEM:
        base = (uintptr_t)regs->gpr[GUEST_RDI]; displacement = 0x1d4; value_reg = 0; break;
    case GOW3_CHEAT_RAGE:
        base = (uintptr_t)regs->gpr[GUEST_RBX]; displacement = 0x1d8; value_reg = 1; break;
    case GOW3_CHEAT_ORBS:
        base = (uintptr_t)regs->gpr[GUEST_RDI]; displacement = 0x1e8; value_reg = 0; break;
    default:
        regs->rip += hook->length;
        return;
    }

    if (!base || base > UINTPTR_MAX - 0x298) {
        regs->rip += hook->length;
        return;
    }
    const uintptr_t destination = base + displacement;
    uint32_t value = (uint32_t)regs->xmm[value_reg][0];

    switch (hook->id) {
    case GOW3_CHEAT_HEALTH: {
        uint8_t protected_state = 0;
        memcpy(&protected_state, (const void *)(base + 0x298), sizeof(protected_state));
        if (!protected_state) {
            memcpy(&value, (const void *)(base + 0x1d0), sizeof(value));
            gow3_cheat_set_xmm_scalar(regs, 0, value);
        }
        break;
    }
    case GOW3_CHEAT_MAGIC:
    case GOW3_CHEAT_ITEM:
        memcpy(&value, (const void *)destination, sizeof(value));
        gow3_cheat_set_xmm_scalar(regs, 0, value);
        break;
    case GOW3_CHEAT_RAGE:
        value = UINT32_C(0x4e6e6b28);
        break;
    case GOW3_CHEAT_ORBS:
        value = UINT32_C(0x497423f0);
        break;
    default:
        break;
    }

    memcpy((void *)destination, &value, sizeof(value));
    regs->rip += hook->length;
}

static inline int gow3_cheat_signature_match(const Gow3CheatHook *hook,
                                            const unsigned char *code, uint64_t size) {
    return size >= hook->length && !memcmp(code, hook->original, hook->length);
}
static inline unsigned gow3_cheat_build_stub(unsigned char *out, const Gow3CheatHook *hook,
                                            uintptr_t flag, uintptr_t resume) {
    /* Keep the SysV red zone, GPRs and condition flags intact; no host call on the hot path. */
    const unsigned char prefix[] = {
        0x48,0x8d,0x64,0x24,0x80,0x9c,0x50,0x48,0xb8,0,0,0,0,0,0,0,0,
        0x80,0x38,0,0x74,0
    };
    const unsigned char restore[] = {0x58,0x9d};
    const unsigned char stack[] = {0x48,0x8d,0xa4,0x24,0x80,0,0,0};
    const unsigned char jump[] = {0xff,0x25,0,0,0,0};
    unsigned n = sizeof(prefix);
    memcpy(out, prefix, n);
    memcpy(out + 9, &flag, 8);
    out[21] = (unsigned char)(sizeof(restore) + hook->replacement_length + sizeof(stack) + 14);
    memcpy(out+n,restore,sizeof(restore)); n += sizeof(restore);
    memcpy(out+n,hook->replacement,hook->replacement_length); n += hook->replacement_length;
    memcpy(out+n,stack,sizeof(stack)); n += sizeof(stack);
    memcpy(out+n,jump,sizeof(jump)); n += sizeof(jump);
    memcpy(out+n,&resume,8); n += 8;
    memcpy(out+n,restore,sizeof(restore)); n += sizeof(restore);
    memcpy(out+n,hook->original,hook->length); n += hook->length;
    memcpy(out+n,stack,sizeof(stack)); n += sizeof(stack);
    memcpy(out+n,jump,sizeof(jump)); n += sizeof(jump);
    memcpy(out+n,&resume,8); n += 8;
    return n;
}
#endif
