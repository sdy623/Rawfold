<p align="center"><img src="docs/mark.svg" width="50" alt=""></p>
<h1 align="center">Rawfold</h1>
<p align="center"><strong>Lossless camera RAW archives you can browse like JPEGs.</strong></p>
<p align="center"><strong><a href="https://github.com/sdy623/Rawfold/releases/tag/v0.1.0">Download v0.1.0</a></strong> · Build 17 &nbsp; / &nbsp; Windows x64 &nbsp; / &nbsp; <a href="LICENSE">GPL v3</a></p>
<p align="center"><a href="README.zh-CN.md">简体中文</a> &nbsp; · &nbsp; <a href="#quick-start">Quick start</a> &nbsp; · &nbsp; <a href="#exif-preview">EXIF preview</a> &nbsp; · &nbsp; <a href="#benchmarks">Benchmarks</a> &nbsp; · &nbsp; <a href="docs/BUILD.md">Build</a> &nbsp; · &nbsp; <a href="FORMAT-LAB.md">Format</a></p>

<p align="center"><img src="docs/rawfold-start-17-en.png" width="49%" alt="Add a folder or drop a memory card into Rawfold"> <img src="docs/rawfold-queue-17-en.png" width="49%" alt="Choose Standard or Maximum lossless compression"></p>

Rawfold turns each RAW and its matching XMP sidecars into **one self-contained file**. Browse the camera's full embedded JPEG in digiKam. When you need to edit the photo, restore the original RAW and sidecars with Rawfold. No catalog, external dictionary or cloud service is required.

Before saving an archive, Rawfold restores it in a separate process, compares the RAW byte for byte, checks SHA-256 and verifies the sidecars. The queue above shows a [public Nikon D750 sample](benchmarks/08/inputs.csv). See the [benchmarks](#benchmarks) for measured savings.

> **Treat archives as read-only.** A JPEG editor, metadata writer or sharing site can discard the recovery data while leaving a perfectly viewable picture. Keep a separate backup and a working decoder. Never use the preview alone as proof of recovery.

## Quick start

Choose one **Windows x64** download. All three packages include **English and Simplified Chinese**. Open **••• → Language / 语言 → English** to switch. The app follows the Windows display language on first launch: Chinese uses Simplified Chinese; all other languages use English. Your choice is saved. With a batch or report open, the change takes effect next launch.

| Download | Size | How to run |
|---|---:|---|
| [Standalone EXE](https://github.com/sdy623/Rawfold/releases/download/v0.1.0/Rawfold-0.1.0-build17-Windows-x64-Standalone.exe) | 82.6 MiB | Run without installing. The app unpacks to a temporary folder at startup. |
| [Setup MSI](https://github.com/sdy623/Rawfold/releases/download/v0.1.0/Rawfold-0.1.0-build17-Windows-x64-Setup.msi) | 70.5 MiB | Install for the current user, then open **Rawfold** from Start. |
| [Portable ZIP](https://github.com/sdy623/Rawfold/releases/download/v0.1.0/Rawfold-0.1.0-build17-Windows-x64-Portable.zip) | 78.6 MiB | Extract the entire folder and run **Rawfold.exe**. Includes the CLI and offline benchmarks. |

This experimental build is unsigned. [SHA-256 checksums](https://github.com/sdy623/Rawfold/releases/download/v0.1.0/SHA256SUMS.txt) · [Release notes](https://github.com/sdy623/Rawfold/releases/tag/v0.1.0) · [Build from source](docs/BUILD.md)

1. Select **Archive**. Drop a folder or click **Add folder**. Check the RAW and XMP counts.
2. Pick a separate destination under **Save to**. Choose **Maximum** for size or **Standard** for speed. Both are lossless.
3. Click **Archive N**. Review any skipped files. Use **Verify** to check an archive or **Restore** to restore into an empty folder.

Originals stay in place by default. An optional move to the Windows Recycle Bin requires a fully verified batch and a second confirmation. It targets RAW files only, never XMPs. [Desktop guide](lab/STUDIO.md) · [About](docs/rawfold-about-17-en.png)

### EXIF preview

Double-click a file in **Details**. The camera, lens, focal length, aperture, shutter speed and ISO appear below the histogram. The time under the image is the camera's capture time, not the file creation time.

![Build 17 reading Nikon D750 shooting data directly from a Rawfold archive: 35 mm, f/1.8, 1/30 s, ISO 100](docs/rawfold-exif-17-en.png)

This [Nikon D750 sample](benchmarks/08/inputs.csv) opens from the archive alone. No original or re-encoding is needed. A lens may be identified only by its optical specifications. Missing values appear as **—**. [See the EXIF checks](benchmarks/16/preview-exif.md).

### Command line

From the extracted portable folder, using a **copy** of your own photo and fresh output names:

```powershell
$rawfold = '.\bin\cr2c-lab.exe'
& $rawfold archive .\DSC_0421.NEF .\DSC_0421.NEF.RAWARC.JPG
& $rawfold verify .\DSC_0421.NEF.RAWARC.JPG
& $rawfold unpack .\DSC_0421.NEF.RAWARC.JPG .\restored.NEF
```

Check each exit code before continuing. Use `archive` or `archive-balanced`, not the legacy `pack` research commands, for sidecars and Windows file information. The historical `cr2c-lab` name and archive extensions remain for compatibility.

## Benchmarks

### How much space can I save?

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

### Canon EOS R and other EOS models

| High preset | Archived / tried | Input bytes¹ | Archive bytes | Saved |
|---|---:|---:|---:|---:|
| Seven other DSLRs · CR2 | 7 / 7 | 246,352,837 | 204,031,978 | 17.18% |
| EOS R series · CR3 RAW | 12 / 14 | 374,899,668 | 372,859,201 | 0.54% |
| EOS R series · CR3 C-RAW | 9 / 11 | 141,704,531 | 139,189,315 | 1.78% |
| **EOS R series subtotal** | **21 / 25** | **516,604,199** | **512,048,516** | **0.88%** |
| EOS 90D · CR3, both modes | 2 / 2 | 54,904,253 | 54,582,906 | 0.59% |

![Savings by EOS model, with separate CR2 and CR3 scales](docs/canon-10.svg)

¹ **Build 17 and the table above use generic CR3 storage.** Four R5 Mark II and R8 files lacked a suitable embedded JPEG and were rejected. Bytes and percentages cover successful files only. These 34 additional files are not part of the 47 above. [Per-model data, throughput, memory and refusals](benchmarks/10/BENCHMARK.md) · [Check the figures offline](docs/BUILD.md#offline-checks)

### CR3 development preview · not in Build 17

High archived **27/27** EOS R series and 90D CR3s: **696,867,144 → 626,682,374 bytes (10.07% saved)**. On the same 23 JPEG-bearing files as the previous CRX experiment, camera-assisted prediction raised savings from 9.41% to 10.47%. The other four (R5 Mark II and R8) have full-size 10-bit HEVC previews. They now open as `.RAWARC.HEIC` without transcoding. All four previews decoded at full size in digiKam. The 20% target has not been reached.

Keep the new decoder: Build 17 cannot restore these packets. Let the CLI choose the archive suffix. [Three-round results and reproduction](benchmarks/cr3-jpeg/README.md) · [Build the development version](docs/BUILD.md#cr3-development-build)

## What comes back? (Build 17)

| Item | Behavior |
|---|---|
| RAW | The complete original file, including its original encoded stream and metadata. No conversion to DNG. |
| Preview | The camera JPEG at its stored resolution, which may differ from sensor resolution. CR2 uses `.CR2C.JPG`. Other formats append `.RAWARC.JPG`. |
| Sidecars | Both `DSC_0421.xmp` and `DSC_0421.NEF.xmp` can travel with one NEF. A renamed restore uses the new base name. |
| Windows | Creation and last-write times plus supported attributes. Last access is a snapshot. No ACLs, alternate streams, ownership or folder metadata. |
| Limits | 96 MiB each for the RAW and final archive; 16 MiB per XMP. A suitable camera JPEG is required. |

Dedicated paths cover selected Canon CR2, 14-bit Sony ARW, Nikon NEF and Fujifilm X-Trans RAF layouts. Other inputs may use a generic wrapper, grow in size or be refused. **Test your camera's exact recording mode before a large batch.**

## Report a poor result

Choose **••• → Compression feedback…** to [save a local Markdown summary](docs/rawfold-feedback-17-en.png). It groups sizes by format and codec without filenames, paths, photos or digests. The full verification JSON is private. [Report guidelines](CONTRIBUTING.md) · [Optional Codex skill](skills/rawfold-report/SKILL.md)

## License

Original Rawfold / CR2C code and the report skill: [GNU GPL v3 only](LICENSE) (`GPL-3.0-only`), without warranty. [FLZ](flz/LICENSE), [JPEG XL](third_party/jxl/LICENSE), [zlib](third_party/zlib-1.3.1/LICENSE), fonts and [runtime components](lab/licenses/) retain their own licenses.
