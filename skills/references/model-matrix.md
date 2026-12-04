# 机型能力矩阵

> 本文件由 `python scripts/model_matrix.py --render` 生成，**不要手改**；改 `references/model-matrix.json` 再重新渲染。
> 只收三菱官方产品页 / 官方 FAQ / **本机 e-Manual 正文**能直接引的事实。标「未列出」表示该来源没写这一项，**不等于没有**——不要拿缺省当否定证据。同一个字段可能有两个口径（如「程序容量」的出厂默认值与可设上限）：格子里写 `64000 步（默认，可设上限 128000 步）`，带 `※` 的格子把附注条件写在表下。
> 数据取回：2026-11-28；2026-11-29 复核 FX5U/FX5UC 程序容量与 iQ-R I/O 点数口径；2026-11-29 补 R00CPU / R01CPU / R02CPU（程序容量见 SH082489CHN-H 0A000，软元件范围见 SH081316CHN-S 0D000，SD 槽与 I/O 点数见产品页） ｜ 来源清单见文末。

## iQ-F（FX5U / FX5UC / FX5UJ / FX5S）

| 项目 | FX5U | FX5UC | FX5UJ | FX5S |
| --- | --- | --- | --- | --- |
| 工程软件 | GX Works3 | GX Works3 | GX Works3 | GX Works3 |
| 程序容量 | 64000 步（默认，可设上限 128000 步）※ | 64000 步（默认，可设上限 128000 步）※ | 48K 步 | 48K 步 |
| CPU 本体点数 | 32 / 64 / 80 点 | 32 / 64 / 96 点 | 24 / 40 / 60 点 | 30 / 40 / 60 点 |
| 内置模拟量 | A/D 2ch 12 位 + D/A 1ch 12 位 | 未列出 | 未列出 | 未列出 |
| 内置 SD 槽 | 有（最大 16GB） | 有（最大 16GB） | 有（最大 16GB） | 无内置槽；数据记录需 FX5-SDCD + SD 卡 |
| 内置 RS-485 | 有 | 有 | 未列出 | 未列出 |
| 内置 USB | 未列出 | 未列出 | Mini-B（最大 12 Mbps） | Mini-B（最大 12 Mbps） |
| 内置定位 | 4 轴 200 kHz 脉冲输出 | 4 轴 200 kHz 脉冲输出 | 3 轴 200 kHz 脉冲输出 | 4 轴 100 kHz 脉冲输出 |
| 内置高速计数 | 最大 8ch 200 kHz（FX5U-32M：6ch 200 kHz + 2ch 10 kHz） | 最大 8ch 200 kHz（FX5UC-32M：6ch 200 kHz + 2ch 10 kHz） | 4ch 200 kHz + 4ch 10 kHz | 4ch 100 kHz + 4ch 10 kHz |
| 内置以太网 | 10BASE-T / 100BASE-TX | 10BASE-T / 100BASE-TX | 10BASE-T / 100BASE-TX | 10BASE-T / 100BASE-TX |
| SLMP 帧型 | 3E / 1E | 3E / 1E | 3E / 1E | 3E / 1E |
| 以太网连接数 | 8（MELSOFT 首台不计入） | 8（MELSOFT 首台不计入） | 8（MELSOFT 首台不计入） | 8（MELSOFT 首台不计入） |

## iQ-R（R00CPU / R01CPU / R02CPU / R04CPU / R08CPU / R16CPU / R32CPU / R120CPU）

| 项目 | R00CPU | R01CPU | R02CPU | R04CPU | R08CPU | R16CPU | R32CPU | R120CPU |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 工程软件 | GX Works3 | GX Works3 | GX Works3 | GX Works3 | GX Works3 | GX Works3 | GX Works3 | GX Works3 |
| 程序容量 | 10K 步 | 15K 步 | 20K 步 | 40K 步 | 80K 步 | 160K 步 | 320K 步 | 1200K 步 |
| 内置 SD 槽 | 无（不支持 SD 存储卡；也不支持扩展 SRAM 卡盒与数据记录） | 有 | 有 | 有 | 有 | 有 | 有 | 有 |
| 内置以太网 | 100BASE-TX / 10BASE-T | 100BASE-TX / 10BASE-T | 100BASE-TX / 10BASE-T | 100BASE-TX / 10BASE-T | 100BASE-TX / 10BASE-T | 100BASE-TX / 10BASE-T | 100BASE-TX / 10BASE-T | 100BASE-TX / 10BASE-T |
| I/O 点数（X/Y） | 4096※ | 4096※ | 4096※ | 4096※ | 4096※ | 4096※ | 4096※ | 4096※ |

### 带 `※` 的值：条件

- 程序容量（FX5U / FX5UC）：需固件 ≥1.100，且执行时间变长；产品页的 128k steps 是可设上限，不是出厂容量
- I/O 点数（X/Y）（R00CPU / R01CPU / R02CPU / R04CPU / R08CPU / R16CPU / R32CPU / R120CPU）：物理 I/O 点数，不是 X/Y 上限；软元件范围分两档：R00–R02 是 X0～X1FFF / Y0～Y1FFF，R04 及以上是 X0～X2FFF / Y0～Y2FFF（SH081316CHN-S 0D000）

### 标「未列出」的原因

- `FX5UC` / 内置模拟量：产品页 FX5UC 段未列出内置模拟量
- `FX5UJ` / 内置模拟量：产品页 FX5UJ 段未列出内置模拟量
- `FX5S` / 内置模拟量：产品页 FX5S 段未列出内置模拟量
- `FX5UJ` / 内置 RS-485：产品页 FX5UJ 段未列出 RS-485
- `FX5S` / 内置 RS-485：产品页 FX5S 段未列出 RS-485
- `FX5U` / 内置 USB：产品页 FX5U 段未列出 USB 端口
- `FX5UC` / 内置 USB：产品页 FX5UC 段未列出 USB 端口

## 来源

- `iqf-cpu` — MELSEC iQ-F series CPU module（产品规格页，FX5U / FX5UC / FX5UJ / FX5S 四段） — <https://sg.mitsubishielectric.com/fa/products/cnt/plcf/pmerit/cpu/index.html>
- `iqf-eth` — MELSEC iQ-F series Ethernet（SLMP server 3E/1E、连接数） — <https://sg.mitsubishielectric.com/fa/products/cnt/plcf/pmerit/communication/ethernet.html>
- `faq-39333` — FAQ 39333：FX5S CPU module 使用数据记录功能需要 FX5-SDCD 与 SD 卡 — <https://fa-faq.mitsubishielectric.com/faq/show/39333>
- `iqr-cpu` — MELSEC iQ-R series Programmable controller CPU module specifications（程序容量、以太网端口、I/O 点数） — <https://www.mitsubishielectric.com/fa/products/cnt/plcr/pmerit/cpu/cpu.html>
- `fx5-manual` — MELSEC iQ-F FX5 用户手册（应用篇）3.2 程序容量设置：64000 步（默认）/ 128000 步（可设） — 本机 e-Manual `JY997D58701-AA` 页 `05001`
- `gxw3` — GX Works3 产品功能页（对应 iQ-R / iQ-F / iQ-L / MX） — <https://www.mitsubishielectric.com/fa/products/cnt/plceng/smerit/gx_works3/index.html>
- `iqr-manual` — MELSEC iQ-R 可编程控制器CPU模块用户手册 硬件规格（程序容量按机型：10K/15K/20K/40K/80K/160K/320K/1200K 步，括号内为字节数） — 本机 e-Manual `SH082489CHN-H` 页 `0A000`
