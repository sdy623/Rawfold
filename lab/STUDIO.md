# Rawfold 0.1.0 · Build 19 · Lossless RAW compression / 相机 RAW 无损压缩归档

## English

**Build 19 · Batch controls:** Switching between RAW and archive queues preserves your pending filters and selections. Files added to a filtered or partially checked queue start unchecked. Review the count before starting. Space activates the focused control; zoom with Space when the preview or filmstrip has focus.

The progress bar counts processed files, including failures and skips. The verified count is separate. If the batch is incomplete, review the reason and choose **Retry**. Only unfinished items are selected. For archiving or restoring, choose a destination again and explicitly start. Existing files are never replaced. A partial batch cannot move originals to the Recycle Bin.

**CR3 since Build 18:** Supported 14-bit Canon CR3 stills use dedicated RAW or C-RAW compression. Keep the matching decoder. Build 17 can display the JPEG, but cannot restore these new packets. The camera's recording mode is preserved: archiving C-RAW cannot recover information discarded in the camera.

**Previews:** CR3 archives normally end in `.RAWARC.JPG`. Supported HDR captures end in `.RAWARC.HEIC` and retain the full camera HEVC tiles without transcoding. Studio needs Windows HEIF/HEVC support to display them, not to archive, verify or restore. [Benchmarks](../benchmarks/18/BENCHMARK.md)

**Language:** Open **••• → Language / 语言 → English** or **简体中文**. A fresh installation uses Simplified Chinese on Chinese Windows, English otherwise. Your choice is stored per user. The empty start screen switches immediately. If you have a queue or a report, the change applies on the next launch. Finish your batch and save any reports before closing.

1. **Archive**: drop a RAW folder or use **Add folder**. Check the count and XMP sidecars. Choose **Standard** for speed or **Maximum** for space, then **Choose folder** and **Archive**. The app test-restores each file and compares bytes, SHA-256, timestamps and supported flags before saving. Existing files are not overwritten.
2. **Details**: check skipped items, filter files, or double-click a photo for EXIF and the embedded preview. A working preview alone does not prove the archive can be restored.
3. **Verify**: drop archives to check recovery and embedded checksums without the original RAW. **Restore** saves the originals and any included XMPs to a chosen folder. Legacy CR2C archives have no Windows timestamps.
4. Keep originals and an independent backup. Treat archives as read-only. Never resave, rotate or tag them in place. Recycling is off by default and requires a second confirmation after the entire batch passes. XMP files stay in place.
5. **••• → Compression feedback** saves a local summary. Do not share the full verification JSON: it may contain private names and paths.

## 简体中文

**Build 19 · 批量操作：** 切换原片和归档队列时，分别保留待处理的筛选与勾选。已有筛选或只勾选了部分文件时，新追加的文件默认不勾选。开始前请核对张数。空格键操作当前聚焦的控件；仅在预览图或底片栏聚焦时切换缩放。

**界面语言：** 右上角 **••• → Language / 语言 → 简体中文** 或 **English**。首次打开按 Windows 显示语言选择（中文系统用简体中文，其他系统用英文），之后记住当前用户的选择。空队列可立即切换；已有队列或核验报告时下次启动生效。请先完成任务并保存报告。

Windows x64 · GNU GPL v3（GPL-3.0-only），当前为未签名的实验版本。单文件版可直接打开，运行时会临时展开；安装版仅安装至当前用户，便携 ZIP 请完整解压。请保留原片与独立备份。[Benchmark · English / 中文](../benchmarks/18/BENCHMARK.md)

## 反馈压缩效果

在「••• → 关于 Rawfold」查看版本、构建号和完整许可。若某一批压缩不理想，归档结束后选择「••• → 反馈压缩效果…」，先预览，再将 Markdown 保存到本机。仅汇总最近一批的格式、编码路径、数量和字节数；不包含原片、预览、文件名、路径、摘要、拍摄信息或错误原文。未核验的项目单列，不算进节省率。请自行复核后再决定是否分享。

可将导出的 Markdown 交给 Codex 的 $rawfold-report，或请它在本地读取「导出最近一批归档报告…」生成的 JSON，查找压缩率低、文件变大或回退到通用封装的原因。完整 JSON 含文件名等私人信息，请勿直接公开。入口不上传任何文件，也不自动报告。安装版和便携版的 Skills/rawfold-report/ 含完整技能。

## 大批量归档

想看大一点？右上角「••• → 放大概览文字」可切换小窗字号，不影响明细表格、筛选、压缩设置或当前任务。「减少动效」也在这里。界面里的中文、英文和数字统一使用随包的 Rawfold Sans。仅品牌字标使用 Inter。用户文件名中的其他字符由系统补足。程序不联网、不安装字体。

1. 打开 Rawfold。直接拖入一张或多张卡的文件夹，或按 **Ctrl+Shift+O** 添加文件夹，默认递归；可在导入前关闭“包含子文件夹”。Ctrl+O 可多选文件。文件夹按当前任务筛选原片或归档，不自动扫描图库。扫描可取消，不改动已排队的照片。手动混合选取的原片和归档在不同队列中。
2. **默认整批处理**。小窗显示来源、张数、原片大小和配对的 XMP 数量。继续拖入，或点「＋」追加文件夹或文件。在「保存位置」一行点击「选择文件夹」指定目录，不会立即开始。只有明确使用该按钮旁的下拉菜单，才会写在原文件旁。要更改、复制完整路径或撤销，点击已选路径。另存保留文件夹结构，重名的 DCIM 分为 DCIM 和 DCIM (2)。同名文件不覆盖，按卷检查空间。**请勿在处理时拔卡、移动或修改文件。**
3. **按需打开文件明细**。有同名文件时，概览保留本批总数并显示首个冲突文件名。点「将跳过」查看原因，或换个保存位置。Ctrl+F 搜索路径或名称，点勾选框或按 X 排除文件，Shift 连选，Ctrl+A 全选当前筛选，Ctrl+Shift+A 全部取消。只处理当前筛选中已勾选的照片，包括滚动区外的匹配项。零命中不会运行。「返回概览」收起清单并保留处理范围。清除筛选会重新纳入其他来源仍被勾选的照片。请核对右下角张数。
4. **高压缩**（默认）优先节省空间，**标准压缩**优先速度。均为无损，始终核对原片。支持的 EOS CR2、部分 14 位 Sony ARW、Nikon NEF 和 Fujifilm X-Trans RAF 自动选择合适的路径。**Build 18 新增**部分 14 位 Canon CR3 的 RAW、C-RAW 专用压缩，须保留配套解码器，Build 17 不能还原新包。C-RAW 还原到相机写出的文件，不会补回相机已舍弃的信号。只含通用格式时不显示无效的压缩级别。支持的 HDR 照片原样封装全尺寸 HEVC 瓦片，输出 `.RAWARC.HEIC`。Windows 的 HEIF/HEVC 组件仅用于显示，不影响归档、校验或还原。没有合适的预览时拒绝归档。原片与成品各限 96 MiB。压缩后，在本次队列核对实际产物大小和每张结果。
5. **点击“归档 N 张”**。已发现的冲突和无预览文件会跳过，未加载的预览问题也可能在运行时发现。每张先暂存，独立进程还原原片及边车，逐字节和 SHA-256 核对，比较文件时间和四个属性，再复查源和归档，无覆盖移入。单张失败不阻断后续项。“完成本张后停止”先完成本张。整批进度包含已经处理的失败项和跳过项，已验证张数单独显示。查看别的照片可暂离，点“跟随进度”返回。
6. 结果只统计本次范围。「打开文件夹」打开输出位置，「下一批」清空本批队列和目标，不删除文件。有遗漏时点「查看原因」定位到未完成项。主按钮「重试 N 张」只勾选未完成项，重新选择目标并确认才开始，已成功的项目不会自动再跑。重试前如需整批核验报告，请先导出。点「查看明细」，选中成功项可看「单张凭证」，双击状态也能看。节省率只统计成功项，分母包括随附 XMP。JSON 核验报告不会覆盖已有文件；切换后可从右上角 ••• 菜单导出最近一批，下一批归档完成或退出会清除内存记录。报告不是恢复依赖，也不代表今后归档一直完好。
7. “校验 N 份归档”把成功项放进校验队列，不会立即开始。**校验**完整解码并核对内置摘要，无需外部原片。**还原**另存为 `.restored.CR2`、`.restored.NEF` 等，带出归档时的 XMP。右上角 ••• → **导出机内预览**只生成普通 JPEG 或 HEIC，不能从它恢复原片。在各任务也可直接拖入归档目录。

## 边车归档和命名

- Windows 常规不区分大小写目录下，`IMG.NEF` 自动配对 `IMG.xmp`（含 .XMP）及 `IMG.NEF.xmp`。两种可同时存在。每个最大 16 MiB，不解析 XML，不改换行、BOM 或二进制字节。无需在文件选择框另选 XMP。单独拖入 XMP 不生成归档。未配对和其他编辑软件的目录、数据库、边车需要另行保存。
- 还原名由输出 RAW 决定：`IMG.restored.NEF` → `IMG.restored.xmp` 和 `IMG.restored.NEF.xmp`。不采用归档内的路径，不承诺还原扩展名大小写。两份同基名 RAW 可以各自保存同一份 XMP，但共用还原目录可能撞名，请分别选目录。任何目标已有文件，整组不覆盖。断电或卷故障可能留下暂存文件或先写入的边车，检查后再重试。
- 排队时比对边车集合、长度、创建与修改时间及属性；归档时再核原始字节和摘要。请在导入前保存编辑，在这批完成前暂停写入。以后对图库或外部 XMP 的修改不自动同步回归档。

## 本批原片与系统回收站

**默认保留。** 仅在 Windows 桌面端，如果整批 RAW 都可处理，归档前可从左下角「归档后保留原片」选择「整批验证后再确认移至回收站」。这只对本批有效，**不代表同意移动**。只处理部分原片、出现跳过或失败、停止归档、缺少完整凭证时，没有回收入口。

整批从独立还原、摘要和文件信息检查通过后，在完成页点「移至回收站…」，逐项核对路径（悬停显示全名）。确认有独立备份后才能决定是否移动。选「保留原片」、按 Esc、关闭窗口或直接进入下一批都不会移动文件。

- 确认后先复查整批，再逐张核对原片、归档和 XMP。仅尝试把本批 RAW 移至系统回收站，**不动 XMP、归档、其他文件或文件夹**。只支持本地固定盘普通文件。不处理网络路径、可移动盘、链接、只读或带额外数据流的原片。不要同时改名、移走文件、断开磁盘或清空回收站。
- 发现变化、文件被占用或回收失败会停止，没有永久删除的备用操作。不是整批原子事务：停止前已移入的文件仍在回收站，请核对数量和报告；无法确认时也请检查原位置与回收站。移入不等于立刻释放空间，回收站也不是备份。CLI、校验、还原和预览没有此模式。

## 时间与备份边界

- Rawfold 沿用 08 的 `archive*` 格式：CR2 输出 `.CR2C.JPG`，其他 RAW 通常追加 `.RAWARC.JPG`，部分 CR3 追加 `.RAWARC.HEIC`。文件内记录原始文件名、Windows 创建及最后写入时间、最后访问时间快照、只读、隐藏、存档和非内容索引位。校验和还原页可查看记录，时间用 UTC。文件名只作参考，重命名后不会按内部路径写盘。目标盘需支持原始时间精度；访问时间会随系统读取改变。系统识别的时间不是 EXIF 拍摄时间。
- 不包含父目录信息、ACL、所有者、另附数据流、系统位、ChangeTime、文件 ID、硬链接关系及其他扩展属性。程序不自动移除原片，不清理存储卡，不自动写回图库。**不能把通过当作删除唯一原片或格式化存储卡的许可。**
- 旧版归档仍可解压，不会凭空补出文件时间；旧解码器不能还原新格式。CLI 的 `pack*` 仅用于对照，仍生成无文件时间的旧格式。请为新归档保存配套解码程序。

**看图与核验是两件事。** 编码可以改写可见 JPEG 的熵码流，恢复的 CR2 内原 JPEG 仍逐字节相同。digiKam 可直接读归档。不要对归档直接写标签、裁切、旋转、优化 JPEG 或经会重编码的服务转存；这些操作可能丢掉恢复数据。评分放在数据库或单独备份的 XMP 边车中，操作后再次完整校验。请勿用实验归档替换唯一原片。

## 看图

打开「文件明细」，双击照片进入单张预览。直方图下方显示相机、镜头、焦距、光圈、快门和 ISO；照片下方显示拍摄时间（相机时间，不是文件创建时间）。点击 ⓘ 收起信息或按 F 进入专注模式，照片下方会保留参数摘要。窗口高度不足时，向下滚动右栏可查看全部参数。

查看归档时不需要原片。程序只读取机内预览或原始文件头中的有限字段，不会把 RAW 解到磁盘。部分镜头只记录规格而非型号，缺失项显示「—」。预览信息不能代替「完整校验」。

- 右上角 ••• → **导出机内预览** 可另存预览。首页底部「试用示例」载入随包 CC0 样例，优先 Nikon D750（RPU898），也支持仅有 Canon RPU771 的源码构建，不会立即写入。使用 Rawfold 还原 6D Mark II 单分片 CR2；旧版程序不一定支持。启动页是纯色拖放区。导入后，概览仅显示一张缩略图用于识别批次，点击「文件明细」再看其他文件。
- 点击底部胶片带或按 ← / → 切换。G 打开接触表，同时查看多张照片和 ISO，工具栏滑块调整缩略图大小，双击回到单张。Ctrl+L 切换照片与文件列表；Delete 仅从队列移除。胶片带可滚动。
- 在照片上按住鼠标左键拖动，放大镜显示该点的原尺寸机内预览。P 可固定开启，再按 P 关闭。
- 单张按 F 隐藏侧栏和队列，Esc 返回。双击照片、空格或 100% 打开原尺寸机内预览，按住鼠标拖动画面。显示的直方图从机内预览的缩放图采样，不是 RAW 曝光表。
- 右上角 ••• 菜单提供安全提示和“减少动效”。界面不需要浏览器，不保存照片历史。

## 离线自测与批处理

在程序目录打开 PowerShell：

```powershell
$p = Start-Process '.\Rawfold.exe' -ArgumentList '--self-test' -Wait -PassThru -WindowStyle Hidden
$p.ExitCode   # 应为 0，校验随包 CC0 样例、恢复、界面高压缩归档、报告、再次还原比对
.\bin\cr2c-lab.exe --capabilities
.\bin\cr2c-lab.exe archive 'D:\示例\原片.CR2' 'D:\示例\归档.CR2C.JPG'
.\bin\cr2c-lab.exe verify 'D:\示例\归档.CR2C.JPG'
.\bin\cr2c-lab.exe unpack 'D:\示例\归档.CR2C.JPG' 'D:\示例\恢复.CR2'
```

`bin` 中的 .cmd 可接收多文件拖放，使用通用核心；GUI 根据处理器与系统寄存器支持选 AVX2 / AVX-512 VNNI。不要在不支持的机器直接运行专用版。可设置环境变量 `CR2C_THREADS=8` 限制网络工作线程（1–24）；`CR2C_REDUCE_MOTION=1` 关闭按压过渡、标签下划线和压缩档位切换动效、预览淡入和进度过渡，也遵循 Windows 动效偏好。界面支持 Ctrl+O、Ctrl+Shift+O、Ctrl+F、X 与 Shift 连选。
