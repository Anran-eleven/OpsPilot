# 基线与来源清单

记录时间：2026-07-19。

## 源静态 Demo（只读）

来源：原开发工作区的 `outputs/opspilot-demo`（源目录保持只读，未纳入公开仓库）

```text
CA664D4EAA92D3ACE64F09ACAEAFE884ECFFFBF18AD2352024AB2E2399C687BE  index.html
B7325926264A0B17AEB9C5FDD7A462C8A19951F14F42973212A8790069AA9142  src/app.js
AE579BCEEA004B81D18AB486DBC7BFBC61FD8760E3BFFE800A0BCEA4FBFB2EA7  src/styles.css
```

本项目没有向源 Demo 目录写入文件。正式工程根据其紫蓝视觉、侧栏、指标卡和卡片层级在 Flask 模板中重建，不保留 Node 构建链。

## 当前 Word 文档

以下是追加 MySQL 边界与最终实施状态后的当前哈希，不是修改前哈希：

```text
1BEC87F38EC798B3B40AC26F65036E861403D5BDF453D5D6C153E49F8D1CCF58  OpsPilot_C4架构文档_V1.0.docx
9281B3D3672B5F02474600A6A2C2D3A658F69AD4CAC9B657E6A7D9CA486856E2  OpsPilot_业务需求文档_BRD_V1.0.docx
6A270B078C0335C6C8C7A57A75D4A6A9D0A5D803F3B7BF2051CC1E2D6EAE02D3  OpsPilot_详细设计说明书_V1.0.docx
```

限制：开发开始时没有把三份 DOCX 的修改前哈希写入独立文件，因此无法事后提供可信的原始文档哈希。Git 在文档修改前没有提交，这一证据缺口必须保留。

## 第三方前端资源

```text
BF4A223524E40B77C304BEC67E1222CF551F14880CF42C69DC046558E11C07B1  static/vendor/echarts.min.js
```

文件为 Apache ECharts 5.6.0，保留 Apache Software Foundation 许可证头。
