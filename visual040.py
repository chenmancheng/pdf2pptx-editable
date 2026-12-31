"""Compare Office slide exports at identical resolution."""
import csv
from pathlib import Path
from PIL import Image, ImageChops, ImageStat, ImageDraw

root = Path("examples/rc2")


def compare(a, b):
    if a.size != b.size:
        raise ValueError("Mismatched export resolution")
    diff = ImageChops.difference(a,b)
    mae = sum(ImageStat.Stat(diff).mean)/3
    high = sum(diff.convert("L").histogram()[32:])/(a.width*a.height)
    return round(mae,4), round(high*100,4)


def audit():
    sheet = Image.new("RGB",(5*320,9*180))
    rows = []
    for page in range(1,46):
        ppt, wps, edited, other = [
            Image.open(root/name/f"{page}.png").convert("RGB")
            for name in ("ppt-base","wps-base","ppt-revised","wps-revised")]
        rows.append([page,*compare(ppt,wps),*compare(edited,other),
                     *compare(ppt,edited),*compare(wps,other)])
        thumb = ImageChops.difference(edited,other).resize((320,180))
        ImageDraw.Draw(thumb).text((3,3),str(page),fill="white")
        sheet.paste(thumb,((page-1)%5*320,(page-1)//5*180))
    sheet.save(root/"diff.png")
    with (root/"visual.csv").open("w",newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["page"]+[f"{pair}_{metric}" for pair in
            ("base_cross","revised_cross","ppt_change","wps_change")
            for metric in ("mae","pct32")])
        writer.writerows(rows)
    for i in range(1,9,2):
        print(i, sum(r[i] for r in rows)/45,sorted(rows,key=lambda r:r[i],reverse=True)[:2])


if __name__ == "__main__":
    audit()
