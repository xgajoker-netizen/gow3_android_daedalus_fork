# Daedalus 3.0.0 Mali cheat-fix investigation

Target branch: `daedalus-3.0.0-mali-cheat-fix`

## Target test configuration

- Daedalus: official v3.0.0 Bionic source
- Device GPU: Mali-G57 MC2
- Driver: PanVK R11
- Game: God of War III Remastered, CUSA01715, APP_VER 01.02
- Verified EBOOT SHA-256 from the user's patch-status report:
  `6e72330e9092e5164049b865e5568f2d450904001a73fe0a2f4b39194c195b3c`
- Requested cheats: Infinite Health, Infinite Magic, Infinite Orbs

## Confirmed source findings

1. `src/probe.c` wraps all cheat/actor/orb native installers in `#if defined(GUEST_CPU_NATIVE)`. The non-native branch explicitly skips the installers. Its comment says the JIT hook path is not wired.
2. `src/guest_cpu.h` already declares `guest_cpu_hook(address, size, GuestHook)` for translated guest code. The API contract says the callback receives guest registers and must set `regs->rip`.
3. The existing `src/cheat_hook.h` hook table is documented as adapted from CUSA01623 v01.02 GoldHEN data. It is not validated for CUSA01715.
4. `install_cheats()` in `src/probe.c` explicitly returns unless the SFO reports CUSA01623 and APP_VER 01.02.
5. The old cheat table includes health, magic, item meter, Rage, and red-orb hooks, but those hooks are not a validated implementation of the requested CUSA01715 build.
6. The user's patch-status report lists only nine built-in graphics/startup patches and an empty `external_applied` list. It does not show the three requested cheats entering the patch stream.

## Required implementation work

- Inspect the ARM64/AOT implementation behind `guest_cpu_hook` and verify whether its hook callback path is supported by the active Bionic AOT runtime.
- Obtain and inspect the user's exact CUSA01715 01.02 EBOOT bytes locally. The hash above is a useful identity check, not a substitute for instruction/signature validation.
- Derive and validate separate CUSA01715 hook sites, displaced instruction lengths, register semantics, and player-state offsets for health, magic, and orbs.
- Implement the three effects through the translated-code hook API (or a correct AOT-specific patch-variant mechanism), with exact signature checks and safe fallback when any hook is unsupported.
- Add startup diagnostics showing each cheat as ready/unavailable and why.
- Build the Android APK and run static/build tests. Real in-game validation still requires testing on the target phone.

## Safety constraints

- Never reuse CUSA01623 addresses or signatures for CUSA01715 without byte-level proof.
- Never install a partial multi-site cheat: validate every site for a cheat before enabling that cheat.
- Do not modify the existing working install or the user's original branch.
- Do not claim a cheat works until it has been tested in-game.
