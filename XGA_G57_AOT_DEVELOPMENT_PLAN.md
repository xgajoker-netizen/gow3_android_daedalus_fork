# XGA Daedalus 3.0.0 — Mali-G57 AOT development

## Target
- Device: Infinix X6853, MediaTek Helio G99, Mali-G57 MC2 (Job Manager generation).
- Android: 16 / API 36.
- Base: official Daedalus 3.0.0 Bionic AOT source, commit `ab63209f53442e7e7f025fd09d06198e0c46e102`.
- Existing XGA PanVK G57 driver work remains a separate backup and is not modified by this branch.
- Game build recorded in the prior investigation: CUSA01715, APP_VER 01.02. EBOOT SHA-256: `6e72330e9092e5164049b865e5568f2d450904001a73fe0a2f4b39194c195b3c`.
- Requested cheats: infinite health, infinite magic, infinite red orbs.

## Verified source blockers

### Mali-G57
1. `GpuDriverManager.supportedCsfMali()` accepts Mali G610/G615/G620/G710/G715/G720/G725/G730 only.
2. The source explicitly rejects older Job Manager GPUs including G52/G57/G76/G77/G78 from the PanVK CSF path.
3. `maliCandidate()` requires Android 15+, `/dev/mali0`, no KGSL, and a supported CSF renderer.
4. `RuntimeInstaller.ensure()` chooses `runtime.mali` only when `GpuDriverManager.useMaliRuntime()` returns true. G57 therefore currently selects the non-Mali runtime even if a custom PanVK driver is imported.
5. `release_mali/run-bionic.sh` applies a CSF-oriented PanVK safe profile. It must not be blindly enabled on the G57 Job Manager driver.
6. The user's XGA PanVK JM driver was observed working with Daedalus 2.1.6 on the same phone, but this is not proof that the 3.0.0 Bionic renderer/runtime path is compatible.

### Cheats
1. The official source has a FEX/JIT cheat-hook path using `guest_cpu_hook()`, but `probe.c` only calls it when `BB_AOT` is absent.
2. The AOT launch sets `BB_AOT` to `libgow3aot.so`, so the existing FEX hook installer is deliberately skipped during AOT execution.
3. The x86-64 native installer writes x86 E9 trampolines and is not valid for Android ARM64 AOT code.
4. `src/cheat_hook.h` contains fixed CUSA01623 01.02 hook data. Those offsets/signatures must not be reused for CUSA01715 without independent byte-level validation.
5. Existing tests exercise the x86/FEX trampoline logic, not a native ARM64 AOT patch path.
6. GoldHEN's `CUSA01715_01.02.json` confirms the requested health, magic, and red-orb patch sites and original instruction bytes for the user's game revision. The runtime still uses unique multi-instruction signature scans and exact original-byte checks before installing any FEX hook; offsets alone are never trusted. Reference: https://github.com/GoldHEN/GoldHEN_Cheat_Repository/blob/main/json/CUSA01715_01.02.json
6. No cheat is considered working until the exact CUSA01715 executable has validated hook sites and in-game behavior.

## Development plan

### Selected architecture for G57
The first implementation will use the official 3.0.0 Bionic source with its existing FEX/JIT CPU backend on Mali-G57, rather than forcing the CSF-only AOT Mali runtime. This is a deliberate compatibility choice:
- The generic Bionic runtime builds and ships FEXCore.
- The source already has a translated-code hook dispatcher (`guest_cpu_hook`) and a FEX cheat installer.
- `probe.c` activates that installer only when `BB_AOT` is unset.
- The G57 launcher will select FEX/JIT and keep the imported Job Manager PanVK driver; other GPU families retain their current AOT path.
- This avoids pretending that x86 cheat trampolines can run as ARM64 AOT code. It may be slower than AOT, so performance must be measured rather than assumed.

An AOT-native cheat implementation remains a possible later optimization, but is not a prerequisite for the G57 release candidate.

### Stage A — Runtime and device-path audit
- Trace how `runtime.mali`, `release_mali/run-bionic.sh`, imported driver selection, and the Bionic GPU backend interact.
- Add a distinct experimental Job Manager/Mali-G57 path; do not broaden the CSF whitelist or route G57 into a CSF-only driver.
- Keep the current system Vulkan and original PanVK driver fallback paths intact.
- Gate the experimental profile on a detected Mali-G57 renderer and an explicitly selected/imported PanVK Job Manager driver.

### Stage B — G57 FEX cheat integration
- Inspect the AOT compiler's emitted code/report format and runtime entry points.
- Design an ARM64 AOT-safe hook/patch mechanism with exact source-to-output mapping; do not transplant x86 trampolines into ARM64 code.
- Validate each cheat's CUSA01715 signatures, all required sites, instruction boundaries, register/liveness assumptions, and rollback behavior.
- Fail closed: if a signature or mapping is missing/ambiguous, leave that cheat disabled and report why.
- Add startup status and host-side tests for enabled/disabled paths, code integrity, and unsupported signatures.

### Stage C — Build and release checks
- Run existing unit tests, add targeted tests for new logic, compile native runtime and Android launcher, and build an unsigned/signed debug artifact as the pipeline allows.
- Validate APK ABI, manifest, runtime assets, driver packaging, and checksums.
- Do not label the APK final until the build and static checks pass.
- The user prefers to install only the final candidate. Consequently, real GPU rendering, stability, and in-game cheat validation remain an explicit final-device validation gate; do not claim these are proven by CI.

## Release criteria
- APK installs and starts on the target Android 16 / ARM64 device.
- Mali-G57 is routed to the Job Manager profile only with the verified compatible driver; no CSF assumptions are applied.
- Game reaches gameplay without renderer regressions, crashes, or device-loss loops.
- Infinite health, magic, and orbs each report verified/ready only for the matching CUSA01715 01.02 EBOOT and behave correctly in-game.
- Unsupported game revisions safely disable affected cheats.
- Existing working branches and the original PanVK RC11 backup remain untouched.
