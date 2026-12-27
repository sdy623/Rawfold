<p align="center"><img src="docs/mark.svg" width="50" alt=""></p>
<h1 align="center">Rawfold</h1>
<p align="center"><strong>无损压缩相机 RAW，直接浏览预览，随时还原原片。</strong></p>
<p align="center"><strong><a href="https://github.com/sdy623/Rawfold/releases/tag/v0.1.0">下载 v0.1.0</a></strong> · Build 18 &nbsp; / &nbsp; Windows x64 &nbsp; / &nbsp; <a href="LICENSE">GPL v3</a></p>
<p align="center"><a href="README.md">English</a> &nbsp; · &nbsp; <a href="#快速开始">快速开始</a> &nbsp; · &nbsp; <a href="#exif-预览">EXIF 预览</a> &nbsp; · &nbsp; <a href="#实测结果">实测结果</a> &nbsp; · &nbsp; <a href="#数学证明与独立算法库">数学证明与算法库</a> &nbsp; · &nbsp; <a href="docs/BUILD.md#中文">从源码构建</a> &nbsp; · &nbsp; <a href="FORMAT-LAB.md">归档格式</a></p>

<p align="center"><img src="docs/rawfold-start-17-zh.png" width="49%" alt="拖入原片或文件夹"> <img src="docs/rawfold-queue-17-zh.png" width="49%" alt="标准压缩和高压缩均为无损"></p>

Rawfold 把每张 RAW 与配套的 XMP 边车压成**一个独立文件**。在 digiKam 中可以直接查看原尺寸机内预览（JPEG 或 HEIC）；要修图时，用 Rawfold 取回完整原片和边车。不依赖图库数据库、外置字典或云端服务。

每张归档保存前，程序都会启动独立进程还原，逐字节比对 RAW、核对 SHA-256，并检查边车。上方 Build 17 截图的队列中是[尼康 D750 公开样片](benchmarks/08/inputs.csv)，不同相机的节省率见[实测结果](#实测结果)。

**Build 18 新增佳能 CR3 专用压缩。** 支持部分 14 位 RAW 和 C-RAW，包括 R5 Mark II、R8 的 HDR 样片。[27 张完整归档节省 10.07%](#实测结果)。旧归档不用转换；**Build 17 无法还原新编码的 CR3**，请保留新版解码器。

> **请把归档当作只读文件。** 修图软件重新保存 JPEG 或 HEIC、写入标签或社交平台转码，都可能破坏恢复数据，而预览依然正常。请保留独立备份和可用解码器。能看到照片，不等于能还原原片。

## 快速开始

以下 **Windows x64** 发行包任选其一。三个发行包均内置**简体中文和英文**。首次启动时，Windows 显示语言为中文则使用简体中文，否则使用英文。点击 **••• → Language / 语言 → 简体中文**，程序会记住选择。已有队列或报告时，下次启动生效。

| 下载 | 大小 | 使用方法 |
|---|---:|---|
| [单文件版 EXE](https://github.com/sdy623/Rawfold/releases/download/v0.1.0/Rawfold-0.1.0-build18-Windows-x64-Standalone.exe) | 83.1 MiB | 无需安装，双击运行。启动时在临时目录展开运行环境。 |
| [安装版 MSI](https://github.com/sdy623/Rawfold/releases/download/v0.1.0/Rawfold-0.1.0-build18-Windows-x64-Setup.msi) | 71.0 MiB | 安装到当前账户，从开始菜单打开 **Rawfold**。 |
| [便携版 ZIP](https://github.com/sdy623/Rawfold/releases/download/v0.1.0/Rawfold-0.1.0-build18-Windows-x64-Portable.zip) | 79.1 MiB | 完整解压后打开 **Rawfold.exe**，含命令行工具和离线评测。 |

当前为实验版本，尚未签名。[SHA-256 校验清单](https://github.com/sdy623/Rawfold/releases/download/v0.1.0/SHA256SUMS.txt) · [发行说明](https://github.com/sdy623/Rawfold/releases/tag/v0.1.0) · [从源码构建](docs/BUILD.md#中文)

1. 选择「归档」，拖入文件夹或点击「添加文件夹」，核对原片和边车数量。
2. 在「保存位置」选择单独的目标目录。省空间选「高压缩」，重速度选「标准压缩」，两档均无损。
3. 点击「归档 N 张」。结束后检查未归档的项目。「校验」无需原片；「还原」建议另存到空目录。

默认保留原片。可选的回收站整理模式只在本批全部核验通过后提供，还需要再次确认。只移动 RAW，XMP 不动。[桌面使用指南](lab/STUDIO.md) · [关于 Rawfold（Build 17）](docs/rawfold-about-17-zh.png)

### EXIF 预览

打开「文件明细」，双击照片。直方图下方显示相机、镜头、焦距、光圈、快门和 ISO。照片下方显示的是相机记录的拍摄时间，不是文件创建时间。

![Build 17 直接读取尼康 D750 归档的拍摄信息：35 mm、f/1.8、1/30 秒、ISO 100](docs/rawfold-exif-17-zh.png)

图中的[尼康 D750 样片](benchmarks/08/inputs.csv)仅从归档读取，无需原片，也不用重新压缩。有些相机只记录镜头规格，不提供完整型号。缺失的参数显示为「—」。[查看 EXIF 核对记录](benchmarks/16/preview-exif.md)。

### 命令行

在便携版解压目录打开 PowerShell，用自己的照片**副本**测试，输出文件名不能已存在：

```powershell
$rawfold = '.\bin\cr2c-lab.exe'
& $rawfold archive .\DSC_0421.NEF .\DSC_0421.NEF.RAWARC.JPG
& $rawfold verify .\DSC_0421.NEF.RAWARC.JPG
& $rawfold unpack .\DSC_0421.NEF.RAWARC.JPG .\restored.NEF
```

每步确认退出码为 0 再继续。保留边车和 Windows 文件信息请用 `archive` 或 `archive-balanced`，不要用早期研究命令 `pack`。例如执行 `& $rawfold archive .\IMG_0421.CR3`，省略输出路径即可在原片旁自动生成 `.RAWARC.JPG` 或 `.RAWARC.HEIC`。

## 实测结果

### 佳能 CR3 · Build 18

| 高压缩 | 归档成功 | 原片字节 | 归档字节 | 节省 |
|---|---:|---:|---:|---:|
| EOS R 系列 · RAW | 14 / 14 | 458,123,526 | 411,372,694 | 10.20% |
| EOS R 系列 · C-RAW | 11 / 11 | 183,839,365 | 165,542,574 | 9.95% |
| EOS 90D · 两种模式 | 2 / 2 | 54,904,253 | 49,767,106 | 9.36% |
| **全部 CR3** | **27 / 27** | **696,867,144** | **626,682,374** | **10.07%** |

![佳能 CR3 各机型实测：按 RAW 和 C-RAW 对比完整归档节省率](docs/cr3-18-zh.svg)

在同一批 23 张带 JPEG 的 CR3 上，旧版通用封装节省 0.85%，Build 18 借助机内 JPEG 预测后节省 10.47%。另外 4 张 R5 Mark II 和 R8 的 HDR 原片也计入总量：10 位 HEVC 瓦片原样封装为 HEIC，digiKam 可按原尺寸打开。Windows 的 HEIF/HEVC 组件只影响桌面预览，不影响归档、校验和还原。

三轮配对中，新方案 81 次独立还原全部通过。发行版另用通用核心跨指令集复验 27 张。没有把 RAW 转成 C-RAW，也没有达到 20% 目标。[跑分、速度和内存](benchmarks/18/BENCHMARK.md#中文) · [逐张复验](benchmarks/18/parts.csv) · [复现方法](benchmarks/cr3-jpeg/README.md#reproduce)

### 其他格式 · 历史实测

另有[七款单反的 CR2 实测](benchmarks/10/BENCHMARK.md)：246,352,837 → 204,031,978 字节，节省 17.18%。该报告内的 CR3 是旧版通用封装，不与上表重复计算。

如果相机拍摄时已压缩 RAW，重点看前四行。表中计入**完整归档**，包括预览、容器和恢复记录。节省率按总字节数计算，不是逐张百分比的平均值。

| 高压缩 | 原片数 | 原始字节 | 归档字节 | 节省 |
|---|---:|---:|---:|---:|
| 佳能 EOS 5D Mark III · CR2 | 10 | 307,496,437 | 242,609,688 | **21.10%** |
| 索尼 · ARW | 6 | 159,271,168 | 124,292,888 | **21.96%** |
| 尼康 · NEF | 7 | 232,200,622 | 180,823,395 | **22.13%** |
| 富士 · RAF | 6 | 165,610,240 | 152,773,693 | 7.75% |
| **机内已压缩小计** | **29** | **864,578,467** | **700,499,664** | **18.98%** |
| 未压缩 ARW / NEF / RAF | 18 | 990,336,384 | 459,542,255 | 53.60% |
| **全部样本** | **47** | **1,854,914,851** | **1,160,041,919** | **37.46%** |

![47 张样片按格式和机内压缩状态分组的节省率](docs/savings-10-zh.svg)

这里汇总了两次三轮配对实测：[固定十张佳能](benchmarks/08/regression/summary.csv)与[另三个品牌的 37 张](benchmarks/08/BENCHMARK.md)。两次使用的编码器版本不同，每张原片只计一次，未混入 XMP 专项数据。37 张比较中，333 次还原逐字节一致，666 次 digiKam 预览比对通过。**不承诺每张照片都能节省 20%。**

## 能还原哪些信息？

| 项目 | 实际行为 |
|---|---|
| RAW | 还原完整文件，包括原始编码和元数据，不转 DNG。 |
| 预览 | 保留机内预览原有分辨率，未必等于传感器分辨率。CR2 使用 `.CR2C.JPG`，其他格式追加 `.RAWARC.JPG`，支持的 HDR CR3 追加 `.RAWARC.HEIC`。 |
| 边车 | 可同时保存 `DSC_0421.xmp` 和 `DSC_0421.NEF.xmp`。另存时跟随新的 RAW 文件名。 |
| Windows | 创建时间、最后修改时间和部分属性。访问时间只记快照。不含权限、所有者、备用数据流和目录元数据。 |
| 限制 | RAW 和最终归档各不超过 96 MiB，单份 XMP 不超过 16 MiB。需要支持的机内预览。 |

已为部分佳能 CR2、14 位佳能 CR3、14 位索尼 ARW、尼康 NEF 和富士 X-Trans RAF 提供专用编码。其他文件可能走通用封装、体积变大或被拒绝。**大批量归档前，请先测试你实际使用的相机和记录模式。**

## 数学证明与独立算法库

[Rawfold-Proof 独立仓库](https://github.com/sdy623/Rawfold-Proof) · [中文论文 PDF](https://github.com/sdy623/Rawfold-Proof/blob/main/paper/rawfold-proof-zh.pdf) · [English paper](https://github.com/sdy623/Rawfold-Proof/blob/main/paper/rawfold-proof.pdf) · [Lean 4 证明源码](https://github.com/sdy623/Rawfold-Proof/tree/main/Rawfold)

像素相同不代表文件相同：两段扫描数据可能只在末尾填充位上不同。[扫描段还原定理](https://github.com/sdy623/Rawfold-Proof/blob/main/Rawfold/Repack.lean#L189)证明，5D III 模型接受的扫描段都能逐字节还原。证明库还覆盖字节 rANS、C-RAW 分块系数流和 JPEG 辅助 Bayer 修正。这些结论有明确的[适用范围与前提](https://github.com/sdy623/Rawfold-Proof/blob/main/CORRESPONDENCE.md)，不是对完整可执行程序或所有相机格式的证明。Rawfold 保存前仍会逐张独立还原并比对。

**看图器开发者：** [librawfold](https://github.com/sdy623/Rawfold-Proof/tree/main/librawfold) 提供归档、还原和预览的 C 接口，不需要 Qt 或桌面应用。只想识别并保护原归档，可先[读取文件末尾 124 字节](https://github.com/sdy623/Rawfold-Proof/blob/main/librawfold/VIEWERS.md)，无需链接编解码库。仅匹配标记不代表归档已通过校验。

## 反馈压缩效果

点击「••• → 反馈压缩效果…」[保存本地 Markdown 报告](docs/rawfold-feedback-17-zh.png)。按格式和编码方式汇总字节数，不含文件名、路径、照片或摘要。完整核验 JSON 含私人信息，请勿公开。[反馈指南](CONTRIBUTING.md) · [可选的 Codex 报告技能](skills/rawfold-report/SKILL.md)

## 开源协议

Rawfold / CR2C 自研代码和报告技能采用 [GNU GPL 第 3 版](LICENSE)（`GPL-3.0-only`），不提供担保。[FLZ](flz/LICENSE)、[JPEG XL](third_party/jxl/LICENSE)、[zlib](third_party/zlib-1.3.1/LICENSE)、字体与[运行库](lab/licenses/)沿用各自许可。
