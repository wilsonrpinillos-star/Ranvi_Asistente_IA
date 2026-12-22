"""Genera windows/ranvi.ico (icono del programa y del instalador). Lo usa construir_windows.ps1; requiere Pillow."""
import os
from PIL import Image, ImageDraw

def dibujar(n):
    k = n / 64.0
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((4 * k, 4 * k, 60 * k, 60 * k), fill=(20, 20, 24, 255))
    d.ellipse((14 * k, 14 * k, 50 * k, 50 * k), fill=(255, 255, 255, 255))
    d.rounded_rectangle((24 * k, 26 * k, 28 * k, 36 * k), 2 * k, fill=(0, 0, 0, 255))
    d.rounded_rectangle((36 * k, 26 * k, 40 * k, 36 * k), 2 * k, fill=(0, 0, 0, 255))
    return im

if __name__ == "__main__":
    destino = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ranvi.ico")
    dibujar(256).save(destino, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print(destino)
