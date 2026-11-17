"""生成 clock.ico：白底表盘 + 两根指针 + 12 刻度，透明背景，每个尺寸独立绘制保持清晰。"""
import math

from PIL import Image, ImageDraw

INK = (32, 36, 44, 255)
FACE = (255, 255, 255, 255)


def make(px):
    im = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pad = max(1, px // 16)
    box = (pad, pad, px - pad, px - pad)
    width = max(1, px // 18)
    d.ellipse(box, fill=FACE, outline=INK, width=width)

    c, r = px / 2, (px - 2 * pad) / 2
    tick = max(1, px // 32)
    for i in range(12):
        a = math.radians(i * 30)
        inner, outer = r - px // 10, r - px // 18
        d.line((c + inner * math.sin(a), c - inner * math.cos(a),
                c + outer * math.sin(a), c - outer * math.cos(a)), fill=INK, width=tick)

    def hand(angle_deg, length, w):
        a = math.radians(angle_deg)
        d.line((c, c, c + length * math.sin(a), c - length * math.cos(a)), fill=INK, width=w)

    hand(-60, r * 0.5, max(1, px // 12))          # 时针 10 点
    hand(60, r * 0.75, max(1, px // 20))          # 分针 2 点
    dot = max(2, px // 14)
    d.ellipse((c - dot, c - dot, c + dot, c + dot), fill=INK)
    return im


if __name__ == "__main__":
    sizes = [16, 24, 32, 48, 64, 128, 256]
    images = {px: make(px) for px in sizes}
    images[256].save(
        "clock.ico",
        "ico",
        sizes=[(px, px) for px in sizes],
        append_images=[images[px] for px in sizes[:-1]],
    )
    print("clock.ico 已生成")
