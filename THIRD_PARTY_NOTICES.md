# 第三方组件与许可声明

本项目的自有代码以 **GNU Affero General Public License v3.0（AGPL-3.0）** 发布，全文见 [LICENSE](LICENSE)。

之所以选择 AGPL-3.0，是因为核心依赖 PyMuPDF 采用「AGPL-3.0 或 Artifex 商业授权」双授权，本项目按 AGPL-3.0 方式使用。按 AGPL-3.0 的约束：**任何通过网络与本程序交互的用户，都有权获得与线上运行版本一致的完整源代码。** 源码地址即本仓库，请勿将线上运行版本与本仓库最新提交长期偏离。

## 内嵌的上游项目（vendored）

以下两个上游项目以 git 子目录方式内嵌，均使用 MIT 许可，其原始版权归属各自作者：

| 目录 | 上游仓库 | 固定提交 | 许可 |
|---|---|---|---|
| `vendor/PDF2PPT` | https://github.com/ZiChuanLan/PDF2PPT | `4cd1999b011f81fe953aa9f02e7d8560ff8bb614` | MIT |
| `vendor/rebuild` | https://github.com/ningzimu/image-to-editable-ppt-skill | `1ff050fd19015187a49603c359d2b5bbb107603d` | MIT |

这两个目录被 `.gitignore` 排除在主仓库之外，部署或分发时需按下文「获取上游源码」单独拉取，并将各自 `LICENSE` 一并保留。

## 主要运行时依赖及许可

| 组件 | 用途 | 许可 |
|---|---|---|
| PyMuPDF / pymupdf4llm / pymupdf_layout | PDF 解析与渲染 | AGPL-3.0 或 Artifex 商业授权（本项目按 AGPL-3.0 使用） |
| python-pptx | 生成 PPTX | MIT |
| RapidOCR (rapidocr-onnxruntime) | 扫描件 OCR | Apache-2.0 |
| ONNX Runtime | 推理引擎 | MIT |
| OpenCV (opencv-python-headless) | 图像处理 | Apache-2.0 |
| FastAPI / Starlette / Uvicorn | 本机 Web 服务 | MIT / BSD-3-Clause |
| Pillow | 图像读写 | HPND（PIL 许可，BSD 风格） |
| shapely | 几何运算 | BSD-3-Clause |
| pyclipper | 多边形裁剪 | MIT |

完整版本以 `requirements.txt` 与 `upstream-requirements.txt` 为准。OCR 模型（`ch_PP-OCRv4_det/rec`、`ch_ppocr_mobile_v2.0_cls`）随 RapidOCR 分发，遵循其上游许可。

## 获取上游源码（部署/分发前）

```bash
git clone https://github.com/ZiChuanLan/PDF2PPT.git vendor/PDF2PPT
git -C vendor/PDF2PPT checkout 4cd1999b011f81fe953aa9f02e7d8560ff8bb614
git clone https://github.com/ningzimu/image-to-editable-ppt-skill.git vendor/rebuild
git -C vendor/rebuild checkout 1ff050fd19015187a49603c359d2b5bbb107603d
```

若你基于本项目再分发，请同时保留本文件、`LICENSE` 以及两个 vendor 项目的 `LICENSE`。
