# Rawfold · RARC2 / RARC1 / CR2C

## Canon CR3 / CRX · Build 18

These are new **kind 3** packets, not changes to a CR2 mode or to the outer RARC1/2 footer. Only the new decoder restores them. Build 17 archives (including generic CR3) remain readable. Save the matching decoder. See the [Build 18 study](benchmarks/cr3-jpeg/README.md) and [previous CRX controls](benchmarks/cr3/README.md).

| ID | Input | Reversible transform |
|---:|---|---|
| 7 | CR3 RAW · Standard | Four signed CRX planes → interleaved 14-bit Bayer → fitted predictor and rANS |
| 23 | CR3 RAW · High | Same samples → integer neural predictor and binary rANS |
| 24 | CR3 RAW · High + JPEG | Adaptive per-phase luminance detail removal, followed by ID 23 |
| 8 | C-RAW · Standard | Quantized coefficients → independent spatial contexts and binary rANS |
| 9 | C-RAW · High | As above, with cross-plane significance and polarity contexts |
| 10 | C-RAW · first JPEG experiment | ID 9 with an optional shared luma wavelet guide per band (decode only) |
| 11 | C-RAW · High + JPEG | As ID 10, but the guide is centred separately on each of the four sensor phases |

Supported subset: one or two non-overlapping, single-sample CMP1 tracks in a still CR3, co64 offsets, four planes, 14 bits, encoding 0, one or two horizontal tiles. No rounded prediction or per-line QP. All tracks must agree on zero or three decomposition levels. The 50 MP per-track and 55 MP combined limits apply to **coded** size, including masked margins. Unsupported CRX syntax or failure to regenerate every entropy stream leaves JPEG inputs eligible for generic storage. The HDR path requires a supported primary track and a reversible CRX packet. Unknown HDR grid/codec combinations are not an invitation to select a thumbnail.

Immediately after the preview prefix, the little-endian u32 header is **ID, original preview offset, removed byte count, last track width, last track height, track count, compressed shell length, directory length**. The zlib shell excludes the original preview sample and the holes. The directory is a sorted list of absolute (offset, length) u32 pairs, one per band. A hole covers entropy bytes **except the last byte**, which remains in the shell with its unused bits. QP streams, alignment, BMFF boxes, track headers and all other data stay in the shell. Reconstruct the skeleton first and validate the directory against its parsed CMP1 geometry before decoding. Packet lengths exclude their own four bytes; no trailing payload is allowed.

- Tracks are in file order. With zero levels, one length-prefixed packet per track uses the existing Bayer predictor format. The offset is +8192, never a clamp. The inverse re-emits adaptive Rice codes, escapes and flat runs; both length and final significant bits must agree.
- With three levels, one length-prefixed packet per band in tile/plane/band order uses the existing bounded binary rANS blocks. LL uses the clamped gradient. The other bands model signed quantized values directly. ID 9 decodes plane 1 first; same-band magnitudes in its centre and four neighbours condition the other planes. No inverse wavelet, demosaic, new quantization or re-rendering. Bit-exact restoration of C-RAW means the bytes **as recorded**, not recovering information the camera discarded.

### JPEG as side information

Only the last track is guided. The decoder uses the unchanged camera JPEG prefix, the aligned 4:2:2 integer IDCT in [guide.hpp](lab/src/guide.hpp) and CMT3 SensorInfo tag 0xe0. The width, height and inclusive active borders must agree. Coordinates are not EXIF-rotated. Unsupported JPEG layouts and unprofitable filters keep ID 23 or 9.

- ID 24 begins its last length-prefixed part with a 24-bit little-endian band mask and 256 little-endian 16-bit biased Q8 taps (stored value minus 8192), then the normal NN payload. Groups: 16 brightness bins × four phases × axial Laplacians of radius 1, 2, 4 and 8. An eight-pixel perimeter and masked margins are unchanged. In selected bands, add the rounded correction modulo 16384. Only quantized taps are needed at decode; no floating-point fitting or external image is needed. The 515 extra bytes count against the savings.
- IDs 10/11 place a low-bit-first bitmap of ceil(bands/8) bytes immediately before the last track's first block length. A clear bit selects the ID 9 model. Set bits condition the length and sign probabilities on the registered JPEG 5/3 decomposition, with the original model as a prior. ID 10 forms a guide in twice-luma units from a 2×2 cell. ID 11 centres the separable [1,2,1] kernel on each phase and uses (sum+4) >> 3. No camera coefficient changes value.

### Canon HDR preview

The supported Canon CRAW type-4 sample consists of length-prefixed HEVC tiles. The HEIC prefix is `ftyp(heix) + meta + mdat + zero-sized free header`. The HEIF grid and item locations reference slices inside the **unchanged** sample. The private payload and RARC trailer are inside the free box, extending to EOF. The prefix length includes the wrapper; the hole in the original CR3 excludes it. Only the original sample goes back at the recorded offset. Regenerate the wrapper from the restored skeleton and compare before accepting the archive. These packets do not use a JPEG predictor. No HEVC decoder is involved in encoding or recovery.

Build 18 的编码 24 用原始 JPEG 亮度预测 Bayer，11 按四个采样相位预测小波系数的幅值和符号；仍能读 7、8、9、10、23。辅助轨不变，暗边和量化信息不丢弃。支持的 HDR 样本使用 HEIC 原样封装机内 HEVC 瓦片，无需转码或外置解码器即可还原。外层目录、XMP 与 Windows 文件信息不变。Build 17 无法还原新包，请保留配套解码器。

## Canon EOS · 10

No new archive magic. Windows `archive` (High) and `archive-balanced` (Standard) retain the 5D III paths. Other compatible EOS CR2s use the existing dimension-aware SOF3 → mode 2 rANS path with optimized / standard frequencies respectively. Unsupported input still fails closed. The historical Build 17 and earlier CR3 path used the generic wrapper. Save the Rawfold decoder with the archives.

- 新版保留原模式号、旧版解码和 `pack*` 实验入口。6D Mark II 实测分片标签为 `(0,6384,6384)`：没有前置分片，最后一片即整个传感器宽度。只在两个宽度相等且满足几何约束时接受零个前置分片。保留原标签，不重排为虚构的多片布局。旧版 cal08 会拒绝这种新样本，不能用旧解码器代替本版。
- Build 17 及之前的 CR3 使用预览加剩余字节的 Deflate 或原样保存；两档不改变其编码。无足够大的可用机内 JPEG 就拒绝，绝不从其他表示生成替代预览。扩展名不变；应用名称改为 Rawfold，旧的 CR2C 标识仍用于文件与 CLI。

## Windows 外层与 XMP（08）

新核心报告 `--archive-version` = RARC2。不是所有文件都需扩展：无 XMP 且属性只用 0x21 时仍写 RARC1。所有版本都校验完整归档（末 32 字节除外）和复原 RAW 的 SHA-256。校验和用于检测意外损坏，不是签名。版本 1 旧解码器拒绝不认识的 kind 3，版本 2 用新 magic 防止旧程序漏掉边车。

- RARC2：**body | 边车段 | 原始 RAW 文件名 | 120 B 固定尾**。与下述 RARC1 尾一致，magic 第 5 字节改成 02，属性掩码为 0x2023（只读、隐藏、存档、不索引内容）。无 XMP 但使用新增位时写空边车段。Windows 采集和验证。创建、修改和四个位要求匹配；访问时间按原快照设置并在暂存时读回，验证读取以后不作长期保证。
- 边车段：小端 u32 数量 0..2，依次为各记录，最后 u32 为整段长度（含计数和长度）。记录为 u32 类型（1 替换 RAW 后缀，2 在全名后追加，严格递增）、u32 属性、3 × u64 FILETIME（创建/写入/访问）、三个 u32（原始长度、压缩长度、名长度）、32 字节原始 SHA-256，然后 UTF-8 文件名与 zlib 数据。空文件编码为两个零长度。每份不超过 16 MiB，不反序列化 XML。整份成品不超过 96 MiB。
- 输出路径由解码命令指定的 RAW 目标派生，后缀规范为小写 .xmp。检查每个文件的摘要；先写私有目录，回读和设置时间，保留句柄，以无覆盖移动依次发布边车和 RAW。运行时异常按句柄尽力回滚已移出的新文件；跨文件不是断电原子事务。原始文件名仅作说明。无 ACL、ADS、目录时间、系统属性、文件 ID、硬链接等。

## kind 3：传感器包（08，两个外层版本均可用）

**最大合格原始 JPEG | 8 × u32 LE | 压缩外壳 | 辅助数据 | 传感器码流**。八项为传感器格式、原偏移、原码流长、宽、高、大端标志、外壳压缩长、辅助长。外壳是原文件剔除 JPEG 和传感器区间后的其余字节，zlib 保存。仅接受可验证的 14 位、连续存储布局；不支持的情况可能回退到 kind 1/2。未知类型不猜测。恢复时重建原始传感器码流，按偏移插回两段，不用外置字典。

| 低四位 | 原始编码 | 基本路径 |
|---|---|---|
| 1,3 | Sony / Nikon 未压缩 16 位容器 | 端序、整数 Bayer 预测与 rANS |
| 2 | Sony ARW2 | 保留 16 像素组极值、位置、原 7 位索引，按邻组预测 |
| 4 | Nikon 34713 | 14 位无损 Huffman 类别、CFA 差分、精确重发及尾部保留 |
| 5 | Fuji X-Trans 未压缩 | 36 相位整系数预测 |
| 6 | Fuji IS 14 位无损 | 分条 Rice 状态与残差重编码，保留码流边界 |

格式 17、19、20、21、22 为相应编号加 16：24 条 CFA 对齐带、固定 FLZ 整数网络与限长二元 rANS；22 先恢复原始 X-Trans 采样，按原 768 像素条带还原 IS。格式 54 仅用于 22 的深度变体：合并为 6 带，按 q>>5 的 128 个桶校准概率，初始 e=0，p=clamp(q+trunc(e/4096),1,4095)，每位后 e+=4096×bit−q−trunc(e/4096)。每带重置，带内跨块保留。完整解码约束见 lab/src/camera08.hpp、fuji08.hpp、sensornet08.hpp；冻结的 flz 源码未更改。

## RARC1（Studio 07 历史规格，08 继续读写）

`archive` 和 `archive-*`、Studio 07 生成 JPEG 可见、独立解码的文件。旧 `pack*` 仍按原格式输出，不含文件系统记录。新版读取两种，旧程序不能还原 RARC1。当前输入、输出均不超过 96 MiB。只在 Windows 采集和回写文件信息，非 Windows 解码给出仅内容警告。

磁盘结构：**body | 原始文件名（UTF-8，无路径）| 120 B 固定尾**。尾部按以下偏移，小端整数：

| 偏移 | 类型 | 内容 |
|---:|---|---|
| 0 | 6 × u32 | kind、原片长度、可见 JPEG 长度、JPEG 在原片的偏移、文件名字节数、Windows 属性掩码 0x21 |
| 24 | 3 × u64 | 创建、最后写入、最后访问 FILETIME（自 1601-01-01 UTC 起的 100 ns 刻度） |
| 48 | 32 B | 完整原片 SHA-256 |
| 80 | 8 B | 52 41 52 43 01 0d 0a 1a |
| 88 | 32 B | 之前全部字节的 SHA-256，含文件名和时间；用于损坏检测，不是身份签名 |

- kind 0：body 为完整旧 CR2C 兼容码流，偏移字段置零。精调模式仍是 30。文件名后缀 .CR2C.JPG。
- kind 1/2：非 CR2 的 body 从最大合格的完整机内 JPEG 开始，其后为从原片去掉该区间后拼接的其余字节（1：zlib；2：原样）。解码时解开剩余字节，按原偏移插回 JPEG，然后核对长度与原片 SHA-256。未重采样，不重复保存这段 JPEG。原片名后追加 .RAWARC.JPG。检查容器标记和 JPEG 标记，要求三通道 8 位、长边至少 1024、短边至少 640、最多 6400 万像素；这不是完整机型解析器，不能保证每份 RAW 可用或机内预览达到传感器尺寸。无合适 JPEG 时拒绝，不另造缩略图。
- Windows 逐张先暂存并另起进程还原，比较原片字节、摘要、创建与修改时间及只读/存档位，重新读取源文件和归档后才无覆盖移入。还原用临时文件回写时间并回读，重命名后通过先前打开的句柄复位存档位并检查最终值。最后访问时间为快照，系统读取后可能变化，不计入持久一致性。目标盘不能精确表达时不报成功，遇到错误请检查目标文件并保留原片。
- 嵌入的文件名只用于展示和确定白名单扩展名，不作为写入路径；默认以 .restored. 另存。目录层级由队列映射，不属于单文件记录。不保存目录时间、ACL、所有者、ADS、扩展属性、隐藏/系统位、NTFS ChangeTime、文件 ID、硬链接关系或 XMP 边车。请留独立备份，禁止在归档图上写回标签。

## CR2C 实验格式 0x80000003 / 0x80000004

以下先写旧版模式 7。新实验模式 8–32 的差异见文末；新归档须保留新解码器。

该格式只用于实验。发布后请保留本版解码器与原始 CR2。稳定 v1/v2 的格式说明在随包 2.0 压缩包中。

## 原片重建

与 v2 相同，文件依次为标准 JPEG 前缀、zlib 外壳、传感器段和 124 字节页脚。JPEG 前缀由原机内 JPEG 的 SOI、CR2C 增加的 APP1、剩余的原 JPEG 至 EOI 组成。外壳是去掉原 JPEG 和 RAW 熵流后的其余 CR2 数据，RGB 预览做可逆差分。解码时去掉额外 APP1，恢复原 JPEG，按原偏移插回原 JPEG 和重新编码的 Canon SOF3 熵流。页脚保留原始填充位、重建长度与两种哈希。试解码不一致时禁止交付成品。

**Studio 06 写入流程，不改变文件格式。** 所有 pack 模式先写同卷暂存文件并读回，独立进程以普通 unpack 路径从该文件恢复。逐字节比较完整 CR2、核对长度及两份 SHA-256，重读暂存文件和源文件确认未变，再以不替换现有目标的方式提交。命令行收到 STAGE restore、STAGE compare 后，只有正常退出并有 PROOF … cmp=PASS 才算通过。PROOF 中 archive_sha256 是**包括完整页脚**的文件摘要，区别于页脚内存储的摘要。界面可导出的 JSON 是当次核验记录，不写入归档，也不是恢复依赖。

页脚为 8 字节魔数 `43 52 32 43 0D 0A 1A 0A`，13 个小端无符号 32 位字段，原 CR2 的 SHA-256 和归档最后 32 字节之前的 SHA-256。字段的顺序沿用 v2。

| 字段 | 含义 |
|---|---|
| ver, mode | 实验版 0x80000003 和模式 7，须成对使用 |
| orig, app | CR2 原长与新增 APP1 的长度 |
| jpos, jlen | 原 CR2 中的 JPEG 偏移和长度 |
| rpos, rlen | 原 CR2 中的原始扫描熵流偏移和长度 |
| tpos, tlen | RGB 预览在去掉机内 JPEG 的外壳中的偏移和长度 |
| pad, shell, packed | 原扫描填充信息、未压缩和压缩外壳长度 |

## 模式 7 的传感器段

所有显式整数均为小端 u32。开头四个整数沿用 v2 的 header、ns、sw、last，保存 Canon JPEG 头长度和切片布局。接着是绿色对角线选择 0 或 1，然后是 24 组长度字段和紧随该字段的相应 rANS 字节串。长度不含自身。最后一组紧接页脚。分带起始行是 `2 * floor((height/2) * i / 24)`，i 从 0 到 24，第 24 项为终点。仅在全尺寸 5D3 的 5920 × 3950 上验证。缩小 RAW 可能走不重编传感器的旧版模式 0，须检查实际输出模式。

概率模型固定为随包 FLZ 2.2 的 sensor_coding.hpp 和 sensor_network.hpp，权重直接编入解码器。物理行序、逐带独立，初始化 SensorLayout 时只设置宽高、networks=true、green_diagonal。每带调用相同的 code_band，按先后顺序得到二值事件和 q=Pr(1)×4096 的整数表示。q 范围为 1 至 4095。零的区间是 [0,4096−q)，一的区间是 [4096−q,4096)。编码器暂存事件，按逆序用 2.0 的字节 rANS 单状态写入。解码器正序用相同已解码上下文重算 q，按状态低 12 位选择事件并做逆运算，带结束要求耗尽字节且状态复原。实现以 lab/src/neural.hpp 和 codec.hpp 为准。VNNI 转换脚本只调整整数点积实现，不能更改码流含义。

原版 FLZ 程序不能解码模式 7。旧 CR2C 解码器也应拒绝此版本。全文件 SHA-256 只能发现内容改变，不代表来源可信。仅处理可信文件。JPEG 预览可见不能证明尾部存在或完整。

## LAB4（0x80000004）

只适用于已验证的 5D Mark III 全幅 RAW 结构，非相机通用标准。沿用 124 字节页脚、APP1、SOF3 头、切片布局和两个 SHA-256。拒绝未知的版本/模式组合。无外置预测文件。裸 JPEG 与归档外观可相同，不能互换。

从 11 开始，`jlen` 表示**实际写出的 JPEG 长度（不含附加 APP1）**，原 JPEG 长度为 `orig-rlen-shell`。EOI 后有 `u32 n`，再跟 n 字节恢复信息；两者计入 packed。n=0 表示原样保存，否则依次为 1 字节原填充值和原 DHT 段。编码器先试逆转、整段比较，不改变量化表、采样、尺寸或系数。基线重编码遍历 DC 差和 AC 游程/幅值；28–30 还可采用 SOF2 单分量扫描、完整位精度、谱选择和 EOBRUN，按原 MCU 顺序重建基线。29/30 在每个分量的 AC 边界 0,1,2,3,5,9,14,20,27,35,48,63 上，以含表、扫描头、填充和转义的实际字节为边权取最短路，再和顺序 JPEG 比较。只支持特定 5D3 4:2:2 布局；不适用时尝试原样保留，依赖该布局的预测模式可拒绝输入。

外壳（扣除 JPEG 恢复信息后）：

- 8：沿用 v2 可逆差分 + zlib。
- 9–29：每通道两个小端 32 位有符号数（斜率 Q24、截距 Q10），后接包含 RGB 模 65536 残差的 zlib 数据。参考量为 10×10 RAW 块的同色和，23 改用 JPEG 导出的色值和。
- 30–32：u32 负载长度、RGB 负载、去掉 RGB 条带后的 zlib 数据。负载为三对 32 位 Q10 增益及偏置、48 个上下文各两个 u16 频数（第三个由 4096 减得）、u32 转义字节数、u16 转义原值及 rANS 流。按通道和预测小数部分选择上下文；预测中限幅不改变实际数据。详见 `lab/src/fraction.hpp`。tpos、tlen、shell 均对应复原后外壳。

传感器段的 header/ns/sw/last 后，按下表选择解码路径。表中命令省略 `pack-` 前缀。

| 模式 | 命令 | 区别 |
|---|---|---|
| 8 | fit / iso | RGGB 四相各 u32 斜率 Q12 和方差底 Q4；物理行序、整数噪声尺度、8 带。两种编码使用相同解码器 |
| 9 / 10 | rgb / compact | NN 或 8 带线性预测，无 JPEG 重写 |
| 11 / 12 | huff / rapid | 同上，另尝试顺序 Huffman 重写 |
| 13 / 14 / 15 / 16 | count / count-range / nn-range / small | FLZ 计数+rANS、计数+范围、网络+范围、网络+分块 rANS。16 每 2^18 事件重启 rANS，块前 u32 长度，带内模型不断开 |
| 17–22 | plane / green / color / rct / context / low | 8 个偶数行对齐带，各带 u32 长度，G1/G2/R/B 平面、联合绿、跨色、整数提升、残差上下文、低位首位表。20 保存 G 均值、G2−G1、R/B 减均值，逆序还原 |
| 23 | jrgb | JPEG → RGB 外壳对照，线性传感器预测 |
| 24 / 25 | guide / guide-fast | JPEG 亮度高通，4×16 个 u16 增益，网络或线性编码 |
| 26 / 27 | prism / chroma | 亮度 / 含色度 FIR + 网络 |
| 28 / 29 | spectral / archive | 亮度 FIR + 网络，固定或自适应渐进扫描 |
| 30 / 31 | max、refine-base、refine / balanced | 亮度 FIR + 网络，自适应扫描或仅顺序 Huffman，分数 RGB 模型。refine 两档按两端亮度插值联合拟合，用 ISO 噪声尺度进行两轮残差重加权，存储和解码同 30 |
| 32 | swift | 高通、线性、顺序 Huffman、分数 RGB 模型 |

24–32 在参考 JPEG 上使用固定整数 IDCT，不依赖系统显示解码器；存储坐标偏移 (140,96)，不旋转，边缘留原值。26–31 的 FIR 在传感器四个头字段后存放 4×8×12 个 Q8 权重（u16 减 32768），其他高通模式同位置存增益。预测量只在 14 位环上相减/加回。解码次序：校验尾部 → 复原相机 JPEG → 外壳解压 → 由 JPEG 重算引导并还原 Bayer → 恢复 RGB → 按原样重编 SOF3 → 拼接并核对原片哈希。网络路径仍为 24 带，线程数不改变分带。

`pack-refine-base` 对应 63f7a33 的 `pack-refine`。现行 `pack-refine` 只在 RGB 条带编码超过每通道每像素 1 bit 时额外试一次中间调拟合：以 14809 的 3/4 为拟合上界，残差容差依次为 65536、512、64、8、2。比较两个包含增益、频率、转义值和 rANS 终态的完整条带，严格更短才换。阈值只控制回归样本和搜索成本；任何像素都需精确还原。沿用模式 30 的整数增益和偏置字段，无需模型选择位、外部参数或新解码器。

`pack-raster` 与 `pack-freq` 只选择现有 v2 模式 2 的编码策略，不改变表布局或解码语义。`jpeg-jxl` / `jpeg-restore` 只用于独立 JPEG 原码流实验，并非 CR2C 归档。
