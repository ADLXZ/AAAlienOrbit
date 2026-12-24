<p align="center">
  <img src="assets/alien  1.jpg" width="200" alt="AAAlienOrbit">
</p>

<h1 align="center">AAAlienOrbit</h1>

<p align="center">
  A little alien that listens to music with you. 👽
</p>

<p align="center">
  <a href="#中文介绍">简体中文</a> ·
  <a href="#english">English</a>
</p>

<p align="center">
  Windows 11 · Python · v0.7.7
</p>

---

# 中文介绍

一个听歌的桌面小外星人。👽

AAAlienOrbit 是一款为 Windows 设计的轻量级 Bilibili 桌面播放组件。

灵感来源于我平时喜欢在学习、画画和工作时听 B 站的长视频歌单，却总是不小心关掉浏览器页面。

于是，我决定让一只小外星人替我保管这些歌单。

## 🪐 使用预览

<p align="center">
  <img src="assets/or.png" width="20%">
  <img src="assets/playlist.png" width="40%">
</p>

## 🌸 Add-ons · 补充包

### [AAAlienBloom](https://github.com/ADLXZ/AAAlienBloom)

给你的小外星人别上一朵花，解锁翻译功能。

An optional translation add-on for AAAlienOrbit.

[🌸 Get AAAlienBloom](https://github.com/ADLXZ/AAAlienBloom)

## ✨ 功能特色

- **桌面悬浮** — 无边框透明窗口，可以自由拖动。
- **玻璃质感** — 果冻外星人与半透明玻璃歌条。
- **音乐律动** — 粉色光环随声音节奏产生波动。
- **桌宠互动** — 呼吸、眨眼、休眠以及拖拽时的果冻回弹。
- **滚轮歌单** — 最多同时展示五首歌曲，滚动即可切换。
- **快速收藏** — 粘贴 Bilibili 视频链接，自动获取标题、封面和时长。
- **进度记忆** — 保存播放进度，适合数小时的长视频歌单。
- **本地存储** — 歌单和登录数据保存在本地。

## 🎮 操作方式

| 操作 | 功能 |
| --- | --- |
| 单击外星人 | 展开 / 收起歌单 |
| 双击外星人 | 播放 / 暂停 |
| 长按拖动 | 移动外星人 |
| 在外星人上滚动鼠标滚轮 | 调节音量 |
| 在歌单上滚动鼠标滚轮 | 切换歌曲 |
| 右键外星人 | 打开功能菜单 |
| 系统托盘 | 恢复隐藏的外星人 |

## 🚀 如何运行

### 环境要求

- Windows 11
- Python 3.14（包含 Tkinter）
- Windows PowerShell（支持 WPF）
- Microsoft Edge WebView2 Runtime

无需额外安装 pip 依赖包。

当前版本还需要以下两个 DLL 文件：

- `Microsoft.Web.WebView2.Core.dll`
- `Microsoft.Web.WebView2.WinForms.dll`

默认读取路径为：

```text
%ProgramFiles%\Microsoft Office\root\Office16\ADDINS\Microsoft Power Query for Excel Integrated\bin
```

> [!NOTE]
> 当前版本仍处于开发阶段，仅安装 WebView2 Runtime
> 可能不足以运行播放器。缺少上述 DLL 文件时，播放功能可能无法正常使用。

### 启动方式

下载并解压完整项目，确保 `assets` 文件夹与 `main.py` 位于同一目录下。

双击 `Start.cmd`，或在终端运行：

```bash
python main.py
```

首次使用时，右键点击外星人，选择登录 Bilibili，
然后添加你喜欢的视频链接即可。

## 🔒 隐私说明

歌单、封面缓存、播放记录及登录数据均保存在本地：

```text
%LOCALAPPDATA%\OrbitPlaylist
```

请勿将该目录上传至公开仓库。

本项目通过 WebView2 使用 Bilibili 官方网页，相关登录要求及播放限制由 Bilibili 决定。

---

# English

A little desktop alien that listens to music with you. 👽

AAAlienOrbit is a lightweight floating Bilibili playlist widget designed for Windows.

I love listening to hours-long playlists on Bilibili while studying, drawing, or working, but I always end up accidentally closing the browser tab.

So I decided to let a little alien take care of my playlists for me.

## ✨ Features

- **Floating Widget** — A frameless, transparent window that you can freely drag around your desktop.
- **Glass Aesthetic** — A jelly-like alien with translucent glass playlist cards.
- **Audio-Reactive Halo** — A pink halo that moves with the rhythm of the sound.
- **Desktop Pet** — Breathing, blinking, sleeping, and a jelly-like bounce when dragged.
- **Playlist Carousel** — Display up to five tracks at once and scroll to switch between them.
- **Quick Save** — Paste a Bilibili video link to automatically retrieve its title, thumbnail, and duration.
- **Playback Memory** — Resume where you left off, even with hours-long playlists.
- **Local Storage** — Playlists and login data are stored locally.

## 🎮 Controls

| Gesture | Action |
| --- | --- |
| Click the alien | Expand / Collapse the playlist |
| Double-click the alien | Play / Pause |
| Click and drag | Move the alien |
| Scroll over the alien | Adjust volume |
| Scroll over the playlist | Switch tracks |
| Right-click the alien | Open the context menu |
| System tray | Restore the hidden alien |

## 🚀 Getting Started

### Requirements

- Windows 11
- Python 3.14 (with Tkinter)
- Windows PowerShell (with WPF support)
- Microsoft Edge WebView2 Runtime

No additional pip packages are required.

The current version also requires the following DLL files:

- `Microsoft.Web.WebView2.Core.dll`
- `Microsoft.Web.WebView2.WinForms.dll`

The default directory is:

```text
%ProgramFiles%\Microsoft Office\root\Office16\ADDINS\Microsoft Power Query for Excel Integrated\bin
```

> [!NOTE]
> This project is still under development. Installing the WebView2 Runtime alone
> may not be sufficient. Playback may fail if the required DLL files are missing.

### Launch

Download and extract the entire project. Make sure the `assets` folder is in the same directory as `main.py`.

Double-click `Start.cmd` or run the following command in your terminal:

```bash
python main.py
```

When using AAAlienOrbit for the first time, right-click the alien,
sign in to Bilibili, and add your favorite video links.

The current interface is in Simplified Chinese.

## 🔒 Privacy

Playlists, cached thumbnails, playback history, and login data are stored locally in:

```text
%LOCALAPPDATA%\OrbitPlaylist
```

Please do not upload this directory to a public repository.

This project uses the official Bilibili website through WebView2. Bilibili's login requirements and playback restrictions apply.

---

<p align="center">
  Made with 💚 by <a href="https://github.com/ADLXZ">ADLXZ</a>
</p>

<p align="center">
  <sub>Independent project, unaffiliated with Bilibili.</sub>
</p>
