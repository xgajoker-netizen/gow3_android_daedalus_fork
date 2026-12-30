import pathlib
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class MaliG57FexCheatPathTest(unittest.TestCase):
    def read(self, relative):
        return (ROOT / relative).read_text(encoding="utf-8")

    def test_runner_has_separate_fex_and_aot_paths(self):
        runner = self.read("tools/android/bionic/run-bionic.sh")
        self.assertIn('cpu_backend=${GOW3_CPU_BACKEND:-aot}', runner)
        self.assertIn('if [ "$cpu_backend" = fex ]; then', runner)
        fex_start = runner.index('if [ "$cpu_backend" = fex ]; then')
        fex_end = runner.index('\nelse\n', fex_start)
        fex = runner[fex_start:fex_end]
        self.assertIn('unset BB_AOT BB_AOT_MISS_LOG', fex)
        self.assertIn('unset GOW3_LSFG_LIB GOW3_LSFG_DLL', runner)
        self.assertIn('set -- "$out/boot-linked.bin" --patches "$out/patches.bin"', fex)
        self.assertIn('AOT compilation skipped', fex)
        self.assertIn('export BB_AOT="$aot/libgow3aot.so"', runner)

    def test_g57_is_detected_as_job_manager_and_selects_fex(self):
        manager = self.read(
            "android-launcher/app/src/main/java/ro/cobrabm/fexdroid/GpuDriverManager.java"
        )
        activity = self.read(
            "android-launcher/app/src/main/java/ro/cobrabm/fexdroid/GameActivity.java"
        )
        preparation = self.read(
            "android-launcher/app/src/main/java/ro/cobrabm/fexdroid/Arm64Preparation.java"
        )
        self.assertIn("isG57JobManager()", manager)
        self.assertIn('Mali[- ]G57', manager)
        self.assertIn('hardware.contains("mt6789")', manager)
        self.assertIn("Built-in PanVK packages target Mali CSF", manager)
        self.assertIn('if (GpuDriverManager.isG57JobManager())', activity)
        self.assertIn('env.put("GOW3_CPU_BACKEND","fex")', activity)
        self.assertIn('env.put("GOW3_G57_ONLY","1")', activity)
        self.assertIn('env.put("GOW3_UB2_VRS","0")', activity)
        self.assertIn('env.put("GOW3_UB2_SHADER_EXACT","0")', activity)
        self.assertIn('env.put("GOW3_UB2_SHADER_REFINED","0")', activity)
        self.assertIn('env.put("GOW3_UB2_MATRIX","0")', activity)
        self.assertIn("progress.accept(100);", preparation)
        self.assertIn("return 0;", preparation)

    def test_fex_g57_disables_aot_only_shader_rewrites_and_vrs(self):
        runner = self.read("tools/android/bionic/run-bionic.sh")
        shader = self.read("gpu/shadps4/video_core/renderer_vulkan/vk_shader_util.cpp")
        instance = self.read("gpu/shadps4/video_core/renderer_vulkan/vk_instance.cpp")
        self.assertIn("unset BB_AOT BB_AOT_MISS_LOG", runner)
        self.assertIn('return std::getenv("BB_AOT") &&', shader)
        self.assertIn('const bool vrs_requested = std::getenv("BB_AOT") &&', instance)

    def test_fex_cheat_installer_is_reached_only_without_aot(self):
        probe = self.read("src/probe.c")
        self.assertIn("install_cheats_fex(app0, segments, ns, size)", probe)
        self.assertIn('if (gpu_enabled && !getenv("BB_AOT"))', probe)
        fex_cpu = self.read("cpu/guest_cpu_fex.cpp")
        self.assertIn("int guest_cpu_hook(", fex_cpu)
        self.assertIn("hooks[i].hook(&regs)", fex_cpu)

    def test_requested_cheat_flags_are_wired_to_launcher(self):
        settings = self.read(
            "android-launcher/app/src/main/java/ro/cobrabm/fexdroid/SettingsDialog.java"
        )
        activity = self.read(
            "android-launcher/app/src/main/java/ro/cobrabm/fexdroid/GameActivity.java"
        )
        for key in ("cheat_health", "cheat_magic", "cheat_orbs"):
            self.assertIn(key, settings)
            self.assertIn(key, activity)
        self.assertIn("showCheats()", settings)
        self.assertIn("showCheats()", activity)

    def test_launcher_selects_a_dedicated_fex_runtime_asset(self):
        installer = self.read(
            "android-launcher/app/src/main/java/ro/cobrabm/fexdroid/RuntimeInstaller.java"
        )
        stage = self.read("tools/android/bionic/stage_dual_release.py")
        validator = self.read("tools/android/bionic/validate_apk.py")
        package = self.read("tools/android/bionic/package_runtime.py")
        build_apk = self.read("tools/android/bionic/build_apk.sh")
        bionic_workflow = self.read(".github/workflows/bionic-apk.yml")
        self.assertIn('g57 ? "runtime.g57"', installer)
        self.assertIn("'cpu_backend':'fex-jit'", package)
        self.assertIn("fex-jit", installer)
        self.assertIn("assets/'runtime.g57.payload'", stage)
        self.assertIn("fex_runtime(g57)", stage)
        self.assertIn("fex-jit", stage)
        self.assertIn("--g57-runtime", validator)
        self.assertIn("FEX Cheats:", stage)
        self.assertIn("FEX Cheats:", validator)
        self.assertIn("def stage_g57_only", stage)
        self.assertIn("def verify_g57_only", stage)
        self.assertIn("verify-g57-only", stage)
        self.assertIn("--g57-only", validator)
        self.assertIn("require_bloodframe=False", stage)
        self.assertIn("require_bloodframe=False", validator)
        self.assertIn("GOW3_G57_ONLY", package)
        self.assertIn("GOW3_G57_ONLY", build_apk)
        self.assertIn("if: github.ref != 'refs/heads/xga-g57-daedalus-3.0.0-aot-dev'", bionic_workflow)
        self.assertIn("!GpuDriverManager.isG57JobManager()", self.read("android-launcher/app/src/main/java/ro/cobrabm/fexdroid/GameActivity.java"))

    def test_runner_shell_syntax(self):
        runner = ROOT / "tools/android/bionic/run-bionic.sh"
        subprocess.run(["bash", "-n", str(runner)], check=True)


if __name__ == "__main__":
    unittest.main()
