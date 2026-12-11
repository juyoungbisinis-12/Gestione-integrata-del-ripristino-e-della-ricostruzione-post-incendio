"""앱 사용 로고 정리본 생성 (PRD 12.2절): 옅은 배경 얼룩(흐린 비침)을 흰색으로, 여백 자르기, 폭 900px.

원본(logo_original.png)은 수정하지 않는다. 프로젝트 루트에서:
    .venv\\Scripts\\python.exe "ui설계/brand/make_app_logo.py" "ui설계/brand/logo_original.png" app/assets/logo.png 205 580
(2026-12-11 새 로고: 원형 심볼 오른쪽 끝이 x≈560이라 글자 영역 시작을 580으로 준다. 첫 로고는 기본값 500.)
"""
import sys

from PIL import Image, ImageChops

src, dst = sys.argv[1], sys.argv[2]
th = int(sys.argv[3]) if len(sys.argv) > 3 else 205
text_x = int(sys.argv[4]) if len(sys.argv) > 4 else 500  # 원형 심볼 오른쪽 끝 x (이보다 오른쪽은 글자 영역)

im = Image.open(src).convert("RGB")
px = im.load()
w, h = im.size
for y in range(h):
    for x in range(w):
        r, g, b = px[x, y]
        lum = 0.299 * r + 0.587 * g + 0.114 * b
        # 글자 영역(원형 심볼 오른쪽)의 글자는 무채색이므로, 채도가 있는 픽셀은 배경 비침으로 보고 제거
        if x > text_x and (max(r, g, b) - min(r, g, b)) > 14:
            px[x, y] = (255, 255, 255)
            continue
        if lum >= th:
            px[x, y] = (255, 255, 255)
        elif lum >= th - 25:
            # 경계 부드럽게: th-25~th 구간은 흰색 쪽으로 선형 보간
            t = (lum - (th - 25)) / 25
            px[x, y] = tuple(int(c + (255 - c) * t) for c in (r, g, b))

# 내용 경계로 자르기 (+여백)
bg = Image.new("RGB", im.size, (255, 255, 255))
bbox = ImageChops.difference(im, bg).point(lambda v: 255 if v > 40 else 0).getbbox()
pad = 24
x0, y0, x1, y1 = bbox
im = im.crop((max(0, x0 - pad), max(0, y0 - pad), min(w, x1 + pad), min(h, y1 + pad)))

# 사이드바용 폭 축소 (선명도 위해 2배 해상도 유지)
target_w = 900
if im.width > target_w:
    im = im.resize((target_w, round(im.height * target_w / im.width)), Image.LANCZOS)
im.save(dst, optimize=True)
print("bbox", bbox, "->", im.size)
