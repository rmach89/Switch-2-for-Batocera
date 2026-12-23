# Switch 2 artwork for any installed EmulationStation theme.
# SPDX-License-Identifier: GPL-2.0-or-later
# Ported from PS5 on Batocera (github.com/rmach89/ps5bato).
"""Themes name their artwork after the system, each in its own way. For every place where a theme has
artwork for the Switch (or, failing that, another Nintendo console every theme has: Wii U, Wii, GameCube,
N64) and none for Switch 2, this makes the Switch 2 version in the same format and size, and links it into
the theme. The logo and background the boot service places by folder name count as the theme's own."""

from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

try:
    from PIL import Image, ImageEnhance, ImageOps
except ImportError:
    Image = None

REFERENCES = ("switch", "wiiu", "wii", "gamecube", "gc", "n64")
TARGET = "switch2"
# what each reference is called in a theme's XML, to be renamed for the Switch 2 copy
FULL_NAMES = {"switch": r"Nintendo Switch(?! ?2)", "wiiu": r"(?:Nintendo )?Wii U", "wii": r"(?:Nintendo )?Wii(?! ?U)",
              "gamecube": r"(?:Nintendo )?GameCube", "gc": r"(?:Nintendo )?GameCube", "n64": r"Nintendo 64"}
IMAGES = (".png", ".jpg", ".jpeg", ".webp", ".svg")
MARKER = ".switch2-addon"
SKIP = re.compile(r"help|button|sound|music|video|bezel|font|gametheme|pergame|flag|uncompressed")
LOGO = re.compile(r"logo|loghi|label|wheel|marquee|title")
PAD = re.compile(r"controller|control|\bpads?\b|joystick|manette")
CONSOLE = re.compile(r"console|device|hardware|machine|system[ _-]?\d*$|consola")
BACKGROUND = re.compile(r"background|backdrop|wallpaper|fanart|fond|^bg|poster|blur|snap")
FOLDER_SKIP = re.compile(r"icon|avatar|input")
STAGED = (".jpg", ".jpeg")


def kind_of(words, reference):
    """What a picture shows, going by its file name first and then by its folders, nearest first."""
    for word in words:
        for pattern, kind in ((LOGO, "logo"), (PAD, "pad"), (BACKGROUND, "background"), (CONSOLE, "console")):
            if pattern.search(word):
                return kind
    return None


def suffix_of(stem, reference):
    """'' for switch, '-w' for switch-w, None when the file belongs to something else."""
    if stem.lower() == reference:
        return ""
    if stem.lower().startswith(reference) and re.match(r"[-_][A-Za-z]", stem[len(reference):]):
        return stem[len(reference):]
    return None


class Art:
    def __init__(self, home):
        self.files = {"background.jpg": home / "assets/switch2-background.jpg", "logo.png": home / "assets/switch2.png",
                      "logo.svg": home / "assets/theme/logo.svg", "console.png": home / "assets/theme/console.png",
                      "controller.png": home / "assets/theme/controller.png"}
        self.stamp = max(path.stat().st_mtime for path in self.files.values())

    def open(self, name):
        with Image.open(self.files[name]) as image:
            return image.convert("RGBA")

    # -- is the theme's own logo light or dark?

    @staticmethod
    def svg_is_light(path):
        text = path.read_text(encoding="utf-8", errors="replace")[:2_000_000].lower()
        pale = r"(?:#fff(?:fff)?\b|white|#[def][0-9a-f][def][0-9a-f][def][0-9a-f])"
        light = len(re.findall(r"(?:fill|stroke)\s*[:=]\s*[\"']?\s*" + pale, text))
        painted = len(re.findall(r"(?:fill|stroke)\s*[:=]\s*[\"']?\s*(?:#[0-9a-f]{3}|[a-z]+\b(?<!none)|rgb)", text))
        return light > 0 and light * 2 >= painted

    @staticmethod
    def image_is_light(image):
        small = image.convert("RGBA").resize((64, 64))
        weight = total = 0
        pixels = small.tobytes()
        for index in range(0, len(pixels), 4):
            red, green, blue, alpha = pixels[index:index + 4]
            weight += alpha
            total += alpha * (red * 0.299 + green * 0.587 + blue * 0.114)
        return weight == 0 or total / weight > 110

    # -- drawing

    def logo(self, light):
        logo = self.open("logo.png")
        if not light:
            black = Image.new("RGBA", logo.size, (0, 0, 0, 255))
            black.putalpha(logo.getchannel("A"))
            logo = black
        return logo

    @staticmethod
    def place(canvas, item, share):
        box = (max(1, round(canvas.width * share)), max(1, round(canvas.height * share)))
        item = ImageOps.contain(item, box, Image.Resampling.LANCZOS)
        canvas.alpha_composite(item, ((canvas.width - item.width) // 2, (canvas.height - item.height) // 2))

    def background(self, size):
        # keep the console in view when the theme's picture is narrow
        centre = 0.5 if size[0] / size[1] > 1.2 else 0.83
        return ImageOps.fit(self.open("background.jpg"), size, Image.Resampling.LANCZOS, centering=(centre, 0.5))

    def draw(self, kind, reference):
        """A Switch 2 picture the size of the reference picture."""
        with Image.open(reference) as source:
            size = source.size
            see_through = "A" in source.getbands() or "transparency" in source.info
            model = source.convert("RGBA")
        if max(size) > 4096:
            size = tuple(max(1, round(side * 4096 / max(size))) for side in size)
        if see_through and reference.suffix.lower() not in STAGED:
            see_through = model.getchannel("A").resize((64, 64)).getextrema()[0] < 128
        else:
            see_through = False
        if kind == "background" or (kind is None and not see_through):
            return self.background(size)
        wide = size[0] > size[1] * 1.2
        if see_through:
            canvas = Image.new("RGBA", size, (0, 0, 0, 0))
            box = model.getchannel("A").point(lambda a: 255 if a > 16 else 0).getbbox() or (0, 0, *model.size)
            share = max((box[2] - box[0]) / model.width, (box[3] - box[1]) / model.height)
            shape = model.getchannel("A")
            filled = sum(shape.crop(box).resize((32, 32)).tobytes()) / (255 * 1024)
            wide = (box[2] - box[0]) > (box[3] - box[1]) * 1.2
            if kind is None and filled < 0.75 and (box[2] - box[0]) > (box[3] - box[1]) * 2.4:
                kind = "logo"
            if kind in (None, "logo") and filled > 0.75:
                # a solid panel: fill its shape with the Switch 2 picture
                panel = ImageEnhance.Brightness(self.background(size)).enhance(0.5 if kind else 1.0)
                canvas = panel.convert("RGBA")
                if kind:
                    self.place(canvas, self.logo(True), share * 0.7)
                canvas.putalpha(shape.resize(size))
                return canvas
        else:
            canvas = ImageEnhance.Brightness(self.background(size)).enhance(0.35).convert("RGBA")
            share = 0.8
        if kind == "logo":
            item = self.logo(self.image_is_light(model) if see_through else True)
        else:
            item = self.open("controller.png" if kind == "pad" else "console.png")
            if False:  # the Switch 2 console picture already has its controller in front
                pad = ImageOps.contain(self.open("controller.png"), (round(item.width * 1.15), item.height))
                both = Image.new("RGBA", (item.width + pad.width, item.height), (0, 0, 0, 0))
                both.alpha_composite(pad, (0, item.height - pad.height))
                both.alpha_composite(item, (pad.width, 0))
                item = both
        self.place(canvas, item, share)
        return canvas

    def make(self, kind, reference, target):
        """Writes the Switch 2 version of a reference file. Returns False when there is nothing sensible to make."""
        extension = reference.suffix.lower()
        if target.is_file() and target.stat().st_mtime >= max(self.stamp, reference.stat().st_mtime):
            return True
        target.parent.mkdir(parents=True, exist_ok=True)
        if extension == ".svg":
            if kind != "logo":
                return False
            # the logo is a picture inside the SVG, so it is used as it is on light and dark themes alike
            target.write_text(self.files["logo.svg"].read_text())
            return True
        if Image is None:
            plain = {("background", ".jpg"): "background.jpg", ("logo", ".png"): "logo.png",
                     ("console", ".png"): "console.png", ("pad", ".png"): "controller.png"}.get((kind, extension))
            if plain:
                shutil.copyfile(self.files[plain], target)
            return bool(plain)
        picture = self.draw(kind, reference)
        if extension in STAGED:
            picture.convert("RGB").save(target, "JPEG", quality=90)
        elif extension == ".webp":
            try:
                picture.save(target, "WEBP", quality=90)
            except (KeyError, OSError):
                picture.save(target, "PNG")
        else:
            picture.save(target, "PNG")
        return True


def has_target(names, suffix=""):
    return any(Path(name).stem.lower() == f"{TARGET}{suffix}".lower() and Path(name).suffix.lower() in IMAGES
               for name in names)


def scan(theme):
    """[(folder, file names)] and [system folders], leaving out what is ours."""
    flat, folders = [], []
    for directory, names, files in os.walk(theme):
        path = Path(directory)
        depth = len(path.relative_to(theme).parts)
        present = {name.lower(): name for name in names}
        reference = next((present[r] for r in REFERENCES if r in present), None)
        where = str(path.relative_to(theme)).lower()
        if reference and TARGET not in present and not SKIP.search(where) and not FOLDER_SKIP.search(where):
            folders.append((path, reference))
        names[:] = [] if depth >= 6 else [n for n in names if not n.startswith(".") and not SKIP.search(n.lower())
                                          and n.lower() not in REFERENCES and n.lower() != TARGET]
        if any(suffix_of(Path(f).stem, r) is not None for f in files for r in REFERENCES):
            flat.append((path, files))
    return flat, folders


def is_ours(path, home):
    """A link to a picture made here (in the add-on's theme-art folder). The boot service's links to the
    add-on's own logo and background are not: they count as the theme's Switch 2 artwork."""
    return path.is_symlink() and os.readlink(path).startswith(f"{home}/theme-art/")


def link_file(target, source):
    try:
        target.symlink_to(source)
    except OSError:
        shutil.copyfile(source, target)


def install(theme, art, cache):
    """Adds what is missing to one theme. Returns the number of files added."""
    added = 0
    home = cache.parent.parent
    flat, folders = scan(theme)
    for folder, files in flat:
        # the nearest console the theme has art for in this folder: the Switch first
        reference = next((r for r in REFERENCES for f in files
                          if Path(f).suffix.lower() in IMAGES and suffix_of(Path(f).stem, r) is not None), None)
        if reference is None:
            continue
        for name in files:
            # links from an earlier version of this add-on
            if is_ours(folder / name, home) and not os.readlink(folder / name).startswith(f"{cache}/"):
                (folder / name).unlink()
        files = [name for name in files if (folder / name).exists()]
        relative = folder.relative_to(theme)
        words = [part.lower() for part in reversed(relative.parts)]
        kind = kind_of(words, reference)
        for name in sorted(files):
            source = folder / name
            suffix = suffix_of(source.stem, reference)
            if source.suffix.lower() not in IMAGES or suffix is None or source.is_symlink():
                continue
            if suffix_of(source.stem, reference) is None:
                continue  # art for another of the consoles: the nearest one is the pattern
            target = folder / f"{TARGET}{suffix}{source.suffix}"
            theirs = [f for f in files if not is_ours(folder / f, home)]
            if has_target(theirs, suffix):
                continue
            made = cache / relative / target.name
            vector = source.suffix.lower() == ".svg"
            if not art.make("logo" if vector and kind is None else kind, source, made):
                continue
            if target.is_symlink() and os.readlink(target) == str(made):
                continue
            if target.is_symlink():
                target.unlink()
            link_file(target, made)
            added += 1
    for parent, reference in folders:
        added += install_folder(theme, parent, reference, art, cache)
    return added


def install_folder(theme, parent, reference, art, cache):
    """Themes with one folder per system: switch2 becomes a copy of switch (or wii, n64...) with the Switch 2
    pictures in it."""
    source, target = parent / reference, parent / TARGET
    files = [p for p in sorted(source.rglob("*")) if p.is_file()]
    if not any(p.suffix.lower() in IMAGES + (".xml",) for p in files) or len(files) > 300:
        return 0
    target.mkdir()
    made_files = []
    (target / MARKER).write_text("[]")
    for path in files:
        relative = path.relative_to(source)
        suffix = suffix_of(path.stem, reference.lower())
        name = relative if suffix is None else relative.with_name(f"{TARGET}{suffix}{path.suffix}")
        new = target / name
        new.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix.lower() == ".xml":
            new.write_text(convert_xml(path, theme, reference), encoding="utf-8")
        else:
            words = [] if suffix is not None else [path.stem.lower()]
            words += [part.lower() for part in reversed(relative.parts[:-1])]
            kind = kind_of(words, reference)
            vector = path.suffix.lower() == ".svg"
            if (kind is None and suffix is not None) or (vector and kind == "console"):
                kind = "logo" if vector else "console"
            made = cache / new.relative_to(theme)
            if kind is None or path.suffix.lower() not in IMAGES or SKIP.search(path.stem.lower()):
                link_file(new, path)
            elif art.make(kind, path, made):
                link_file(new, made)
            else:
                continue
        made_files.append(str(name))
    (target / MARKER).write_text(json.dumps(made_files))
    return len(made_files)


def convert_xml(path, theme, reference):
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    text = re.sub(rf"(?i)\b{FULL_NAMES.get(reference.lower(), reference)}\b", "Nintendo Switch 2", text)

    def point(match):
        """Follows a path to the switch2 file when there is one, or will be one, and leaves it otherwise."""
        value = match.group(1)
        swapped = re.sub(rf"(?i)(?<![a-z0-9]){reference}(?![a-z0-9])", TARGET, value)
        if swapped == value or "$" in value:
            return match.group(0)
        base = path.parent.parent / TARGET if path.parent.name.lower() == reference.lower() else path.parent
        wanted = Path(os.path.normpath(base / swapped))
        own = path.parent / value
        if wanted.exists() or os.path.normpath(own).startswith(f"{path.parent}{os.sep}"):
            return match.group(0).replace(value, swapped)
        return match.group(0)

    return re.sub(r">\s*([./~][^<>]*?)\s*<", point, text)


def uninstall(theme, cache):
    for directory, names, files in os.walk(theme):
        path = Path(directory)
        if MARKER in files:
            for name in json.loads((path / MARKER).read_text()) + [MARKER]:
                (path / name).unlink(missing_ok=True)
            for inner, _, _ in os.walk(path, topdown=False):
                try:
                    os.rmdir(inner)
                except OSError:
                    pass
            names[:] = []
            continue
        for name in files:
            file = path / name
            if name.lower().startswith(TARGET) and is_ours(file, cache.parent.parent):
                file.unlink()
