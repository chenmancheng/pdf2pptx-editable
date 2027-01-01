# 拆页 v0.4.2 陌生样本验收

本地资料目录只有之前用过的四份 PDF。另取六份公开文件做内部验证，未将第三方资料、生成课件或用户原件提交 Git。文件公开可读不代表可商用。

1. [香港教育局《弟弟的圖畫》](https://www.edb.gov.hk/attachment/tc/curriculum-development/major-level-of-edu/preprimary/resources/moral-and-values-education/story-powerpoint.pdf)
2. [香港教育局《大熊貓相片說明》](https://www.edb.gov.hk/attachment/tc/curriculum-development/major-level-of-edu/preprimary/resources/moral-and-values-education/Series7_ReferenceMaterials.pdf)
3. [USGS 儿童水循环海报](https://pubs.usgs.gov/gip/146/pdf/gip_146_tabloid.pdf)
4. [NASA 火星图册](https://assets.science.nasa.gov/content/dam/science/psd/mars/downloadable_items/4/42141_Mars_20130814.pdf)
5. [USGS 地震危险性地图报告](https://pubs.usgs.gov/fs/2008/3017/pdf/FS08-3017_508.pdf)
6. [香港金管局纸币特征对照](https://www.hkma.gov.hk/media/eng/doc/key-functions/monetary-stability/notes-and-coins/comparsion-of-security-features_eng.pdf)

## 结果与适用范围

以 v0.4.1 开启编辑空间为基线。六份 21 页，两端各抽一处文本加长约 20%，无文字的绘本第 2 至 6 页除外。PowerPoint 16.0 和 WPS 12.0 各 16/16 改字保存重开，框内显示分别由 1/16、0/16 改善到 15/16、13/16。检测容差为 0.01 磅。剩余越界集中在第六份的长英文行。未验证所有文字、字体和图文碰撞。

双端导出与 PDF 逐页平均绝对像素差（0–255）分别由 27.53、27.43 降到 7.30、7.01，主要来自恢复矢量海报与地质报告的底图。高密度海报的 710 个图像块保留为一层底图，原生文字仍可编辑。地图报告前三页保留整景。各端能移动非整页图片的页数从 15/21 降至 10/21。移图测试逐页移出最大非整页图片，并抽查旧位置。移动前后像素差仅证明画面变化，不能证明背景无残边。

绘本草案强拆复杂画面时出现面部残边和色块，已舍弃。最终第 8 页可移动人物，补底有轻微色带，无法还原被遮挡的真实纹理。第 1 至 7 页未拆出独立插图。抽查熊猫照片和火星照片移走后无明显重复图，照片下方可能为空白。当前只作为可选模式，保留默认提取路径。样本参与了调参，需要继续用独立内测材料验证。旧四份未在本轮重新全量跑。

## 复核

本机 examples/release042 中 1.pdf 至 6.pdf 对应以上编号。base 为旧版。正式测试文件 1 至 3 在 new，4 至 6 在 alt。使用 verify042.ps1 的 -Root 与 -Documents 参数分别验证，再执行 audit042.py。summary.csv 是新旧对照，移动列为空表示没有独立图片。verify_live042.py 经 8774 接口重转，比较幻灯片包内 ppt/ 各部件并验证全部预览。32 项 Python 测试、Edge 390 和 1280 宽度交互测试通过。浏览器异常用模拟响应。离线反馈表在三种宽度检查下载和清空，不保存用户原件。
