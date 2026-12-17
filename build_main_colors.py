"""Add a dominant/main color to every Pokémon color card.

The main color is the existing card color that covers the largest area of the
reference artwork. For base species we also check the clean HOME render and use
it when it is clearly more decisive than the regular artwork.

Run after kmeans_colors.py (or whenever the color cards change):
    python build_main_colors.py
"""
import json
import os
import re

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(ROOT, 'web', 'pokemon_data.json')
IMAGE_DIR = os.path.join(ROOT, 'web', 'images')
HOME_DIR = os.environ.get('POKEMON_HOME_IMAGES', 'D:/zc/宝可梦属性克制查询/pokemon-data/images')
MAX_SIZE = 256
MAX_PIXELS = 20000
HOME_BONUS = 0.08


def srgb_to_lab(rgb):
    c = rgb.astype(np.float64) / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    m = np.array([
        [0.4124, 0.3576, 0.1805],
        [0.2126, 0.7152, 0.0722],
        [0.0193, 0.1192, 0.9505],
    ])
    xyz = c @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([
        116 * f[:, 1] - 16,
        500 * (f[:, 0] - f[:, 1]),
        200 * (f[:, 1] - f[:, 2]),
    ], axis=1)


def load_pixels(path):
    im = Image.open(path).convert('RGBA')
    if max(im.size) > MAX_SIZE:
        im.thumbnail((MAX_SIZE, MAX_SIZE), Image.LANCZOS)
    arr = np.array(im).reshape(-1, 4)
    pixels = arr[arr[:, 3] == 255][:, :3]
    if len(pixels) > MAX_PIXELS:
        pixels = pixels[np.random.choice(len(pixels), MAX_PIXELS, replace=False)]
    return pixels


def main_from_image(path, colors):
    if not path or not os.path.exists(path):
        return None
    pixels = load_pixels(path)
    if not len(pixels):
        return None
    palette = np.array([[int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in colors])
    d = ((srgb_to_lab(pixels)[:, None, :] - srgb_to_lab(palette)[None, :, :]) ** 2).sum(2)
    labels = d.argmin(1)
    counts = np.bincount(labels, minlength=len(palette))
    ratios = counts / len(pixels)
    idx = int(counts.argmax())
    return {'main': colors[idx], 'ratio': float(ratios[idx]), 'ratios': ratios}


def main():
    np.random.seed(20261106)
    with open(DATA_PATH, encoding='utf-8') as f:
        data = json.load(f)

    home_map = {}
    if os.path.isdir(HOME_DIR):
        for filename in os.listdir(HOME_DIR):
            match = re.match(r'^(\d{4})-', filename)
            if match:
                home_map.setdefault(match.group(1), os.path.join(HOME_DIR, filename))

    home_used = 0
    different = 0
    missing = 0
    for p in data:
        colors = p.get('colors') or []
        if not colors:
            p['mainColor'] = '#888888'
            p['mainRatio'] = 0
            continue
        finder = main_from_image(os.path.join(IMAGE_DIR, p.get('image', '')), colors)
        home = None
        if '.' not in p.get('index', ''):
            home = main_from_image(home_map.get(p['index']), colors)
        if finder and home:
            if finder['main'] != home['main']:
                different += 1
            if home['ratio'] > finder['ratio'] + HOME_BONUS:
                chosen = home
                home_used += 1
            else:
                chosen = finder
        elif finder:
            chosen = finder
        elif home:
            chosen = home
            home_used += 1
        else:
            chosen = {'main': colors[0], 'ratio': 0.0, 'ratios': [1, 0, 0, 0, 0]}
            missing += 1
        p['mainColor'] = chosen['main']
        p['mainRatio'] = round(chosen['ratio'], 4)
        p['colorRatios'] = [round(float(r), 4) for r in chosen['ratios']]

    with open(DATA_PATH, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

    print('entries:', len(data))
    print('main colors from HOME:', home_used)
    print('HOME/Finder main color disagreements:', different)
    print('fallbacks:', missing)


if __name__ == '__main__':
    main()
