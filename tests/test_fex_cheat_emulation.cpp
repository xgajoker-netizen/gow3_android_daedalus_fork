#include "../src/cheat_hook.h"
#include <array>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>

static uint32_t float_bits(float value) {
    uint32_t bits;
    std::memcpy(&bits, &value, sizeof(bits));
    return bits;
}
static uint32_t read32(const uint8_t* p, size_t offset) {
    uint32_t value;
    std::memcpy(&value, p + offset, sizeof(value));
    return value;
}
static void write32(uint8_t* p, size_t offset, uint32_t value) {
    std::memcpy(p + offset, &value, sizeof(value));
}
static void set_base(GuestRegs& regs, unsigned id, uintptr_t base) {
    switch (id) {
    case GOW3_CHEAT_HEALTH: regs.gpr[GUEST_R13] = base; break;
    case GOW3_CHEAT_MAGIC:
    case GOW3_CHEAT_RAGE: regs.gpr[GUEST_RBX] = base; break;
    case GOW3_CHEAT_ITEM:
    case GOW3_CHEAT_ORBS: regs.gpr[GUEST_RDI] = base; break;
    default: assert(false);
    }
}
static unsigned displacement(unsigned id) {
    switch (id) {
    case GOW3_CHEAT_HEALTH: return 0x1cc;
    case GOW3_CHEAT_MAGIC: return 0x1d0;
    case GOW3_CHEAT_ITEM: return 0x1d4;
    case GOW3_CHEAT_RAGE: return 0x1d8;
    case GOW3_CHEAT_ORBS: return 0x1e8;
    default: assert(false); return 0;
    }
}

int main() {
    assert(GOW3_CHEAT_HOOK_COUNT == 5);
    for (unsigned i = 0; i < GOW3_CHEAT_HOOK_COUNT; ++i) {
        const Gow3CheatHook& hook = gow3_cheat_hooks[i];
        const unsigned id = hook.id;
        const unsigned disp = displacement(id);

        std::array<uint8_t, 1024> player{};
        GuestRegs regs{};
        switch (id) {
        case GOW3_CHEAT_HEALTH: regs.gpr[GUEST_R13] = reinterpret_cast<uintptr_t>(player.data()); break;
        case GOW3_CHEAT_MAGIC:
        case GOW3_CHEAT_RAGE: regs.gpr[GUEST_RBX] = reinterpret_cast<uintptr_t>(player.data()); break;
        case GOW3_CHEAT_ITEM:
        case GOW3_CHEAT_ORBS: regs.gpr[GUEST_RDI] = reinterpret_cast<uintptr_t>(player.data()); break;
        default: assert(false);
        }
        regs.rip = 0x200000;
        regs.xmm[0][0] = float_bits(12.5f);
        regs.xmm[1][0] = float_bits(17.5f);
        write32(player.data(), disp, float_bits(77.0f));
        if (id == GOW3_CHEAT_HEALTH) {
            write32(player.data(), 0x1d0, float_bits(250.0f));
            player[0x298] = 0;
        }
        gow3_cheat_emulate_fex(&regs, &hook);
        uint32_t expected = float_bits(77.0f);
        if (id == GOW3_CHEAT_HEALTH) expected = float_bits(250.0f);
        if (id == GOW3_CHEAT_RAGE) expected = UINT32_C(0x4e6e6b28);
        if (id == GOW3_CHEAT_ORBS) expected = UINT32_C(0x497423f0);
        assert(read32(player.data(), disp) == expected);
        if (id == GOW3_CHEAT_HEALTH || id == GOW3_CHEAT_MAGIC || id == GOW3_CHEAT_ITEM) {
            assert((uint32_t)regs.xmm[0][0] == expected);
            assert(regs.xmm[0][1] == 0);
        }
        assert(regs.rip == 0x200000 + hook.length);
    }

    const Gow3CheatHook& health = gow3_cheat_hooks[0];
    std::array<uint8_t, 1024> player{};
    GuestRegs regs{};
    regs.gpr[GUEST_R13] = reinterpret_cast<uintptr_t>(player.data());
    regs.rip = 0x300000;
    regs.xmm[0][0] = float_bits(33.0f);
    write32(player.data(), 0x1cc, float_bits(11.0f));
    player[0x298] = 1;
    const uint64_t before[4] = {regs.xmm[0][0], regs.xmm[0][1], regs.xmm[0][2], regs.xmm[0][3]};
    gow3_cheat_emulate_fex(&regs, &health);
    assert(read32(player.data(), 0x1cc) == float_bits(33.0f));
    assert(std::memcmp(regs.xmm[0], before, sizeof(before)) == 0);

    std::puts("PASS: FEX cheat callback emulates all five CUSA01715 scalar hooks");
}
