// CUSA01715 v01.02: all five supported live cheats have validated signatures and stubs.
#include <cassert>
#include <cstdio>
#include <windows.h>
#include "../src/cheat_hook.h"

int main() {
    assert(GOW3_CHEAT_HOOK_COUNT == 5);
    auto* memory = static_cast<unsigned char*>(
        VirtualAlloc(nullptr, 4096, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
    assert(memory);
    unsigned char enabled = 0;
    for (unsigned i = 0; i < GOW3_CHEAT_HOOK_COUNT; ++i) {
        const auto& hook = gow3_cheat_hooks[i];
        assert(hook.id < 5);
        assert(gow3_cheat_signature_match(&hook, hook.original, hook.length));
        assert(!gow3_cheat_signature_match(&hook, hook.original, hook.length - 1));
        assert(gow3_cheat_build_stub(memory + i * 256, &hook,
                                     reinterpret_cast<uintptr_t>(&enabled),
                                     reinterpret_cast<uintptr_t>(memory + 2048)) < 192);
    }
    VirtualFree(memory, 0, MEM_RELEASE);
    std::puts("PASS: CUSA01715 v01.02 cheat signatures and stubs");
}
