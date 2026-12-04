# 官方资源索引（核实日期：2026-11-26）

## 一、官网总入口

### 中国（中文，优先）

- 三菱电机自动化（中国）官网首页：https://www.mitsubishielectric-fa.cn/site/
  - 备用入口：https://www.mitsubishielectric-fa.cn/
- 可编程控制器 MELSEC 产品页：https://www.mitsubishielectric-fa.cn/products/cnt/plc/index.html
- 工程软件（GX Works / MELSOFT）页：https://www.mitsubishielectric-fa.cn/products/cnt/plceng/items/index.html
- 服务支持 —— e-Learning：https://www.mitsubishielectric-fa.cn/site/support-e-learning-lessons
- 服务支持 —— FAQ：https://www.mitsubishielectric-fa.cn/site/support-faq
- 资料中心 —— 手册检索：https://www.mitsubishielectric-fa.cn/site/file-manual?catalog=1913&category=1930
- 资料中心 —— 软件下载：https://www.mitsubishielectric-fa.cn/site/file-software-detail?id=16
- 培训证书查询：https://www.mitsubishielectric-fa.cn/site/support-e-learning-query

### 全球 / 日本

- 三菱电机 FA 全球官网：https://www.mitsubishielectric.com/fa/
- 全球 MELSEC PLC 产品总页：https://www.mitsubishielectric.com/fa/products/cnt/plc/
- MELSEC iQ-F：https://www.mitsubishielectric.com/fa/products/cnt/plcf/items/
- MELSEC iQ-R：https://www.mitsubishielectric.com/fa/products/cnt/plcr/items/
- MELSEC-Q：https://www.mitsubishielectric.com/fa/products/cnt/plcq/items/
- MELSEC-L：https://www.mitsubishielectric.com/fa/products/cnt/plcl/items/
- MELSEC-F / FX 系列：https://www.mitsubishielectric.com/fa/products/cnt/plc_fx/items/
- 全球手册更新页：https://www.mitsubishielectric.com/fa/products/update/manual.html
- 日本 FA 官网：https://www.mitsubishielectric.co.jp/fa/
- 三菱电机集团全球站：https://www.mitsubishielectric.com/

### 识别口径

`mitsubishielectric-fa.cn`、`mitsubishielectric.com`、`mitsubishielectric.co.jp` 及其官方子域才是官网；CSDN、百度经验、elecfans 等不是官方来源，只作线索。

## 二、来源优先级

回答具体参数时：**本机 e-Manual 手册库（可查页码）** > 官方手册/e-Manual 网站 > 本机 PDF 手册 > 官方 e-Learning > GitHub README > 中文博客。博客与论坛只作排错线索。

判据的「依据」一栏能写页码就写页码：`--search` 命中后把手册号 + 段 URL 一起记下，比写「官方手册与多个来源一致」强——后者没法核对。

## 三、e-Learning 免费课程

- 中国官网 e-Learning 入口：https://www.mitsubishielectric-fa.cn/site/support-online-products
- iQ-F 系列 PLC 实践课程（教材 M130《iQ-F 系列 PLC 编程实践篇》）：https://www.mitsubishielectric-fa.cn/site/support-online-lesson-detail?id=88
  - 大纲：iQ-F 概述 → 硬件与地址 → GX Works3 操作 → 软元件/指令 → 高速处理 → 内置模拟量 → 内置定位 → FB/标签 → 内置以太网 → 串行通信。
- SLMP 协议连接控制课程：https://www.mitsubishielectric-fa.cn/site/support-online-lesson-detail?id=390
- FX5U Modbus/TCP 通信课程：https://www.mitsubishielectric-fa.cn/site/support-online-lesson-detail?id=331
- 日本 FA e-Learning：https://fa-site.mitsubishielectric.co.jp/fa/learn/el/eln/index.html

## 四、软件与安装

- GX Works3 软件下载（中国官网，当前 1.130L，约 3.7GB，2026-11-04）：https://www.mitsubishielectric-fa.cn/site/file-software-detail?id=16
- GX Works3 安装说明 PDF：https://www.mitsubishielectric.com/dl/fa/document/manual/plc/bcn-p5999-0391/bcnp59990391x.pdf
  - Windows 11 或 Win10 1607+；.NET Framework 4.8；安装需 22GB 以上空闲空间。
- Windows 11 兼容 FAQ（1.085P 起）：https://fa-faq.mitsubishielectric.com/faq/show/40025
- 本机实测：GX Works3 `1.130L`、GX Works2 `1.635M`，均装在 `C:/Program Files (x86)/MELSOFT/`；GX Simulator2/3 已安装。
  - **这两个版本号可复跑**：注册表 `HKLM\SOFTWARE\WOW6432Node\Mitsubishi\SWnDN-GPPW3`（GX Works2 是 `SWnDN-GPPW2`）下的 `CurrentVersion` 里，`MajorVersion`.`MinorVersion` 就是它们，`evals/test_package_check.py` 的 `InstalledVersionClaimTests` 每次回归都拿它比对一遍。
  - 完整 build 号（`1.130.04600` / `1.635.00001`）**只在「关于」对话框里，注册表没有**，所以它不在判据射程内。

## 五、手册

- **本机 e-Manual 手册库（97 本，可查页码）**：GX Works3 装的手册正文就存在本地，
  `.msql` 是标准 SQLite，用 `scripts/manual_index.py` 直接检索——**这是本机唯一能
  逐字核对的官方来源**。用法、边界与已知口径不一致见 `references/manual-library.md`。
- 日本官网手册检索：https://www.mitsubishielectric.co.jp/fa/download/search.page?kisyu=%2Fplcf&mode=manual
- 美国官网资料下载：https://org2-us.mitsubishielectric.com/fa/products/faspec/download.page
- 关键手册号（**反引号里 = 本机能打开的书号**；正文里不带反引号的是官方书号，
  本机不一定有，没有的会明写「本机没有」）：
  - FX5S/FX5UJ/FX5U/FX5UC 用户手册（硬件）：SH-082452 —— **本机没有**（端子接线、
    规格这类内容只能查官网 PDF；本机的 `JY997D58701-AA` 是应用篇，不是硬件篇）
  - FX5 编程手册（指令、标准 FUN/FB 篇）：JY997D55801（本机 `JY997D58901-Y`，2025-10 版）
  - FX5 用户手册（应用篇）：本机 `JY997D58701-AA`（日文 `JY997D54301-AA` / 英文 `JY997D55401-AC`）
  - FX5 用户手册（通信）：SH-082625（2026 年起整合旧"以太网通信篇/SLMP篇"）——
    **本机没有**；端口号那类问题本机能核的是 `JY997D65001-S`（Ethernet/EtherNet/IP/
    CC-Link IE FB 参考）与 `JY997D58901-Y`（编程手册）
  - GX Works3 操作手册：SH-081214（日）/ SH-081215ENG（英）/ 本机 `SH081271CHN-AR`（中文）
- 内置以太网支持协议与连接数：https://sg.mitsubishielectric.com/fa/products/cnt/plcf/pmerit/communication/ethernet.html
  - FX5U 内置：MELSOFT、SLMP server（3E/1E）、Socket、预定义协议、FTP、MODBUS/TCP、SNTP、Web server、简单 CPU 通信，共 8 连接（部分功能不计入）。
