<p align="center"><img src="docs/mark.svg" width="50" alt=""></p>
<h1 align="center">Rawfold</h1>
<p align="center"><strong>Lossless camera RAW archives with full-size previews.</strong></p>
<p align="center"><strong><a href="https://github.com/sdy623/Rawfold/releases/tag/v0.1.0">Download v0.1.0</a></strong> · Build 19 &nbsp; / &nbsp; Windows x64 &nbsp; / &nbsp; <a href="LICENSE">GPL v3</a></p>
<p align="center"><a href="README.zh-CN.md">简体中文</a> &nbsp; · &nbsp; <a href="#quick-start">Quick start</a> &nbsp; · &nbsp; <a href="#exif-preview">EXIF preview</a> &nbsp; · &nbsp; <a href="#benchmarks">Benchmarks</a> &nbsp; · &nbsp; <a href="#mathematical-proofs-and-native-library">Proofs &amp; library</a> &nbsp; · &nbsp; <a href="docs/BUILD.md">Build</a> &nbsp; · &nbsp; <a href="FORMAT-LAB.md">Format</a></p>

<p align="center"><img src="docs/rawfold-start-19-en.png" width="49%" alt="Add a folder or drop a memory card into Rawfold"> <img src="docs/rawfold-queue-19-en.png" width="49%" alt="Choose Standard or Maximum lossless compression"></p>

Rawfold turns each RAW and its matching XMP sidecars into **one self-contained file**. Browse the full camera preview directly in digiKam as JPEG or HEIC. When you need to edit the photo, restore the original RAW and sidecars with Rawfold. No catalog, external dictionary or cloud service is required.

Before saving, Rawfold restores each archive in a separate process, compares the RAW byte for byte and checks SHA-256, supported Windows file metadata and the sidecars.

**Build 19 keeps your selection when you switch tasks.** If a batch stops or an XMP changes, you can [resume or retry just the unfinished files](#finishing-a-batch). The archive format and compression engines are unchanged from Build 18. No conversion is needed.

> **Treat archives as read-only.** A photo editor, metadata writer or sharing site can discard the recovery data while leaving a perfectly viewable picture. Keep a separate backup and a working decoder. Never use the preview alone as proof of recovery.

## Quick start

Choose one **Windows x64** download. All three packages include **English and Simplified Chinese**. Open **••• → Language / 语言 → English** to switch. The app follows the Windows display language on first launch: Chinese uses Simplified Chinese; all other languages use English. Your choice is saved. With a batch or report open, the change takes effect next launch.

| Download | Size | How to run |
|---|---:|---|
| [Standalone EXE](https://github.com/sdy623/Rawfold/releases/download/v0.1.0/Rawfold-0.1.0-build19-Windows-x64-Standalone.exe) | 93.8 MiB | Run without installing. The app unpacks to a temporary folder at startup. |
| [Setup MSI](https://github.com/sdy623/Rawfold/releases/download/v0.1.0/Rawfold-0.1.0-build19-Windows-x64-Setup.msi) | 79.5 MiB | Install for the current user, then open **Rawfold** from Start. |
| [Portable ZIP](https://github.com/sdy623/Rawfold/releases/download/v0.1.0/Rawfold-0.1.0-build19-Windows-x64-Portable.zip) | 89.7 MiB | Extract the entire folder and run **Rawfold.exe**. Includes the CLI and offline benchmarks. |

This experimental build is unsigned. [SHA-256 checksums](https://github.com/sdy623/Rawfold/releases/download/v0.1.0/SHA256SUMS.txt) · [Release notes](https://github.com/sdy623/Rawfold/releases/tag/v0.1.0) · [Build from source](docs/BUILD.md)

1. Select **Archive**. Drop a folder or click **Add folder**. Check the RAW and XMP counts.
2. Pick a separate destination under **Save to**. Choose **Maximum** for size or **Standard** for speed. Both are lossless.
3. Click **Archive N**. Review any skipped files. Use **Verify** to check an archive or **Restore** to restore into an empty folder.

Originals stay in place by default. An optional move to the Windows Recycle Bin requires a fully verified batch and a second confirmation. It targets RAW files only, never XMPs. [Desktop guide](lab/STUDIO.md) · [About (Build 19)](docs/rawfold-about-19-en.png)

### Finishing a batch

The progress bar counts processed files. **Verified** counts successful recoveries. **Stop after file** finishes the current photo and keeps the archives already saved. Choose **Continue** to select only the remaining files, then confirm the destination and start.

<p align="center"><img src="docs/rawfold-progress-19-en.png" width="49%" alt="Archiving the second photo with one verified"> <img src="docs/rawfold-complete-19-en.png" width="49%" alt="Three verified archives and space saved"></p>

<details>
<summary>What happens if one photo fails?</summary>

In a separate run, the third photo’s XMP changed after it was queued. Rawfold kept the two verified archives and named the affected file. Finish saving your edits, choose **Retry**, review the selection and choose a destination. No write starts until you click **Archive**. A file with the same name is skipped, never replaced.

<p align="center"><img src="docs/rawfold-failure-19-en.png" width="49%" alt="An XMP changed after queuing; two of three archives verified"> <img src="docs/rawfold-retry-19-en.png" width="49%" alt="Only the unfinished file is selected for retry"></p>

</details>

The screenshots use [three public Nikon samples](benchmarks/08/inputs.csv) and a test XMP. The displayed 34.37% is specific to that batch. See [benchmarks](#benchmarks) for measured camera results and [Build 19 checks](benchmarks/19/windows-release-build19.log) for package and recovery tests.

### EXIF preview

Double-click a file in **Details**. The camera, lens, focal length, aperture, shutter speed and ISO appear below the histogram. The time under the image is the camera's capture time, not the file creation time.

![Build 19 reading Nikon D750 shooting data directly from a Rawfold archive: 35 mm, f/1.8, 1/30 s, ISO 100](docs/rawfold-exif-19-en.png)

This [Nikon D750 sample](benchmarks/08/inputs.csv) opens from the archive alone. No original or re-encoding is needed. A lens may be identified only by its optical specifications. Missing values appear as **—**. [See the EXIF checks](benchmarks/16/preview-exif.md).

### Command line

From the extracted portable folder, using a **copy** of your own photo and fresh output names:

```powershell
$rawfold = '.\bin\cr2c-lab.exe'
& $rawfold archive .\DSC_0421.NEF .\DSC_0421.NEF.RAWARC.JPG
& $rawfold verify .\DSC_0421.NEF.RAWARC.JPG
& $rawfold unpack .\DSC_0421.NEF.RAWARC.JPG .\restored.NEF
```

Check each exit code before continuing. Use `archive` or `archive-balanced`, not the legacy `pack` research commands, for sidecars and Windows file information. For a CR3, omit the destination to let Rawfold select `.RAWARC.JPG` or `.RAWARC.HEIC` next to the input, e.g. `& $rawfold archive .\IMG_0421.CR3`.

## Benchmarks

### Canon CR3 · Build 18

Build 19 uses the same engines. Keep Build 18 or later to restore these dedicated CR3 archives; Build 17 can display a JPEG preview but cannot restore the new packets.

| Maximum | Archived / tried | Input bytes | Archive bytes | Saved |
|---|---:|---:|---:|---:|
| EOS R series · RAW | 14 / 14 | 458,123,526 | 411,372,694 | 10.20% |
| EOS R series · C-RAW | 11 / 11 | 183,839,365 | 165,542,574 | 9.95% |
| EOS 90D · both modes | 2 / 2 | 54,904,253 | 49,767,106 | 9.36% |
| **All CR3** | **27 / 27** | **696,867,144** | **626,682,374** | **10.07%** |

![Full archive savings for 15 Canon models, RAW and C-RAW](docs/cr3-18.svg)

On the same 23 CR3s with JPEG previews, generic storage saved 0.85%. Build 18 uses the JPEG to guide prediction and saves 10.47%. The total also includes four R5 Mark II and R8 HDR files. Rawfold wraps their 10-bit HEVC tiles in HEIC without transcoding. digiKam opened all four at full size. Windows HEIF/HEVC support is needed for desktop display, not archiving, verification or recovery.

All 81 candidate restores passed in three paired rounds. A separate release check decoded all 27 with the portable engine. No RAW was converted to C-RAW. The 20% target was not reached. [Speed, memory and results](benchmarks/18/BENCHMARK.md) · [Release checks by file](benchmarks/18/parts.csv) · [Reproduce](benchmarks/cr3-jpeg/README.md#reproduce)

### Other formats · historical results

[Seven additional DSLRs](benchmarks/10/BENCHMARK.md) saved 17.18% on CR2 (246,352,837 → 204,031,978 bytes). The CR3 rows in that older study used generic storage; do not add them to the results above.

If you shoot compressed RAW, compare the first four rows. All sizes count the **complete** archive, including preview and recovery records. Savings use total bytes, not an average of percentages.

| High preset | Files | Input bytes | Archive bytes | Saved |
|---|---:|---:|---:|---:|
| Canon EOS 5D Mark III · CR2 | 10 | 307,496,437 | 242,609,688 | **21.10%** |
| Sony · ARW | 6 | 159,271,168 | 124,292,888 | **21.96%** |
| Nikon · NEF | 7 | 232,200,622 | 180,823,395 | **22.13%** |
| Fujifilm · RAF | 6 | 165,610,240 | 152,773,693 | 7.75% |
| **In-camera compressed** | **29** | **864,578,467** | **700,499,664** | **18.98%** |
| Uncompressed ARW / NEF / RAF | 18 | 990,336,384 | 459,542,255 | 53.60% |
| **All files** | **47** | **1,854,914,851** | **1,160,041,919** | **37.46%** |

![Savings by camera format and original compression](docs/savings-10.svg)

These are two historical three-round studies: [10 Canon files](benchmarks/08/regression/summary.csv) and [37 files from three other brands](benchmarks/08/BENCHMARK.md). They used different encoder revisions, with each source counted once and no XMP fixtures in the size comparison. The 37-file study recorded 333 byte-exact restores and 666 matching digiKam preview checks. These are sample results, not a 20% guarantee.

## What comes back?

| Item | Behavior |
|---|---|
| RAW | The complete original file, including its original encoded stream and metadata. No conversion to DNG. |
| Preview | Full camera preview, not necessarily sensor resolution. CR2 uses `.CR2C.JPG`; other RAWs use `.RAWARC.JPG` or, for supported HDR CR3s, `.RAWARC.HEIC`. |
| Sidecars | Both `DSC_0421.xmp` and `DSC_0421.NEF.xmp` can travel with one NEF. A renamed restore uses the new base name. |
| Windows | Creation and last-write times plus supported attributes. Last access is a snapshot. No ACLs, alternate streams, ownership or folder metadata. |
| Limits | 96 MiB each for the RAW and final archive; 16 MiB per XMP. Requires a supported embedded preview. |

Dedicated paths cover selected Canon CR2, 14-bit Canon CR3, 14-bit Sony ARW, Nikon NEF and Fujifilm X-Trans RAF layouts. Other inputs may use a generic wrapper, grow in size or be refused. **Test your camera's exact recording mode before a large batch.**

## Mathematical proofs and native library

[Rawfold-Proof](https://github.com/sdy623/Rawfold-Proof) · [Paper (PDF)](https://github.com/sdy623/Rawfold-Proof/blob/main/paper/rawfold-proof.pdf) · [中文论文](https://github.com/sdy623/Rawfold-Proof/blob/main/paper/rawfold-proof-zh.pdf) · [Lean 4 sources](https://github.com/sdy623/Rawfold-Proof/tree/main/Rawfold)

Recovering the same pixels is not enough. Two scans can differ only in their padding bits. The [scan theorem](https://github.com/sdy623/Rawfold-Proof/blob/main/Rawfold/Repack.lean#L189) proves byte-exact recovery for every input accepted by the modeled 5D III scan transcoder. The library also proves inverses for byte rANS, framed C-RAW coefficient streams and JPEG-guided Bayer corrections. [Scope and assumptions](https://github.com/sdy623/Rawfold-Proof/blob/main/CORRESPONDENCE.md) matter: these are not proofs of the entire executable or every camera format. Rawfold still restores and compares each file before saving.

**For viewer developers:** [librawfold](https://github.com/sdy623/Rawfold-Proof/tree/main/librawfold) offers a C API for archive, restore and preview without Qt or the desktop application. For read-only recognition, [inspect the last 124 bytes](https://github.com/sdy623/Rawfold-Proof/blob/main/librawfold/VIEWERS.md) without linking a codec. A footer match is a hint, not verification.

## Report a poor result

Choose **••• → Compression feedback…** to [save a local Markdown summary](docs/rawfold-feedback-19-en.png). It groups sizes by format and codec without filenames, paths, photos or digests. The full verification JSON is private. [Report guidelines](CONTRIBUTING.md) · [Optional Codex skill](skills/rawfold-report/SKILL.md)

## License

Original Rawfold / CR2C code and the report skill: [GNU GPL v3 only](LICENSE) (`GPL-3.0-only`), without warranty. [FLZ](flz/LICENSE), [JPEG XL](third_party/jxl/LICENSE), [zlib](third_party/zlib-1.3.1/LICENSE), fonts and [runtime components](lab/licenses/) retain their own licenses.
