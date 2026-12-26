# Preview EXIF checks · 0.1.0, Build 16

Windows x64, Qt 6.12.1. The native codecs are unchanged from Build 15. This is a metadata and UI regression check, **not** a compression benchmark.

## Reference data

Matched each input by SHA-256: the ten [5D III files](../08/regression/runs.csv), [37 other-brand files](../08/inputs.csv) and [34 additional Canon files](../10/inputs.csv). The sample counts are 17 CR2, 27 CR3, 13 NEF, 12 ARW and 12 RAF. Checking a header does not imply that the recording mode can be archived.

- Compared camera model, lens model (otherwise lens specification), focal length, aperture, exposure time, ISO and original capture time with ExifTool. Compared the model without redundant make prefixes, normalized spaces and range dashes, and allowed 1% for reciprocal shutter display rounding.
- 564 available fields matched. RPU967.ARW had no usable lens, focal length or aperture; zeros and a placeholder lens name were displayed as missing.
- The bundled RPU898 archive has no EXIF in its JPEG prefix. From the archived Nikon header alone the viewer reported NIKON D750, a 35 mm f/1.8 lens specification, 35 mm, f/1.8, 1/30 s and ISO 100. Lens specifications do not identify a unique lens model.

## Checks

- `python -B tools/photo_exif_test.py -v`: six offline reader tests, including malformed input, both byte orders, JPEG APP0 before APP1, RARC1/2, missing values and a bounded inflate. These fixtures test parsing, not archive integrity.
- Five fresh Standard archives (RPU771, RPU2251, RPU1312, RPU4515 and RPU1681) matched their RAW inputs on all seven displayed fields and preview dimensions. Independent restore, byte comparison, SHA-256, file times and attribute checks passed.
- Native Qt at 150% scale: switched between the supplied Nikon and legacy Canon archives, verified the Nikon archive, checked the restore view, changed RAW selection, toggled the inspector and focus mode, and cleared the queue. At 1160 × 732 the Nikon verify view needed no scrolling. At 960 × 630 the image caption retained exposure data.
- Source, standalone and folder builds passed `--self-test`, including matching the legacy CR2C, restored original and fresh High archive. The two packaged runs left their temporary directories empty.

The reader only examines bounded header data. Unsupported layouts or absent tags may return partial information. A readable preview is not proof of a complete archive.

## 中文

81 张原片按清单核对 SHA-256 后，与 ExifTool 对照了 564 项有效字段。另有一张索尼样片缺少镜头、焦距和光圈，界面显示「—」。五种格式各新建一份标准压缩归档，拍摄信息与原片一致，独立还原、逐字节比对、摘要、文件时间及属性检查通过。单文件版和目录版均通过随包自测。拍摄信息只用于预览，不能代替完整校验。
