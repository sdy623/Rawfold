# CR2C Studio 07 · Camera RAW archive benchmark

**Windows x64 · local release candidate · 26 Dec 2026**

[English](#english) / [中文](#中文)

## English

**21.1016% less storage on the ten locked Canon EOS 5D Mark III files.** The complete archives use 242,609,688 bytes, including previews and Windows file records. All ten restore byte for byte. This is a result for **one camera and recording mode**, not a general RAW compression claim.

### Results

| Input / profile | Accepted | Original B¹ | Archive B | Total saved | Mean per file |
|---|---:|---:|---:|---:|---:|
| 5D III · Refine (`archive`) | 10/10 | 307,496,437 | 242,609,688 | **21.101626%** | 21.378038% |
| 5D III · Balanced (`archive-balanced`) | 10/10 | 307,496,437 | 245,061,505 | **20.304278%** | 20.615509% |
| Other cameras · General (`archive`) | 7/8 | 161,795,129 | 156,798,784 | 3.088069% | 3.047737% |

¹ Totals count accepted originals once, not three times. The separate camera set contains **198,229,049 B** including the declined Leica M9 DNG (36,433,920 B). That file has no qualifying camera JPEG. All three attempts declined without output. **Keep that original.** No substitution or fallback preview. This set is not part of the 5D III gate.

| Profile | Archive s/file | MB/s | Peak MiB | Restore s/file | MB/s | Peak MiB |
|---|---:|---:|---:|---:|---:|---:|
| Refine | 3.1085 | 9.8920 | 620.352 | 1.1481 | 26.7834 | 188.797 |
| Balanced | 2.5131 | 12.2358 | 614.191 | 1.1001 | 27.9526 | 188.871 |
| General, accepted | 0.8115 | 28.4810 | 126.859 | 0.1406 | 164.3748 | 120.711 |

For a large 5D III import, **Balanced** trades 2,451,817 extra bytes across ten photos for shorter processing time. Choose **Refine** for the smallest measured batch. Some individual files save less than 20%. The pass condition is `5 × total archive bytes < 4 × total original bytes`; the separate mean does not decide the result. The Studio 06 Refine body totaled 242,608,408 B; 07 adds exactly **1,280 B** for ten names and records. The stored codec bodies match the older run.

### Every input · default archive profile

Dimensions below are the **decoded camera preview** at the 5760 request, after gallery orientation, not sensor dimensions. A dash means no output. General dispatch validates a container signature, finds the largest qualifying complete camera JPEG, keeps it once without re-encoding, and stores or deflates the remaining bytes. This is not a new sensor codec for each listed camera. A file can grow.

| Camera | Manifest file | Original B | Archive B | Saved | digiKam pixels |
|---|---|---:|---:|---:|---:|
| 5D3 | PB01.CR2 | 28,207,628 | 21,410,481 | 24.097% | 5760 × 3840 |
| 5D3 | PB02.CR2 | 30,830,299 | 24,718,957 | 19.823% | 3840 × 5760 |
| 5D3 | PB05.CR2 | 26,943,621 | 20,622,959 | 23.459% | 5760 × 3840 |
| 5D3 | PB08.CR2 | 29,018,628 | 22,761,288 | 21.563% | 5760 × 3840 |
| 5D3 | PB10.CR2 | 27,159,679 | 20,279,988 | 25.331% | 3840 × 5760 |
| 5D3 | PB12.CR2 | 32,133,722 | 26,320,335 | 18.091% | 5760 × 3840 |
| 5D3 | PB16.CR2 | 27,773,257 | 22,014,503 | 20.735% | 5760 × 3840 |
| 5D3 | PB23.CR2 | 41,349,042 | 33,310,669 | 19.440% | 5760 × 3840 |
| 5D3 | RPU771.CR2 | 25,965,009 | 19,961,098 | 23.123% | 5760 × 3840 |
| 5D3 | RS.CR2 | 38,115,552 | 31,209,410 | 18.119% | 5760 × 3840 |
| Nikon D750 | RPU898.NEF | 26,336,302 | 24,593,662 | 6.617% | 6016 × 4016 |
| Sony ILCE-7M3 | RPU2414.ARW | 25,639,680 | 25,529,056 | 0.431% | 1616 × 1080 |
| Fujifilm X-T3 | RPU2783.RAF | 27,313,968 | 26,957,449 | 1.305% | 4416 × 2944 |
| Panasonic DC-G9 | RPU2348.RW2 | 24,256,000 | 21,945,697 | 9.525% | 1920 × 1440 |
| Canon EOS R6 | RPU4660.CR3 | 11,205,206 | 10,927,092 | 2.482% | 5472 × 3648 |
| Olympus E-M1 | RPU1051.ORF | 15,410,600 | 15,306,174 | 0.678% | 3200 × 2400 |
| Leica M9 Digital Camera | RPU752.DNG | 36,433,920 | — | — | — |
| Pentax K-3 | RPU1074.DNG | 31,633,373 | 31,539,654 | 0.296% | 6016 × 4000 |

### Measurement contract

- Windows 11 build 26300 · NTFS · AMD Ryzen 9 9955HX, 32 logical processors · 24 codec threads · Zig 0.13.0 Windows VNNI engine · Python 3.12.10. See [environment and exact executable hash](./environment.json). Not measured on a clean host or GPU.
- The [fixed input manifest](../../results/base/sources.csv) excludes only its historical mRAW/sRAW controls. The [additional camera manifest](./cameras.csv) lists eight [raw.pixls.us](https://raw.pixls.us/) files, including the rejection. Its status column refers to **input identity**, not codec acceptance. No download, external dictionary, filename-based codec selection, or gallery modification is part of the test.
- Three rounds per file; paired, alternating profile order on the ten locked photos. The general codec is a single profile repeated three times. **84 attempts = 81 verified archives + 3 explicit declines**. Sizes count all on-disk bytes, including JPEG, integrity fields and RARC1. Compression = 1 − sum(archive)/sum(original). Mean per file = unweighted mean of those individual fractions.
- Times include CLI startup and I/O. Archive includes its mandatory staged independent decode and comparison. Restore measures a **second** standalone unpack into a fresh directory. The harness then compares entire files, SHA-256, creation/write times and read-only/archive flags. External checks and gallery tests are outside the timed calls. Times are means of per-file three-run medians; throughput = total original decimal MB divided by the sum of those medians. Peaks are max Windows PeakWorkingSetSize per measured process (MiB), **not** simultaneous process-tree memory.
- **162/162** digiKam 9.2.0 Windows PreviewLoadThread requests (1280 and 5760) match dimensions and RGB SHA-256. 5D III uses [locked RGB references](../../results/base/previews-5D3.csv); general previews also match the original JPEG byte range and LibRaw thumbnail pixels (rawpy 0.28.0 / LibRaw 0.22.2, Pillow 13.0.0). No private catalog opened. This is the real headless preview path, not a claim of interactive catalog, writeback or Geeqie testing.
- Created and modified times are compared at the Windows 100 ns tick, plus read-only and archive flags. Last access is captured and set but volatile. [Filesystem precision varies](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-setfiletime). Archive hashes may change with timestamps; body hashes should not. RARC1 stores a basename, **not** a path, permissions, alternate streams, sidecars or directory metadata. Old archives restore contents only. File and archive limits: 96 MiB each. Keep originals, separate backups and the decoder; never edit the archival JPEG in place.
- [File record tests](./record07-final.log) cover all four flag combinations, Unicode, isolated renamed archives, corruption and legacy reads. The first build failed on a cleared archive bit after NTFS rename. The corrected build reapplies the flags through the retained handle and checks the final file. [Interrupted operations](./vault07r-races.log) cover source bytes/time changing, lost or changed candidates, competing output and normal completion.

### Reproduce

[Summary](./summary.csv) · [Per-run bytes, SHA-256, times, memory](./runs.csv) · [Preview digests](./preview.csv) · [Runner](../../tools/release_benchmark.py)

Use the repository root or the portable package’s **Bench** directory. Python 3.12 is needed for the suite, not to use Studio. The audit needs no RAWs, network, digiKam or extra Python packages and does not re-run the codec.

```powershell
python -B tools/release_benchmark.py --step audit --out benchmarks/07
```

For new measurements, place exact originals in `samples/` and the extra eight in `samples/multi07/` using manifest filenames. No test originals are bundled in Bench. Use a fresh output folder each time. The preview step requires rawpy, Pillow and the supported x64 digiKam 9.2 / Qt 6.11 ABI; set DIGIKAM_PATH if not installed at the default path. Only run the probe on the trusted fixtures. Use the portable executable unless the processor and OS support the specialized variant. For the measured build substitute `../bin/cr2c-vnni.exe` or, in the source tree, `build/vault07r/windows-vnni/cr2c-lab.exe`.

```powershell
$env:CR2C_THREADS = '24'
$exe = '../bin/cr2c-lab.exe'  # from Bench
python -B tools/release_benchmark.py --step run --exe $exe --out runs/repro07
python -B tools/release_benchmark.py --step preview --out runs/repro07
python -B tools/release_benchmark.py --step audit --out runs/repro07
```

## 中文

**原清单的 10 张佳能 5D Mark III 完整 CR2，含预览、还原数据和文件信息后，精调总量节省 21.1016%。** 这是这组文件的实测值，不是全品牌承诺。上文逐张表包括低于 20% 和无法归档的输入，没有换片。

| 方案 | 通过 | 原片 → 完整归档（字节） | 总节省 | 逐张均值 | 归档 / 还原（秒/张） | 吞吐（MB/s） | 峰值（MiB） |
|---|---:|---|---:|---:|---:|---:|---:|
| 5D3 精调 | 10/10 | 307,496,437 → 242,609,688 | 21.101626% | 21.378038% | 3.1085 / 1.1481 | 9.892 / 26.7834 | 620.352 / 188.797 |
| 5D3 均衡 | 10/10 | 307,496,437 → 245,061,505 | 20.304278% | 20.615509% | 2.5131 / 1.1001 | 12.2358 / 27.9526 | 614.191 / 188.871 |
| 其他相机通用封装 | 7/8 | 161,795,129 → 156,798,784 | 3.088069% | 3.047737% | 0.8115 / 0.1406 | 28.481 / 164.3748 | 126.859 / 120.711 |

- **大批量建议选均衡**，追求最小体积选精调。两者都满足完整归档总量严格节省超过 20%。精调相较 Studio 06 多 1,280 字节，来自文件名和文件系统记录，压缩主体逐张相同。
- 通用组共 198,229,049 字节，独立于主集。徕卡 M9 的 36,433,920 字节 DNG 没有合适的机内 JPEG，三次拒绝且未输出，**需保留原片**。通用组百分比仅对应成功的七张。保留机内 JPEG 原始分辨率，不等于传感器分辨率；例如索尼样本只有 1616 × 1080。不能推断同后缀的所有机型都能通过。
- Windows 11 / NTFS，Ryzen 9 9955HX，24 线程。十张两档交替配对三轮，通用组每张三轮。归档耗时含逐张独立还原核验，另计独立进程解压。耗时为各张三轮中位数的平均；吞吐按原片总 MB 除以中位耗时之和；内存为单进程工作集峰值，不合计父子进程。总量只按一套照片计算。
- 81 份输出逐字节、SHA-256、创建时间、修改时间和只读／存档位全部通过。digiKam 9.2.0 实际预览加载路径的 162 次请求均匹配参考像素和尺寸，不代表验证过图库写回。最后访问时间可能变化；不含权限、附加数据流、目录时间、XMP 等。旧归档不能补出时间。首版发现重命名改变存档位，修复后四种标志均过。请保留原片、独立备份与解码器。
- 复查记录：在项目根或便携包 Bench 下执行上面的 audit 命令。完整复测须按两份清单提供原片，用全新目录依次执行 run、preview、audit；记录复查不等于重新跑分。
