<p align="center"><img src="docs/mark.svg" width="50" alt=""></p>
<h1 align="center">Rawfold</h1>
<p align="center"><strong>无损压缩相机 RAW，直接浏览预览，随时还原原片。</strong></p>
<p align="center"><strong><a href="https://github.com/sdy623/Rawfold/releases/tag/v0.1.0">下载 v0.1.0</a></strong> · Build 17 &nbsp; / &nbsp; Windows x64 &nbsp; / &nbsp; <a href="LICENSE">GPL v3</a></p>
<p align="center"><a href="README.md">English</a> &nbsp; · &nbsp; <a href="#快速开始">快速开始</a> &nbsp; · &nbsp; <a href="#exif-预览">EXIF 预览</a> &nbsp; · &nbsp; <a href="#实测结果">实测结果</a> &nbsp; · &nbsp; <a href="docs/BUILD.md#中文">从源码构建</a> &nbsp; · &nbsp; <a href="FORMAT-LAB.md">归档格式</a></p>

<p align="center"><img src="docs/rawfold-start-17-zh.png" width="49%" alt="拖入原片或文件夹"> <img src="docs/rawfold-queue-17-zh.png" width="49%" alt="标准压缩和高压缩均为无损"></p>

Rawfold 把每张 RAW 与配套的 XMP 边车压成**一个独立文件**。在 digiKam 中可以直接查看机内 JPEG；要修图时，用 Rawfold 取回完整原片和边车。不依赖图库数据库、外置字典或云端服务。

每张归档保存前，程序都会启动独立进程还原，逐字节比对 RAW、核对 SHA-256，并检查边车。上图队列中是[尼康 D750 公开样片](benchmarks/08/inputs.csv)，不同相机的节省率见[实测结果](#实测结果)。

> **请把归档当作只读文件。** 修图软件重新保存 JPEG、写入标签或社交平台转码，都可能破坏恢复数据，而预览依然正常。请保留独立备份和可用解码器。能看到照片，不等于能还原原片。

## 快速开始

以下 **Windows x64** 发行包任选其一。三个发行包均内置**简体中文和英文**。首次启动时，Windows 显示语言为中文则使用简体中文，否则使用英文。点击 **••• → Language / 语言 → 简体中文**，程序会记住选择。已有队列或报告时，下次启动生效。

| 下载 | 大小 | 使用方法 |
|---|---:|---|
| [单文件版 EXE](https://github.com/sdy623/Rawfold/releases/download/v0.1.0/Rawfold-0.1.0-build17-Windows-x64-Standalone.exe) | 82.6 MiB | 无需安装，双击运行。启动时在临时目录展开运行环境。 |
| [安装版 MSI](https://github.com/sdy623/Rawfold/releases/download/v0.1.0/Rawfold-0.1.0-build17-Windows-x64-Setup.msi) | 70.5 MiB | 安装到当前账户，从开始菜单打开 **Rawfold**。 |
| [便携版 ZIP](https://github.com/sdy623/Rawfold/releases/download/v0.1.0/Rawfold-0.1.0-build17-Windows-x64-Portable.zip) | 78.6 MiB | 完整解压后打开 **Rawfold.exe**，含命令行工具和离线评测。 |

当前为实验版本，尚未签名。[SHA-256 校验清单](https://github.com/sdy623/Rawfold/releases/download/v0.1.0/SHA256SUMS.txt) · [发行说明](https://github.com/sdy623/Rawfold/releases/tag/v0.1.0) · [从源码构建](docs/BUILD.md#中文)

1. 选择「归档」，拖入文件夹或点击「添加文件夹」，核对原片和边车数量。
2. 在「保存位置」选择单独的目标目录。省空间选「高压缩」，重速度选「标准压缩」，两档均无损。
3. 点击「归档 N 张」。结束后检查未归档的项目。「校验」无需原片；「还原」建议另存到空目录。

默认保留原片。可选的回收站整理模式只在本批全部核验通过后提供，还需要再次确认。只移动 RAW，XMP 不动。[桌面使用指南](lab/STUDIO.md) · [关于 Rawfold](docs/rawfold-about-17-zh.png)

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

每步确认退出码为 0 再继续。保留边车和 Windows 文件信息请用 `archive` 或 `archive-balanced`，不要用早期研究命令 `pack`。历史命令名 `cr2c-lab` 和归档扩展名沿用至今，便于兼容旧文件。

## 实测结果

### 能省多少空间？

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

### 佳能 EOS R 和其他 EOS 机型

| 高压缩 | 成功 / 尝试 | 原始字节¹ | 归档字节 | 节省 |
|---|---:|---:|---:|---:|
| 另外七款单反 · CR2 | 7 / 7 | 246,352,837 | 204,031,978 | 17.18% |
| EOS R 系列 · CR3 RAW | 12 / 14 | 374,899,668 | 372,859,201 | 0.54% |
| EOS R 系列 · CR3 C-RAW | 9 / 11 | 141,704,531 | 139,189,315 | 1.78% |
| **EOS R 系列小计** | **21 / 25** | **516,604,199** | **512,048,516** | **0.88%** |
| EOS 90D · 两种 CR3 | 2 / 2 | 54,904,253 | 54,582,906 | 0.59% |

![佳能逐机型结果，CR2 和 CR3 分别使用不同刻度](docs/canon-10-zh.svg)

¹ **上表和 Build 17 的 CR3 使用通用封装**。R5 Mark II 和 R8 共 4 张样片缺少合适的机内 JPEG，程序拒绝归档。字节数和节省率只计算成功的文件。新增 34 张与上面的 47 张分开统计。[逐机型结果、速度、内存与拒绝原因](benchmarks/10/BENCHMARK.md) · [离线核对](docs/BUILD.md#offline-checks)

### CR3 开发版 · 不包含在 Build 17 下载中

高压缩档已能归档原清单全部 **27 张** EOS R 系列和 90D CR3，**696,867,144 → 626,682,374 字节，节省 10.07%**。在前一版 CRX 支持的同一批 23 张上，机内 JPEG 辅助预测将节省率从 9.41% 提高到 10.47%。另外 4 张 R5 Mark II 和 R8 的全尺寸预览是 10 位 HEVC，现在原样封装为 `.RAWARC.HEIC`，digiKam 能按原尺寸直接打开。尚未达到 20%。

请保留配套解码器，Build 17 不能还原新包。建议让 CLI 自动选择归档后缀。[三轮配对结果、限制与复现](benchmarks/cr3-jpeg/README.md#中文) · [开发版构建方法](docs/BUILD.md#cr3-development-build)

## 能还原哪些信息？（Build 17）

| 项目 | 实际行为 |
|---|---|
| RAW | 还原完整文件，包括原始编码和元数据，不转 DNG。 |
| 预览 | 保留机内 JPEG 原有分辨率，未必等于传感器分辨率。CR2 使用 `.CR2C.JPG`，其他格式追加 `.RAWARC.JPG`。 |
| 边车 | 可同时保存 `DSC_0421.xmp` 和 `DSC_0421.NEF.xmp`。另存时跟随新的 RAW 文件名。 |
| Windows | 创建时间、最后修改时间和部分属性。访问时间只记快照。不含权限、所有者、备用数据流和目录元数据。 |
| 限制 | RAW 和最终归档各不超过 96 MiB，单份 XMP 不超过 16 MiB。必须有合适的机内 JPEG。 |

已为部分佳能 CR2、14 位索尼 ARW、尼康 NEF 和富士 X-Trans RAF 提供专用编码。其他文件可能走通用封装、体积变大或被拒绝。**大批量归档前，请先测试你实际使用的相机和记录模式。**

## 反馈压缩效果

点击「••• → 反馈压缩效果…」[保存本地 Markdown 报告](docs/rawfold-feedback-17-zh.png)。按格式和编码方式汇总字节数，不含文件名、路径、照片或摘要。完整核验 JSON 含私人信息，请勿公开。[反馈指南](CONTRIBUTING.md) · [可选的 Codex 报告技能](skills/rawfold-report/SKILL.md)

## 开源协议

Rawfold / CR2C 自研代码和报告技能采用 [GNU GPL 第 3 版](LICENSE)（`GPL-3.0-only`），不提供担保。[FLZ](flz/LICENSE)、[JPEG XL](third_party/jxl/LICENSE)、[zlib](third_party/zlib-1.3.1/LICENSE)、字体与[运行库](lab/licenses/)沿用各自许可。
