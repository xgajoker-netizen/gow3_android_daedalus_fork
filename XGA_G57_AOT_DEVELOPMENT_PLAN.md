# XGA Daedalus 3.0.0 — Mali-G57 FEX/JIT development

## Target
- Device: Infinix X6853, MediaTek Helio G99 / MT6789, Mali-G57 MC2 (Job Manager generation).
- Android: 16 / API 36.
- Base: official Daedalus 3.0.0 Bionic source, commit `ab63209f53442e7e7f025fd09d06198e0c46e102`.
- G57 execution path: dedicated FEX/JIT runtime; the release APK is intentionally G57-only and does not package other GPU-family runtimes.
- Existing XGA PanVK G57 driver work remains a separate backup and is not modified by this branch.
- Game build recorded in the prior investigation: CUSA01715, APP_VER 01.02. EBOOT SHA-256: `6e72330e9092e5164049b865e5568f2d450904001a73fe0a2f4b39194c195b3c`.
- Requested cheats: infinite health, infinite magic, infinite red orbs.

## Verified source blockers

### Mali-G57
1. The official source's Mali runtime selection is designed for supported Mali CSF GPUs; Mali-G57 is an older Job Manager generation and must not be routed into that CSF-only path.
2. The G57 launcher now has a separate `runtime.g57` selection and validates that its manifest identifies `cpu_backend=fex-jit`.
3. G57 detection uses the Mali-G57 renderer string and an MT6789 hardware fallback for firmware that does not expose the renderer early.
4. Built-in PanVK packages target Mali CSF. G57 must use a compatible imported Job Manager PanVK driver under Custom; incompatible built-in selections are rejected with an explanation.
5. The user's XGA PanVK JM driver was observed working with Daedalus 2.1.6 on the same phone, but that alone does not prove the 3.0.0 renderer is compatible.

### Cheats
1. The official source has a FEX/JIT cheat-hook path using `guest_cpu_hook()`; `probe.c` calls it only when `BB_AOT` is absent.
2. The AOT launcher sets `BB_AOT`, so the existing FEX hook installer is skipped during AOT execution. The x86-64 native installer writes x86 trampolines and is not valid for Android ARM64 AOT code.
3. The existing cheat hook table contains reference offsets from CUSA01623 01.02, but the runtime uses unique multi-instruction signature scans and exact original-byte checks rather than trusting offsets.
4. GoldHEN's `CUSA01715_01.02.json` confirms the original instruction bytes and patch sites for the requested health, magic, and red-orb cheats. The matching original bytes are present in the hook table; full signatures must still match uniquely at runtime.
5. No cheat is considered working until the exact CUSA01715 executable reports its hook as READY and the effect is verified in-game.
6. Unsupported or ambiguous signatures must fail closed; no partial or guessed patch is allowed.

Reference: https://github.com/GoldHEN/GoldHEN_Cheat_Repository/blob/main/json/CUSA01715_01.02.json

## Selected architecture for G57

The G57 path uses the official 3.0.0 Bionic source with its existing FEX/JIT CPU backend instead of forcing the CSF-only Mali AOT runtime:
- The generic Bionic runtime builds and ships FEXCore.
- The source already has a translated-code hook dispatcher (`guest_cpu_hook`) and a FEX cheat installer.
- The G57 launcher selects the dedicated `runtime.g57` payload and sets `GOW3_CPU_BACKEND=fex`.
- The G57 preparation step skips AOT cache compilation; the game launch still performs the normal boot-image/patch preparation required by FEX.
- The FEX runner leaves `BB_AOT` unset, and the G57 launcher explicitly sets `GOW3_UB2_VRS=0`, `GOW3_UB2_SHADER_EXACT=0`, and `GOW3_UB2_SHADER_REFINED=0`, and `GOW3_UB2_MATRIX=0`. This disables the AOT-only UB2 shader rewrites and 2x2 VRS path. It is a plausible mitigation for the orange/square artifacts previously seen on Mali-G57, but it is not a proven graphics fix until device testing.
- The dedicated G57 APK does not support other GPU families; this avoids shipping an incompatible CSF runtime and reduces package size.
- Optional Bloodframe frame generation is omitted from the G57 runtime; the launcher hides its menu and the runtime does not attempt to load the absent library.

An ARM64 AOT-native cheat implementation may be explored later, but it is not required for this G57 release candidate.

## Development stages

### Stage A — Runtime and device path
- Keep the CSF whitelist unchanged; do not pretend G57 is CSF.
- Select `runtime.g57` only for a detected Mali-G57 / MT6789 device.
- Validate the FEX/JIT runtime manifest and payload integrity before installation.
- Preserve custom Job Manager PanVK driver import and reject incompatible built-in CSF PanVK selections.
- Skip the AOT cache preparation stage on G57.

### Stage B — FEX cheat integration
- Keep the FEX hook installer reachable only when `BB_AOT` is absent.
- Validate CUSA01715 01.02 health, magic, and red-orb signatures and original bytes.
- Check hook capacity, instruction boundaries, trampoline generation, and FEX code-cache invalidation.
- Report each requested hook as READY or unavailable; if any signature is missing or ambiguous, do not install that hook.
- Keep cheat controls limited to the verified health, magic, and red-orb options.

### Stage C — Build and release checks
- Run targeted FEX, cheat, runtime-installer, launcher, and package tests.
- Compile the FEX/JIT native runtime and Android launcher; omit the optional Bloodframe build and built-in CSF PanVK download; build and sign the G57-only APK.
- Validate APK ABI, manifest, runtime assets, FEX backend identity, presenter consistency, release notices, and checksums.
- Do not label the APK final until the build and static checks pass.
- The user prefers to install only the final candidate. Real GPU rendering, stability, and in-game cheat behavior remain an explicit final-device validation gate; CI cannot prove those.

## Release criteria
- APK installs and starts on the target Android 16 / ARM64 device.
- Mali-G57 is routed to the FEX/JIT runtime, not the CSF-only Mali AOT runtime.
- A compatible imported Job Manager PanVK driver can be selected and loaded.
- Game reaches gameplay without renderer regressions, crashes, or device-loss loops.
- Infinite health, magic, and red orbs each report verified/READY only for the matching CUSA01715 01.02 executable and behave correctly in-game.
- Unsupported game revisions safely disable affected cheats.
- Existing working branches and the original XGA PanVK RC11 backup remain untouched.
