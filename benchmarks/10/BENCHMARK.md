# Rawfold 10 · Canon EOS benchmark

[Input manifest](./inputs.csv) · [Camera modes](./modes.csv) · [Summary by model](./summary.csv) · [Individual trials](./runs.csv) · [digiKam](./preview.csv) · [5D III regression](./regression/summary.csv) · [Earlier 47 files](../08/BENCHMARK.md)

| Canon input · High | Archived / tried | Source bytes¹ | Archive bytes | Saved |
|---|---:|---:|---:|---:|
| EOS 5D Mark III · CR2 | 10 / 10 | 307,496,437 | 242,609,688 | **21.1016%** |
| Seven other DSLRs · CR2 | 7 / 7 | 246,352,837 | 204,031,978 | **17.1790%** |
| EOS R series · CR3 RAW | 12 / 14 | 374,899,668 | 372,859,201 | 0.5443% |
| EOS R series · CR3 C-RAW | 9 / 11 | 141,704,531 | 139,189,315 | 1.7750% |
| **EOS R series subtotal** | **21 / 25** | **516,604,199** | **512,048,516** | **0.8819%** |
| EOS 90D · CR3, both modes | 2 / 2 | 54,904,253 | 54,582,906 | 0.5853% |

![Canon savings per model. CR2 uses a 0–25% scale, CR3 uses 0–3%.](../../docs/canon-10.svg)

¹ Bytes and savings refer to the successfully archived files, including the entire preview, container and file records. Of 25 R-series files (641,962,891 B), **four were rejected**: the EOS R5 Mark II and EOS R8 RAW/C-RAW samples lacked a suitable embedded JPEG. They are neither 0% results nor successful archives. The other 21 saved **4,555,683 bytes**. Keep the four originals. These results describe the tested files, not all shooting modes on those cameras.

**CR3 is still generic.** Both presets used the same lossless Deflate path and produced identical archive bodies. C-RAW here means a file already captured in that camera mode; Rawfold never converts a RAW to C-RAW. The seven other CR2 cameras used the SOF3/rANS path. Each new camera/mode has one file, not a scene-matched comparison.

## Method

- Encoder source: `63f2af1` on [Windows x64 / VNNI](./environment.json), 24 network threads. [34 public CC0 files](./inputs.csv) from [raw.pixls.us](https://raw.pixls.us/) fixed before measuring: 14 EOS R models, seven other CR2 DSLRs and the 90D. File hashes were verified before use. ExifTool supplied model, Quality, dimensions and a separate camera JPEG. No added XMP fixtures. The 5D III uses the original ten separately. The R6 sample overlaps the historical mixed-set check; no grand total across studies.
- Three paired rounds with alternating first preset. Standard = `archive-balanced`; High = `archive`. 204 attempts, 24 [rejections](./rejections.log) on four inputs, **180 independent restores**. Byte comparison, SHA-256, creation and last write times, and supported attributes checked for every success. A separate digiKam 9.2 preview probe requested 1,280 and 16,384 px. For all 360 reads, decoded dimensions and RGB hashes matched the camera JPEG; the larger request had the full reported dimensions. No catalog was opened.
- One size per input. Savings = 100 × (1 − total archive bytes / total source bytes). The CSV also lists the unweighted per-file mean. Time = sum of per-file median wall times over the successful rounds, including verification in the archive command. Speed uses source MB/s (10⁶ bytes); memory is maximum process peak working set in MiB. Rereading the original and comparing bytes after the external decode are outside the timer.
- Separate [5D III and mixed set](./regression/runs.csv): three rounds, 81 restores, 162 [preview comparisons](./regression/preview.csv), original 1280/5760 requests. The older reporting script gives **mean seconds per file**, not summed time. These regression timings overlapped desktop checks; do not use them as a speed record. [Cross-decoder checks](./compat.log) include older archive reads and safe refusal by an older decoder of the newly supported 6D Mark II layout.

### Reproduce

From the repository root with the project build and test dependencies, Windows x64. Use the matching CPU build; use `windows` if VNNI is unavailable. The first two commands audit existing records offline. Use a new directory for the live steps; fetch only downloads missing locked files. Set `--exif PATH` on the meta step if ExifTool is not in the default digiKam directory.

```powershell
python -B tools/canon10.py audit --out benchmarks/10
python -B tools/release_benchmark.py --step audit --out benchmarks/10/regression
$env:CR2C_THREADS = '24'
python -B tools/canon10.py fetch
python -B tools/canon10.py meta --out runs/eos-new
python -B tools/canon10.py run --out runs/eos-new --exe build/raw10/windows-vnni/cr2c-lab.exe
python -B tools/canon10.py preview --out runs/eos-new
python -B tools/canon10.py summary --out runs/eos-new
```

## 佳能实测

| 佳能原片 · 高压缩 | 成功 / 测试 | 成功项原始字节 | 完整归档字节 | 节省 |
|---|---:|---:|---:|---:|
| EOS 5D Mark III · CR2 | 10 / 10 | 307,496,437 | 242,609,688 | **21.1016%** |
| 其他七台单反 · CR2 | 7 / 7 | 246,352,837 | 204,031,978 | **17.1790%** |
| EOS R 系列 · CR3 RAW | 12 / 14 | 374,899,668 | 372,859,201 | 0.5443% |
| EOS R 系列 · CR3 C-RAW | 9 / 11 | 141,704,531 | 139,189,315 | 1.7750% |
| **EOS R 系列小计** | **21 / 25** | **516,604,199** | **512,048,516** | **0.8819%** |
| EOS 90D · CR3 两种模式 | 2 / 2 | 54,904,253 | 54,582,906 | 0.5853% |

![佳能各机型实测节省比例。CR2 轴为 0–25%，CR3 轴为 0–3%。](../../docs/canon-10-zh.svg)

25 张 EOS R 系列原片共 641,962,891 字节。R5 Mark II、R8 的 RAW 与 C-RAW 样本共 **4 张因缺少合适的机内 JPEG 被拒绝**。表中体积只计成功项，含全部容器、预览和文件记录。21 张共节省 **4,555,683 字节**。未归档的 4 张必须保留原片；拒绝既不算成功，也不写成 0%。

**CR3 仍是通用封装**，两档的归档主体逐字节相同。C-RAW 指原片的拍摄模式，工具不将 RAW 转成 C-RAW。另七台单反的 CR2 走 SOF3 与 rANS 路径。每个新增机型、每种拍摄模式只有一张样本，不是同场景对照，不能外推整款相机。

- 新增 34 张 CC0 公开原片，先固定机型和清单，核对 SHA-256，再由 ExifTool 识别机内模式并提取对照 JPEG。标准压缩和高压缩交替先后顺序，逐张三轮。204 次尝试中，4 张各 6 次拒绝；其余 180 次全部独立解码，比对原始字节、摘要、创建与修改时间及支持的属性。digiKam 9.2 共 360 次预览与独立提取的 JPEG 比对一致，大尺寸请求核实到原图尺寸。
- [完整统计](./summary.csv)包含逐张平均、按总量节省、归档及还原秒数、吞吐量和峰值内存。秒数为各成功样本三轮中位数之和；速度按原始 MB/s，峰值按单进程 MiB。固定 5D3 与历史混合八张用[独立脚本](./regression/summary.csv)，时间字段为平均秒/张，三轮共 81 次独立解码，162 次预览比对。该回归与桌面检查有时间重叠，不用作刷新速度纪录。混合组与新测试有同一张 R6，禁止重复汇总。
