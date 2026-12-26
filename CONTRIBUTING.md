# Contributing to Rawfold

## Report a compression issue

Start with **••• → 反馈压缩效果…** after archiving. Review the exported Markdown before sharing. If comfortable, add the camera model, recording mode, bit depth, preset, app version and build. State what you expected, what happened and whether verification passed. A small or negative saving is different from an integrity failure.

**Do not attach originals, archives, previews, XMP, private verification JSON or identifying paths.** For a verification failure, keep both the original and the archive. Do not recycle or overwrite either.

To convert a local v3 receipt without opening any photos:

```powershell
python -B -X utf8 skills/rawfold-report/scripts/rawfold_feedback.py receipt.json --out feedback.md
```

The [optional Codex skill](skills/rawfold-report/SKILL.md) prepares a draft only. It never sends a report.

## Changes

- Run the [offline checks](docs/BUILD.md#offline-checks) and test the affected workflow on disposable copies. Do not commit local photos, build outputs, credentials or personal reports.
- Keep old archives decodable. Document new stream semantics in [the format notes](FORMAT-LAB.md) and give them a distinguishable version or mode.
- For compression claims, record camera modes and sample sizes. Use the same inputs for at least three paired rounds. Count the complete archive and report skipped or rejected files separately. Verify independent restores by bytes and SHA-256. A preview is not a restore test.
- Describe the Windows version, CPU and codec path for performance results. Keep comparisons of compressed and uncompressed camera files separate.

## 中文

压缩效果不理想时，请通过「••• → 反馈压缩效果…」保存并检查脱敏 Markdown。可另写机型、记录模式、位深、档位、版本、构建号与核验状态。请勿附上原片、归档、预览、XMP、完整 JSON 或私人路径。若还原或核验失败，保留原片和归档两者，不要覆盖或移入回收站。

提交改动前请完成[离线检查](docs/BUILD.md#offline-checks)，并使用副本验证实际工作流。不要破坏旧归档解码。涉及压缩率时使用相同样本至少三轮配对，计入完整归档，报告拒绝项，并独立解压比对字节与 SHA-256。
