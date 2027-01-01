import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / ".upenv"))
try:
    import numpy as np
    import cv2
    from erase_edges import decoration, nested_repeat, recover
finally:
    sys.path.pop(0)


class ErasureTests(unittest.TestCase):
    def setUp(self):
        self.page = np.full((300, 600), 245, np.uint8)
        self.rect = (60, 55, 370, 115)

    def test_cut_stroke(self):
        self.page[51:117, 57:65] = 30
        box, text = recover(self.page, self.rect, "这是真的吗")
        self.assertEqual(box, (53, 47, 374, 121))
        self.assertEqual(text, "这是真的吗")

    def test_quote_requires_ink(self):
        line = "“这是真的吗？"
        self.assertEqual(recover(self.page, self.rect, line), (self.rect, line))
        self.page[58:77, 400:410] = self.page[58:77, 414:424] = 30
        box, text = recover(self.page, self.rect, line)
        self.assertGreater(box[2], 424)
        self.assertEqual(text, line + "”")

    def test_period(self):
        cv2.circle(self.page, (379, 104), 8, 30, 3)
        self.assertEqual(recover(self.page, self.rect, "自己的牙齿")[1], "自己的牙齿。")

    def test_dense_line_with_clipped_comma(self):
        self.page.fill(224)
        for x in range(60, 360, 10):
            self.page[55:115, x:x+6] = 30
        self.page[92:116, 369:382] = 30
        line = "糖渣悄悄钻进牙缝"
        box, text = recover(self.page, self.rect, line)
        self.assertEqual(text, line + "，")
        self.assertGreater(box[2], 382)
        self.page[43:55, 60:370] = 80
        self.assertEqual(recover(self.page, self.rect, line), (self.rect, line))

    def test_painted_stroke(self):
        box = (80, 80, 180, 170)
        cv2.putText(self.page, "Y", (95, 155), 0, 3, 30, 6)
        self.assertFalse(decoration(self.page, box, "Y"))
        self.page[:, 155:175] = 30
        self.assertTrue(decoration(self.page, box, "Y"))

    def test_duplicate_fragment(self):
        line = dict(text="日日日日", bbox_pt=(65, 60, 160, 90))
        self.assertFalse(nested_repeat(line, [line]))
        self.assertTrue(nested_repeat(line, [dict(text="小鳄鱼刷牙记", bbox_pt=self.rect)]))

    def test_linked_row_requires_connector_ink(self):
        from erase_edges import linked_labels
        gray = np.full((140, 1600), 232, np.uint8)
        lines = []
        for i in range(5):
            x = 160 + i*320
            for dx in (-84, -36, 12, 60):
                gray[50:90, x+dx:x+dx+24] = 25
            lines.append(dict(text="区域延伸山" if i==3 else "项目谈话",
                              rect=(x-95, 50, x+(208 if i==3 else 95), 90)))
        lines.append(dict(text="bee", rect=(895, 54, 1025, 86)))
        self.assertFalse(linked_labels(gray, lines, lambda l: l["rect"]))
        for x in range(320, 1600, 320):
            gray[65:75, x-24:x+24] = 50
        matches = linked_labels(gray, lines, lambda l: l["rect"])
        self.assertEqual(matches[3][1], "区域延伸")
        self.assertIsNone(matches[5])
