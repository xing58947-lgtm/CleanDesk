# CleanDesk · 桌面整理助手

给 Windows 用户的中文文件整理工具。选一个文件夹，预览每个文件将移到哪里，勾选后再确认。整理结果保存在原目录的「CleanDesk 归档」中，可按批次撤销。

**1.1.0-rc.2 发布候选版** · Windows 10 / 11 x64 · 本地运行，无需账号

**[下载 Windows 免安装版（ZIP）](https://github.com/xing58947-lgtm/CleanDesk/releases/download/v1.1.0-rc.2/CleanDesk-Windows-x64.zip)** · [版本说明与校验值](https://github.com/xing58947-lgtm/CleanDesk/releases/tag/v1.1.0-rc.2)

解压后打开 `CleanDesk.exe`，无需安装 Python。当前候选版未签名，建议先在示例桌面试用。

[下载源码 ZIP](https://github.com/xing58947-lgtm/CleanDesk/archive/refs/heads/main.zip) · [使用指南](docs/guide.md) · [反馈问题](https://github.com/xing58947-lgtm/CleanDesk/issues)

![课程学习模板下的示例桌面](docs/preview.png)

*图中使用了「课程学习」模板。首次启动默认按日常文件类型分类。*

## 第一次使用

1. 启动后先确认左上方显示「示例桌面」和「练习模式」。
2. 在「示例桌面」取消勾选「续航对比.svg」，点击「整理所选」并核对确认框。打开目录，查看其余 7 个文件的去向。
3. 点击「撤销上次」，确认 7 个文件都已回到原位。熟悉流程后再切换到自己的桌面。

## 还能做什么

| 场景 | 操作 |
| --- | --- |
| 按课程整理 | 打开「分类管理」，选择「课程学习」，点击「保存并预览」后重新勾选文件 |
| 给课程资料统一编号 | 搜索文件，点表头排序，按 F2 预览新文件名 |
| 查找重复下载的附件 | 点击「查找重复」，核对保留项，把副本移入暂存目录 |
| 了解文件占用 | 按 Ctrl+T 查看筛选结果的数量和总大小 |
| 处理刚下载的几份文档 | 从资源管理器拖入同一目录下的文件，核对勾选项后整理 |

[完整指南](docs/guide.md) · [深色界面](docs/dark.png) · [构建与发布检查](docs/release.md)

## 这次更新

- 支持课程学习、办公和摄影等模板，可以另存自己的规则。关键词只匹配文件名，不会把文件上传到云端。
- 预览列表只绘制当前可见区域和附近几行，减少大文件夹滚动时的绘制开销。
- 修正 Windows 文件身份检查和大小写冲突提示。定时任务发现当前规则或关键词变化时会停止。

## 文件安全

默认只处理所选目录第一层的已识别文件，跳过快捷方式、隐藏文件和同名冲突。移动会改变文件路径，云盘可能同步这些变化。请先备份重要资料。若文件已被修改、移动或原位置被占用，撤销可能跳过该文件。

本机操作历史包含文件路径，保存在 `%LOCALAPPDATA%\CleanDesk` 下。分享项目时请使用干净的源码目录，保留个人资料和数据库在本机。

## 开发

从源码运行需要 Python 3.10+、Tkinter 和 SQLite。完整解压源码后双击 `Background.pyw` 或 `Start.cmd`。运行 `python -m unittest discover -v` 测试。Windows 下可在新解压的目录中双击 `Build.cmd` 构建单文件程序。首次打包需要联网安装 PyInstaller，日常运行无需联网。
