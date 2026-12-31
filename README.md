# 拆页 · PDF 转 PPT 团队

mc 负责排期、验收和商业化。需求与测试维护验收样本，前端与体验负责网页，后端与运维负责转换和本地服务。每轮按样本、实现、自动测试、人工验收、复盘推进。

## 本地开发

Windows Python 3.12，在项目目录运行

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
git clone https://github.com/ZiChuanLan/PDF2PPT.git vendor/PDF2PPT
git -C vendor/PDF2PPT checkout 4cd1999b011f81fe953aa9f02e7d8560ff8bb614
.\.venv\Scripts\python -m pip install --target .upenv --no-deps -r upstream-requirements.txt
.\.venv\Scripts\python -m unittest -v
.\.venv\Scripts\python test_converter.py --examples
.\start.ps1
```

打开 http://127.0.0.1:8765 。仅供本机可信文件使用。上传文件可能由框架暂存到临时目录，无第三方解析调用。没有公网隔离、限流和资源保护。

## 迭代看板

1. 本地原型，待真实文档验收。原生 PDF 逐行生成文本框，嵌入位图独立生成图片。任意页缺文字则整份交给 PDF2PPT，只对缺文字的页运行 RapidOCR。空白页或 OCR 无结果会拒绝整份文件。隐藏 OCR 文字层、重叠、旋转、矢量和特殊字体可能导致重影或缺失。
2. 质量验证。收集脱敏样本，优先检查中文换行、矢量背景和图片残影。对照 ZiChuanLan/PDF2PPT 的 segmented 模式评估扫描页，记录每页耗时、成本、可独立移动主图数和文字准确率。
3. 内测。加入逐页预览、失败页提示、任务隔离、超时、临时文件清理。核查 PyMuPDF 和 OCR 依赖授权后再开放外部访问。
4. 商业验证。先试转一页，按成功页计费，失败不扣额度。跟踪试转下载率、付费转化、单页毛利及退款原因后决定定价。尚未接入支付。

## 人工验收

用 PowerPoint 或 WPS 打开结果，改中文标题并保存，拖走图片检查残影，再替换图片并重新打开。图表样本是位图，不能修改底层数据。记录应用版本、页码和异常截图。

## v0.2 本机验证记录

已嵌入 PDF2PPT 4cd1999 的解析器和 segmented 生成器，保留原网页。无需启动上游 Web、Redis 或 Docker。单独调用使用 .venv/Scripts/python upstream.py input.pdf output.pptx。额外依赖安装在 .upenv，复用主环境的 ONNX Runtime 等包。

运行 .venv/Scripts/python benchmark.py 生成 examples/pair-native.pdf 和 pair-scan.pdf。向 benchmark.py 传入输出 PPTX 检查顶层对象及已知白底区域。安装 PowerPoint 时可用 ./verify-office.ps1 examples/pair-scan.web.pptx 导出首页及编辑后的截图，原文件不保存改动。

双图原生样本两引擎均命中两个标题及两张图片位置，保留自研快速路径。扫描版自研拒绝，PDF2PPT 加本地 OCR 和 OpenCV 区域提示命中全部对象。PowerPoint 编辑两个标题并删除两图后，下方图片区全白。额外单图扫描件可改两行文字及移除一图。混合文档通过程序回归。仅为干净合成样本，复杂背景、隐藏文字层和真实扫描噪声有待验证。网页接口本机单次耗时原生 0.14 秒、同版扫描 4.35 秒，含进程启动，不代表吞吐量。
