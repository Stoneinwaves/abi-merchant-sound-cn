# 行商听声悬浮窗｜暗区突围：无限国服适配

**MerchantSound CN — Field Merchant Audio Overlay for Arena Breakout: Infinite**

## Windows 一键下载 · 解压即用

**[⬇ 下载 v2.2.1 Windows 完整版 ZIP（约 63 MB）](https://github.com/Stoneinwaves/abi-merchant-sound-cn/releases/download/v2.2.1/MerchantSound-v2.2.1-Windows-Full.zip)**

1. 下载并解压整个 ZIP，保留 EXE 旁边的 `_internal` 文件夹。便携版自带运行依赖和参考音效，无需安装 Python 或另下音效库。
2. 双击 `MerchantSound-v2.2.1.exe`。程序启动后自动监听，悬浮窗在屏幕上方显示。
3. **暂停或恢复**：右键任务栏通知区域的「行商听声」托盘图标，点 **开始或停止监听**。同一菜单项可以来回切换。图标没显示时，点任务栏右下角的 **^** 展开。
4. **彻底关闭**：右键同一个托盘图标，点 **退出**。悬浮窗鼠标穿透，操作都在托盘菜单里。

## 技术与使用风险

- **音频**：使用 PyAudioWPatch 调用 Windows WASAPI 回环，采集默认播放设备的输出。游戏、音乐和语音等共用该设备的声音都可能被采集，识别在本机完成。NumPy、SciPy 和 SoundFile 用于音频处理、匹配和读取。
- **悬浮窗**：使用 Tk 和 Windows 窗口 API 实现透明、置顶和鼠标穿透，使用 pystray 和 Pillow 提供托盘图标。程序不截屏、不读写游戏内存、不注入游戏进程，也不模拟游戏按键。
- **素材与风险**：完整版带有游戏参考音效和中文参考名，具体来源见下方引用。本项目为非官方玩家工具，无法保证符合当前游戏规则或反作弊要求，也无法保证账号安全。请先了解游戏规则，自行决定是否使用并承担使用风险。匹配结果仅供参考。

听拿起声，也听放下声。把可能的金与大金按格数列在 Windows 浮窗里，1×1 放在最左侧，每种尺寸独占一列。

Match pickup and drop sounds locally, then see gold and red candidates by grid size in a click-through Windows overlay. Built for players on the mainland China server, with a Simplified Chinese interface and item names matched by ID.

## 国服适配做到哪一步

- **简体中文界面与中文候选名。** 参考名称通过物品 ID 对照游戏繁中词表，再转为简体。词表可以在本地修订，国服的实际名称尚未逐项核对。
- **拿起和放下双动作匹配。** 同组连续命中的两种动作可合并显示。绿色表示命中明确且该栏已知候选均为大金，红色表示其他大金候选。颜色不代表掉落概率。
- **打开即监听，透明浮窗置顶并穿透鼠标。** 支持通过托盘暂停、退出和导入录音。WASAPI 采集 Windows 默认播放设备输出，音乐、语音等其他声音也会进入监听。识别在本机运行，使用音频，不截屏、不读游戏内存。
- **参考库有版本范围。** 上游的候选分组来自国际服公开资料，国服更新后的物品池和实战识别率有待核对。欢迎通过 Issues 提交物品 ID、国服显示名和游戏版本。

## 从源码运行

安装 64 位 Python 3.12（含 Tk），在仓库目录打开 PowerShell。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe prepare_library.py demo
.\.venv\Scripts\python.exe merchant_sound.py
```

演示库使用合成声音。用托盘的「导入录音」打开 `音效库/samples/demo_pickup.wav` 或 `demo_drop.wav`，可体验本地匹配和浮窗显示。后续可双击 `启动.cmd` 启动。

### 接入真实参考库

如果手头已有原版行商听声的本地音效库，可把 `音效库` 整个目录复制到源码旁。也可以从下方引用中自行取得有权使用的文件，解压两个上游项目，然后用以下命令生成本地参考库。已有演示库时，请先把它移到别处。

```powershell
.\.venv\Scripts\python.exe prepare_library.py import "D:\资料\ABI-Merchant" "D:\资料\abi-merchant-helper" "D:\资料\zh-TW.json"
```

导入器读取 ABI-Merchant 的 `public/sounds`、ABI Merchant Helper 的 `library` 数据和 ABI Assets 的词表。它按上游动作名关联样本，跳过 ABI Merchant Helper 标记为禁用的样本。可在 `音效库/中文参考名.tsv` 按「物品 ID + Tab + 国服显示名」覆盖名称，重启程序后生效。

## Credits / 引用

| 来源 | 用途 |
| --- | --- |
| [ABI Builder · Field Merchant](https://abibuilder.com/merchant) | 上游行商候选物品、尺寸和稀有度的资料来源 |
| [DNAnge1/ABI-Merchant @ 4f21713](https://github.com/DNAnge1/ABI-Merchant/tree/4f21713c760c16f617c1f876e880e95096d628cd) | 上游 OGG 拿起和放下音效 |
| [neverh8me/abi-merchant-helper @ e79f5b6](https://github.com/neverh8me/abi-merchant-helper/tree/e79f5b6d66b476cec963c7d10187ca3266acc274) | WAV 样本、动作分组和行商候选数据。上游应用使用 GPL-3.0，其游戏素材不在该许可范围内 |
| [hexaov91/abi-assets @ 13c11fc](https://github.com/hexaov91/abi-assets/blob/13c11fca1d01a6aba377ffb9f798ed3190f18059/localization/game/zh-TW.json) | 游戏繁中词表，按物品 ID 对照后转为简体 |

此仓库的源码树提供独立的 Python 实现和本地导入工具。便携版作为 Release 附件提供，包含参考音效和词表。游戏音效、物品数据和词表归对应权利人所有。本项目为玩家自制，与游戏官方无关联。

## 权利反馈 / Rights inquiries

本项目由玩家制作，供交流和分享。如果权利人对本仓库的内容有异议，可通过 GitHub Issues 提供相关文件或页面链接，并简述涉及的权利。维护者会核实并处理，必要时更正或移除相关内容。请勿在公开 Issue 中提交身份证件等个人信息。

This is an unofficial fan project shared with the community. Rights holders can raise a concern through GitHub Issues by identifying the relevant file or page and briefly describing the issue. The maintainer will review the report and correct or remove the material as appropriate. Please keep personal documents out of public issues.

## English quick start

Run the Windows setup commands above, then use the system tray to import one of the generated demo WAV files. For game matching, supply your own local reference library via `prepare_library.py import`. The interface is in Simplified Chinese. Item labels use ID-matched localization and can be corrected locally. Exact mainland server wording and current loot pools still need in-game verification.
