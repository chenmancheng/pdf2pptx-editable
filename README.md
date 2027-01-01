# 拆页 · PDF 转 PPT 团队

mc 负责排期、验收和商业化。需求与测试维护验收样本，前端与体验负责网页，后端与运维负责转换和本地服务。每轮按样本、实现、自动测试、人工验收、复盘推进。

## 许可

本项目自有代码以 **AGPL-3.0** 发布，全文见 [LICENSE](LICENSE)；核心依赖 PyMuPDF 采用 AGPL-3.0 双授权，故整体按 AGPL-3.0 使用。第三方组件与 vendored 上游出处见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

一旦对外提供在线服务，按 AGPL-3.0 §13 须向网络用户提供与线上运行版本一致的完整源码；**请保持线上部署的提交与本仓库最新提交一致**，源码地址即本仓库。

## v0.4.8 高保真导出

插画页沿用原有定位坐标。整页扫描图优先以源图像素渲染，宽度上限 4096 像素、单页约 1200 万像素。保留未修改区域的细节，背景和分离图使用无损 PNG，设置 PPTX 禁止自动压缩图片。识别、补绘和透明边缘仍可能与原图不同。整页背景的网页预览最长边最高 2048 像素。混合扫描文档按页面尺寸采用最高 200 DPI。大文件可能增加转换和下载时间。

本地《中班》45 页回归生成 342 个文本框、128 张独立图片。背景由 1800×1013 调整为 2048×1152，文件从约 33.4 MB 增至 86.7 MB。PPTX 改字辅助上传上限同步提高到 100 MB。

### 上传容量

单份 PDF 最大 100 MB（104,857,600 字节），最多 50 页。改字辅助的 PPTX 上限为 100 MB。反向代理需为 multipart 表单预留额外空间，广州 Nginx 配置为 `client_max_body_size 101m;`。

## v0.4.5 任务恢复与内测

本地运行 `.\start.ps1` 使用 8774，云端使用 `pilot_app:app` 单进程。二者共享队列、进度、压缩、预览与任务恢复逻辑。旧的 `app:app` 仅保留同步兼容接口。详见[本版验收记录](RELEASE_045.md)。

任务文件写入 SQLite。生产配置见 [systemd 服务](deploy/pdfpilot.service)。请将 PILOT_HOST 与 PILOT_PASSWORD 通过服务器私有环境配置提供给服务，不要写入仓库。HTTP Basic 认证不提供传输加密，处理敏感文档前应启用 HTTPS 或使用受信任的加密隧道。


## v0.4.4 云端内测版（历史）

使用 `pilot_app:app` 启动单进程服务。云端版增加按需下载、扫描页进度、排队、结果评价及背景压缩。[查看版本记录](RELEASE_044.md)。本机同步入口 `app:app` 保持 v0.4.3。

默认只绑定回环地址，通过 SSH 转发访问。若设置 PILOT_HOST 对外测试，还必须设置 PILOT_PASSWORD，用户名为 pilot，仅通过 HTTPS 访问。请通过服务管理器配置密钥，勿提交到仓库。未设置密码时，配置的公共主机名会拒绝请求。请使用受信任的本机代理并限制源站访问。


## v0.4.3 本机版（历史）

拆页把 PDF 转为可编辑 PPTX。原生文档优先提取文字和图片，扫描绘本通过 OCR、图层分离和背景修补恢复可编辑对象。复杂插画仍可能与背景合并。详见[版本记录和验收范围](RELEASE_043.md)。

在 Windows 上按下方安装步骤准备 Python 环境和两个上游仓库。运行 `.\start.ps1` 后打开 http://127.0.0.1:8774/ 。选择不超过 100 MB 的 PDF，转换后下载并在 PowerPoint 或 WPS 核对。运行 `.\.venv\Scripts\python -m unittest` 执行自动测试。

### 可选的独立内测服务

在独立工作目录准备相同依赖。在一个终端运行 `cloudflared tunnel --url http://127.0.0.1:8775`，在另一个 PowerShell 终端执行以下命令。仅测试回环地址时可省略隧道和环境变量。

```powershell
$env:PILOT_HOST = Read-Host '输入临时域名，不含 https:// 和路径'
.\.venv\Scripts\python -m uvicorn pilot_app:app --host 127.0.0.1 --port 8775 --no-access-log
```

链接持有人都能提交任务。文件经第三方隧道传输，请勿上传敏感文档。仅分享给测试人员，结束后关闭隧道和服务。仓库不包含样本、模型环境、生成文件或实际公网地址。

## 历史版本


## v0.4.2 本机版

运行 `.\start.ps1` 后访问 http://127.0.0.1:8774/ 。勾选“保留图表底图并为改字预留空间”试用新版。高密度图解优先保留版面，部分图片会合入底图。详见 [陌生样本回归](RELEASE_042.md) 及 [离线反馈表](beta050/feedback.html)。

## v0.4.1 本机版

运行 `.\start.ps1`，访问 http://127.0.0.1:8773/ 。本版增强浅色背景移图补线、复杂场景局部提取和标题避让。详见 [验收结果](RELEASE_041.md) 和 [内测任务单](beta050/README.md)。以下为历史版本记录。

## v0.4.0 本机正式版

已安装项目依赖时运行 `.\start.ps1`，打开 http://127.0.0.1:8772/ 。若显示 RC 或旧版，请核对端口。单份 PDF 最多 20 MB、50 页。扫描件可勾选预留改字空间，转换后翻页查看提示并下载。改字越界可上传已另存的 PPTX 副本并指定页码，下载后用实际演示软件复核。服务忙时等待后重试。仅供本机可信文件使用。

四份 81 页、494 个文本框、232 张非整页图，PowerPoint 和 WPS 共 162 次改字重开验证，23 项自动测试通过。健康指南第 7 页保留整景。完整指标、已知问题及内测交接见 [验收报告](RELEASE_040.md)。以下历史版本端口仅供追溯。

## 本地开发

Windows Python 3.12，在项目目录运行

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
git clone https://github.com/ZiChuanLan/PDF2PPT.git vendor/PDF2PPT
git -C vendor/PDF2PPT checkout 4cd1999b011f81fe953aa9f02e7d8560ff8bb614
git clone https://github.com/ningzimu/image-to-editable-ppt-skill.git vendor/rebuild
git -C vendor/rebuild checkout 1ff050fd19015187a49603c359d2b5bbb107603d
.\.venv\Scripts\python -m pip install --target .upenv --no-deps -r upstream-requirements.txt
.\.venv\Scripts\python -m unittest -v
.\.venv\Scripts\python test_converter.py --examples
.\start.ps1
```

打开 http://127.0.0.1:8772/ 。仅供本机可信文件使用。上传文件可能由框架暂存到临时目录，无第三方解析调用。没有公网隔离、限流和资源保护。

## 迭代看板

1. 本地版已完成四份真实课件验收。原生 PDF 逐行生成文本框，嵌入位图独立生成图片。任意页缺文字则整份交给 PDF2PPT，只对缺文字的页运行 RapidOCR。没有识别到文字的页面保留底图。隐藏 OCR 文字层、重叠、旋转、矢量和特殊字体可能导致重影或缺失。
2. 质量验证。收集脱敏样本，优先检查中文换行、矢量背景和图片残影。对照 ZiChuanLan/PDF2PPT 的 segmented 模式评估扫描页，记录每页耗时、成本、可独立移动主图数和文字准确率。
3. 内测。加入逐页预览、失败页提示、任务隔离、超时、临时文件清理。核查 PyMuPDF 和 OCR 依赖授权后再开放外部访问。
4. 商业验证。先试转一页，按成功页计费，失败不扣额度。跟踪试转下载率、付费转化、单页毛利及退款原因后决定定价。尚未接入支付。

## 人工验收

用 PowerPoint 或 WPS 打开结果，改中文标题并保存，拖走图片检查残影，再替换图片并重新打开。图表样本是位图，不能修改底层数据。记录应用版本、页码和异常截图。

## v0.2 本机验证记录

已嵌入 PDF2PPT 4cd1999 的解析器和 segmented 生成器，保留原网页。无需启动上游 Web、Redis 或 Docker。单独调用使用 .venv/Scripts/python upstream.py input.pdf output.pptx。额外依赖安装在 .upenv，复用主环境的 ONNX Runtime 等包。

运行 .venv/Scripts/python benchmark.py 生成 examples/pair-native.pdf 和 pair-scan.pdf。向 benchmark.py 传入输出 PPTX 检查顶层对象及已知白底区域。安装 PowerPoint 时可用 ./verify-office.ps1 examples/pair-scan.web.pptx 导出首页及编辑后的截图，原文件不保存改动。

双图原生样本两引擎均命中两个标题及两张图片位置，保留自研快速路径。扫描版自研拒绝，PDF2PPT 加本地 OCR 和 OpenCV 区域提示命中全部对象。PowerPoint 编辑两个标题并删除两图后，下方图片区全白。额外单图扫描件可改两行文字及移除一图。混合文档通过程序回归。仅为干净合成样本，复杂背景、隐藏文字层和真实扫描噪声有待验证。网页接口本机单次耗时原生 0.14 秒、同版扫描 4.35 秒，含进程启动，不代表吞吐量。


## v0.2.1 本地测试版

单份 20 MB、50 页，OCR 子进程超时 10 分钟。等尺寸、横向、全扫描且页宽至少 1000 pt 时，沿用 PDF2PPT 解析和本地 OCR，改由 illustrated.py 生成背景、矩形图块及文本框。其他扫描文件继续使用上游生成器。大号孤立数字可能被当作装饰过滤。

运行 .venv/Scripts/python audit_decks.py examples/real 生成逐页 audit.csv。真实课件只保存在本地忽略目录。81 页均有文字对象，55 页至少一个非整页图片对象。数量不衡量文字正确率、图片完整性或底图修复质量。

下一轮优先修复描边残影、文字倾斜和误切图块。增加保留原稿选项，对无独立图的页面单独提示。验收需人工比较原稿、导出页面及删除对象后的底图。

## v0.3.0 本地测试版

插画型 PDF 沿用 PDF2PPT 解析和本地 OCR，复用上游 editppt 的本地字形测量模块。新增图块检测、描边清理和部分斜标题角度恢复。网页下载前显示文本框、非整页图片数量和未拆出图片的页码。图块可能包含背景或只覆盖局部，需在 PowerPoint 中核对。

四份 81 页在 PowerPoint 逐页渲染。包含非整页图片的页面从 55 增至 72，包含文本框的页面为 81。原稿与渲染结果的 RGB 平均绝对误差从 7.058 变为 7.148，量程为 0 至 255。文字准确率、真实插画分离率和所有页面的无残影率仍需标注验证。

editppt 在四份文件的首页分别完成图像生成、对象重建和校验。四页共 21 个非整页图片对象。其 PowerPoint 渲染平均误差 19.160，本地增强版对应四页为 10.782。因此网页使用本地方案，重绘版作为单页对照。

本地测试目录 examples/real、examples/release、examples/covers 分别存放基线、增强版和上游首页。compare.py 对指定目录的 PPTX 与同名 PDF 生成逐页 compare.csv，需要 Windows PowerPoint。对上游首页使用 --source examples/covers/pdf。residuals.py 依赖本次的 OCR 文件及上游准备目录，检测 OCR 区域中与原图匹配的强边缘，所得数据也会受插画边缘影响。

## v0.3.1 本地测试版

继续用四份真实 PDF 做 81 页回归。读取同一套 OCR 缓存以隔离排版和图层改动，使用 PowerPoint 对照 v0.3.0 的渲染结果。运行 regression031.py 生成 examples/v031/regression.csv，输入路径和样本集合见脚本。机器内存紧张时可用 --stage convert --file 每次生成一份，再用 --stage audit 逐页比较。

有独立图片的页面 72 → 76，文本框总数维持 495。新增对象包括中班 12、14 页的星形装饰、小鳄鱼第 2 页的鳄鱼主体及健康指南第 1 页的左侧小孩和温度计。移动插画后，局部仍可见边缘残块和背景补色。中班 31、43 页、冬天第 2 页、小鳄鱼第 11 页、健康指南第 7 页保留底图。

整体 RGB 平均绝对误差 7.1478 → 7.1483。冬天封面标题恢复约 10.2°，其像素误差 8.9058 → 8.1849。OCR 框内保留强边缘比例上升，该指标同时计入景物边缘，仍需人工核对背景残影。局部水彩修补、描边及手写字体还原仍有差异。

本地 OCR 遇到内存分配失败时释放旧会话，按较低分辨率重试该页，并把坐标映射回原图。降采样可能影响少量小字的识别。

## v0.3.2 本地测试版

使用同一套 OCR 缓存比较四份 PDF 的 81 页，PowerPoint 逐页渲染。运行 .venv/Scripts/python -X utf8 regression031.py --baseline examples/v031 --output examples/v032-verified 可生成并比较四份文件。

相比 v0.3.1，有独立图片的页面从 76 增至 77，图片对象从 217 增至 219，可编辑文本框仍为 495。新增对象来自小鳄鱼第 11 页的两个小怪物。画面平均像素差为 7.1483 → 7.1494。中班第 31、43 页，冬天第 2 页，健康指南第 7 页保留底图。

透明图层移开后的填充限定在已有透明遮罩的覆盖范围，采样时避开物体边缘和 OCR 框。鳄鱼目录页的硬色块有所减轻。残留的牙刷、发梢和小怪物边缘仍能看到。inspect_move.ps1 可在 PowerPoint 中生成移图前和移图后的截图，原文件不会保存改动。

长标题自动缩放和换行在真实 PowerPoint 改字测试中仍溢出，因此本版保留旧文本框设置。测试的替换标题宽度约为文本框宽度的 2.38 倍。自动化测试 4 项通过，小鳄鱼第 11 页的本机网页上传返回 200 并生成 2 个图片对象及 3 个文本框。

## v0.3.3 本地测试版

中班 45 页与 v0.3.2 逐页比较，343 个文本框的文字保留，含独立图片页 43 → 45，独立图片 116 → 125。第 31、43 页可整体拖动 4 个对话框和 5 个任务条，单击组内文字继续编辑。卡片页渲染误差略增，全册 MAE 6.7436 → 6.7535。第 39 页用窄笔画掩膜保留台阶线，移走人物后仍有缺口。浅色角落补色减轻色带，不能恢复被遮挡的真实纹理。

另单测冬天第 2 页，4 个目录牌连同文字成组。健康指南第 7 页保留窗台整景，装饰数字 0 不再被当作字母 O。未重跑全部 81 页。6 项自动测试通过。详见 examples/v033-final/REPORT.md、regression.csv 和 examples/v033-live/。示例目录只保留在本机。

在 PowerPoint 中改长标题后，保存并关闭副本，再用下列工具生成新文件。页码选标题是首个文本框的页面，单页可用 -ShapeIndex 指定形状序号。仅适用水平统一字号文本，默认最小 12 pt。实测第 2、31、43 页从 0/3 到 3/3 四边不越界，第 31 页仍有词中换行。网页导出不会在以后打字时实时执行此工具。

```powershell
.\fit_titles033.ps1 -Deck .\edited.pptx -Output .\fixed.pptx -Pages 2,31,43
.venv\Scripts\python -X utf8 -m unittest discover -v
.venv\Scripts\python -X utf8 regression031.py --file 中班 --baseline examples/v032-verified --output examples/v033-recheck
.venv\Scripts\python -X utf8 audit033.py v033-live
```

本地服务仅监听 127.0.0.1。更新 app.py 后需要在没有活动转换时重新启动 start.ps1，旧服务的响应头会漏算组合里的图片与文字。

## v0.4.0 标题辅助修复（本地测试版）

旧服务运行期间可用 .\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8766 并访问 http://127.0.0.1:8766/ 。正常启动仍用 start.ps1。版本基线为本地标签 v0.3.3。

在 PPT 软件改字保存后，通过网页上传 PPTX 副本（最多 80 MiB），指定逗号分隔的页码。每页按字号最大、同号靠上选择一个至少 4 字的顶层横排单行文本框。支持微软雅黑与宋体，按字宽估算缩小字号，最小 14 磅，不能安全处理时保留并提示检查。请核对实际选中的标题与版式。正文、多行、组内或倾斜文字未纳入验证。原 PDF 转换路径未变。

使用 examples/v033-live/中班.pptx 的 45 页成品回归。verify040.ps1 生成两组加字副本和 edit040.csv（重新生成前请指定新 Prefix）。按 CSV 页码通过 /fit 另存为 examples/final040.pptx 与 final040-20.pptx。用 verify040.ps1 -Check 文件路径 -Growth 50 或 20 和 verify_wps040.ps1 分别检查标题文字与四边界。完整样本留在本机。

| 30 页标题 | PowerPoint 修复前 → 后 | WPS 修复前 → 后 |
|---|---|---|
| 约加长 20% | 28 → 30 | 28 → 30 |
| 约加长 50% | 0 → 30 | 2 → 30 |

计数为未超框标题，容差 0.01 磅。加长 50% 的 HTTP 下载件与复测文件解包后逐项一致，仍有 343 个文本框、125 张非整页图片。未重新跑 PDF OCR，未做全页视觉验收。9 项单元测试通过。

## v0.4.0-rc.2 可选编辑空间与正文修复

本机测试地址 http://127.0.0.1:8769/ 。转换时勾选预留空间，在 OCR 输出的顶层居中文字周围预留可用空间。开启 Office 适配属性，但实测主要靠扩框，不能保证自动缩字。原生 PDF 及默认转换路径不变。背景插图内部边界无法完全推断，修改后仍需检查文字遮挡。

修复时可勾选正文模式（scope=all）。按选定页处理四字以上、字号字形统一的支持对象，包括组内、显式换行和倾斜文字。极窄多行框在上方无其他对象时可上扩至多 12 磅，保留下边界。字号下限 14 磅。该选项会检查未改过的正文。

《中班》45 页实测，重新转换包与 revised.pptx 各部件内容相同。分别运行 verify_ppt_rc2.ps1（加 -Edit）和 verify_wps_rc2.ps1，指定 -Source 与 -Output 到 examples/rc2 下的 ppt-base、wps-base、ppt-revised、wps-revised，使用 verify_ppt_stress.ps1（WPS 加 -Wps）做压力测试，visual040.py 生成 visual.csv 与 diff.png。用新目录重跑编辑测试以免覆盖旧副本。

| 直接编辑后未超框 | PowerPoint 旧 → 新 | WPS 旧 → 新 |
|---|---|---|
| 标题约 +20% | 28 → 30 / 30 | 28 → 30 / 30 |
| 标题约 +50% | 0 → 26 / 30 | 2 → 28 / 30 |
| 正文约 +20% | 9 → 10 / 10 | 9 → 10 / 10 |
| 强制换行 | 0 → 2 / 3 | 0 → 2 / 3 |
| 标题旋转 10 度 | 1 → 3 / 3 | 1 → 3 / 3 |

后两类是构造案例。对两端 revised 目录的 stress.pptx 第 34 页用正文修复另存 all.pptx，对 direct.pptx 或 edited-50.pptx 第 2、6、19、34 页用标题模式另存 title.pptx。verify_rc2_fit.ps1 验证两端 30 个标题和第 34 页换行框均通过。

未改字的全页 1280×720 渲染，PowerPoint 新旧像素一致，WPS 平均绝对误差 0.056（0–255），第 2 页最高 0.227。两软件之间平均绝对误差 3.485 → 3.489，字体外观仍有差别。全页自动比较并抽样目检，未对全部页面进行人工逐字审阅。

## v0.4.0-rc.3 直接改字、逐页预览与质量提示

本地入口 http://127.0.0.1:8771/ 。运行 .\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8771 --no-access-log 。预览使用单进程内存缓存，最多 8 份共 160 MiB，10 分钟到期，容量不足会提前淘汰。预览失效不影响已生成的下载链接。仅用于本机，勿直接暴露到公网。

扫描件勾选预留空间后，必要时让标题左对齐、略微移位，或为多行框向上预留空间。直接编辑仍依赖可用空间，无法保证任意长度适配。默认转换和原生 PDF 路径不变。转换和辅助修复支持按页读取输出 PPTX 的图片、文字、组合与角度。Pillow 近似预览不等同于 Office 的字体替换、自动换行和复杂对象渲染。提示根据对象数量、页面边界、估计字宽和相邻文字框计算，未检测所有图文重叠。

《中班》重新转换并解包核对，45 页、343 个文本框、125 张独立图。使用上一节双端脚本，输入 examples/rc3/candidate.pptx，输出 examples/rc3/ppt 和 wps。WPS 首次标题测试 COM 中断，重跑产物在 wps-retry。每端标题加长约 20%、50% 各 30/30，正文 10/10，构造两行和旋转各 3/3。未使用辅助修复。两端分别有 41 页和 RC2 像素一致，仅 2、6、19、34 页变化。第 6 页加长后靠近装饰吊线，第 34 页靠近标签。

运行 audit_rc3.py 输出 visual.csv 和 preview-quality.csv。45 页均可预览，15 页触发检查建议。预览与 PowerPoint、WPS 的平均绝对像素误差约为 3.05、3.76（0–255）。在本地 Edge 验证下载、翻页、跳页、辅助修复和移动视口。样本与明细保留在本机 examples/rc3。
