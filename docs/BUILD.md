# Building Rawfold

[English README](../README.md) · [简体中文](#中文) · [Format and compatibility](../FORMAT-LAB.md) · [Build 18 package checks](../benchmarks/18/windows-010-build18.log)

Target: **Windows x64**, CPython 3.12, Zig 0.13.0, PySide6 Essentials 6.12.1. Run PowerShell from the project root. The desktop app and the CLI share the same C++20 engine.

## Canon CR3

Use the same `cr3jpeg` stage for all three engines. Do not reuse a Build 17 binary. Let the CLI choose the suffix: JPEG-bearing CR3s produce `.RAWARC.JPG`; supported HDR files produce `.RAWARC.HEIC`. Only display in Studio needs Windows HEIF/HEVC support. See the [paired protocol](../benchmarks/cr3-jpeg/README.md#reproduce) for live tests.

三个核心均使用下文的 `cr3jpeg` 目录，不要混入旧版程序。建议让命令行自动选择归档后缀。HDR 机内预览由系统组件显示，归档、校验和还原不依赖这些组件。

## Offline checks

These commands need only Python 3.12. They read the checked-in measurements and test the report converter and [preview metadata reader](../benchmarks/16/preview-exif.md). They do **not** download photos or run a new benchmark.

```powershell
python -B tools/feedback_test.py
python -B tools/photo_exif_test.py
python -B tools/cr3_audit.py
python -B tools/cr3_jpeg_audit.py
python -B tools/audit_studio08.py
python -B tools/canon10.py audit --out benchmarks/10
python -B tools/release_benchmark.py --step audit --out benchmarks/10/regression
python -B tools/benchmark_figures.py
```

See [Canon reproduction steps](../benchmarks/10/BENCHMARK.md#reproduce) for new measurements. Historical IDs in the reports identify earlier, pre-import experiments; this public source snapshot does not contain those commits. Use fresh outputs under `runs/`. New camera runs additionally use ExifTool, rawpy and Pillow; the preview probe is specific to digiKam 9.2 x64 MSVC with Qt 6.11. Check [the probe](../tools/digikam92.py) before testing another version. An audit is not a substitute for a live restore or a digiKam test.

## Prepare Windows inputs

Git contains source, headers, import libraries, licenses, UI fonts and measurement tables. It does **not** contain runtime DLLs, camera files, an installed Python environment or a prebuilt app. Choose one route:

- **Windows source kit:** if your source ZIP includes `lab/example/RPU771.CR2C.JPG` and the 11 DLLs, run `python tools/windows_inputs.py` to verify them.
- **Portable build:** extract the ZIP beside your checkout. Run `python tools/windows_inputs.py --from-bin '..\Rawfold-Portable\Rawfold\bin'`, adjusting the path to the actual folder containing `cr2c-lab.exe`. Only the 11 DLLs and one CC0 demonstration archive are imported. No EXE is copied.
- **From upstream libraries:** obtain the six pinned [MSYS2 UCRT64 packages](../lab/licenses/build-packages.txt) from the listed repository and verify their package digests. Extract their `ucrt64/bin` files into a common directory. Run `python tools/windows_inputs.py --runtime-only --from-bin 'X:\stage\ucrt64\bin'` with the actual directory. This builds a working engine and desktop without the optional demo. The archived demo is required for the full test and release packaging.

All imported inputs must match [windows-inputs.sha256](../windows-inputs.sha256). Existing files are checked, never replaced. Do not substitute a same-named DLL or a different photo. Verify dependencies before running executables.

## Compile and run

Use an empty build stage. Stop on any error.

```powershell
python -m venv lab\.venv
if ($LASTEXITCODE) { throw 'Cannot create environment' }
$py = '.\lab\.venv\Scripts\python.exe'
& $py -m pip install -r requirements-build.txt
if ($LASTEXITCODE) { throw 'Cannot install build dependencies' }
$env:ZIG = (Resolve-Path '.\lab\.venv\Lib\site-packages\ziglang\zig.exe').Path
& $py tools/build.py --stage cr3jpeg --simd portable
if ($LASTEXITCODE) { throw 'Compilation failed' }
& $py lab/studio.py
```

The CLI is `build/cr3jpeg/windows/cr2c-lab.exe`. `cr3jpeg` is an internal engine stage, **not** the app version. The app uses the portable engine to detect CPU support. Do not run a specialized executable directly on an incompatible CPU.

With the demo present, close the app and run:

```powershell
& $py tools/check.py --exe build/cr3jpeg/windows/cr2c-lab.exe --mode full
if ($LASTEXITCODE) { throw 'Round trip failed' }
& $py lab/studio.py --self-test
if ($LASTEXITCODE) { throw 'Desktop self-test failed' }
```

The first test exercises the historical CR2 mode 7 decoder and a fresh compression round trip. The second compares the preview EXIF of the legacy archive, original and newly generated archive, exercises the current archive workflow, verifies output bytes, checks Windows file information and validates the local feedback projection.

## Windows packages

Build both accelerated variants, then freeze the folder and standalone app:

```powershell
foreach ($cpu in 'avx2','vnni') {
    & $py tools/build.py --stage cr3jpeg --simd $cpu
    if ($LASTEXITCODE) { throw "Compilation failed: $cpu" }
}
& $py tools/package.py Rawfold010b19Release --stage cr3jpeg --onefile
if ($LASTEXITCODE) { throw 'Freezing failed' }
```

The app folder is `build/Rawfold010b19Release/dist/Rawfold`. Keep it intact. To generate the MSI, ZIP, standalone EXE and SHA-256 list, extract [WiX 3.14.1](https://github.com/wixtoolset/wix3/releases/tag/wix3141rtm) `wix314-binaries.zip` into `build/wix314`. The tested toolset ZIP had SHA-256 `6ac824e1642d6f7277d0ed7ea09411a508f6116ba6fae0aa5f2c7daa2ff43d31`. Windows Installer must be available for ICE validation.

```powershell
& $py tools/windows_release.py build/Rawfold010b19Release --wix build/wix314
if ($LASTEXITCODE) { throw 'Packaging failed' }
```

Output: `build/Rawfold-0.1.0-build19-Windows-x64/`. Use a new stage and `--out build/<new-name>` for a repeat. [Release identity](../lab/app_version.py): product 0.1.0, file version 0.1.0.19, build 19 (local build; the published Build 18 links are unchanged). [Build 17 source](https://github.com/sdy623/Rawfold/tree/898d2e31df4ded5675146a8645799aa3a0267f6f) remains available. The MSI uses the same UpgradeCode and a new ProductCode. The published packages include the optional Nikon sample. To include it, copy `bin/example/RPU898.NEF.RAWARC.JPG` from a verified portable package into `build/cr3jpeg/example/` before packaging. The packager checks its digest and restores it for verification. Fresh builds may have different digests.

Run `python -B tools/language_test.py -v` with the desktop dependencies installed to check translations, preferences and queue protection. To test a particular launch language, set `$env:RAWFOLD_LANG='en'` or `'zh'` for that process. Unset it to use the saved choice or Windows display language.

## 中文

- 在 Windows x64 使用 Python 3.12 和 PowerShell。从工程根目录执行。只想核对已发表格和图表，可直接运行[离线检查](#offline-checks)，不需要原片或编译器。
- **源码包**若已包含 11 个运行库和随包样例，运行 `python tools/windows_inputs.py` 核验。**Git 克隆**不含这些文件。完整解压便携版，运行 `python tools/windows_inputs.py --from-bin '..\Rawfold-Portable\Rawfold\bin'`，替换为实际的 bin 目录。也可按[上游依赖清单](../lab/licenses/build-packages.txt)准备运行库，用 `--runtime-only` 构建不含示例的应用。
- 按[编译与运行](#compile-and-run)建立虚拟环境、装依赖、编译通用核心并启动桌面端。完整自测和打包需要 CC0 归档示例。再按[打包步骤](#windows-packages)构建加速版，生成三种发行包。
- 旧评测中的提交号来自初始导入前的开发历史，不是本仓库内的可检出版本。新评测另建目录，不要覆盖原表或替换缺失照片。

## Third-party material

The fixed [FLZ](../flz/LICENSE) sources are used under MIT. [JPEG XL headers and import libraries](../third_party/jxl/LICENSE) and [zlib](../third_party/zlib-1.3.1/LICENSE) are described in [third_party](../third_party/README.md). The app uses [Inter](../lab/licenses/Inter-OFL.txt) for the wordmark and a renamed [Noto Sans SC variable font](../lab/licenses/RawfoldSans-OFL.txt) for the interface. See [runtime notices](../lab/licenses/) and retain component licenses when redistributing. Use `tools/ui_font.py` only when intentionally rebuilding the UI typeface. Keep the full character map: paths, camera names and EXIF fields can contain characters that never appear in the translation catalog.
