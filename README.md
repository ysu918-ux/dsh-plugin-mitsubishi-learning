# dsh-plugin-mitsubishi-learning

为 DeepSeek Harness 装入 mitsubishi-plc-learning 技能：三菱 MELSEC PLC 学习与工程辅导——FX3U/FX5U/iQ-F/iQ-R、GX Works2/3、梯形图、MC/SLMP 通信、定位控制及纯本地工具。Windows 平台。

## 收录声明

本项目授权 [DSH Plugin](https://dsh-plugin.org/) 收录本仓库，并在该站展示插件信息。

## 安装

```bash
dsh plugin --profile web add dsh-plugin-mitsubishi-learning
# 或本地目录安装：Plugins > Add plugin > 选择本目录
```

安装后重启 dsh web，让助手加载技能即可使用。技能通过 customSkillDirs 挂载，全局可用。

## 技能内容

- FX3U / FX5U / iQ-F / iQ-R / GX Works / MC-SLMP
- 六阶段学习路径、本地工程/资料库索引、纯本地离线工具
- 详细判据、硬数字与边界见技能包内 references/

## 限制

- 仅 Windows；部分工具依赖本机安装的对应编程软件。
- 纯本地、免付费、无云服务。

## 来源与许可

技能包由社区用户整理，MIT 许可。
