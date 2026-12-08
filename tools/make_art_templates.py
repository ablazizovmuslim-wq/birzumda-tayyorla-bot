"""🖼 Art shablonlar (har darajada 30 ta: Start 46–75 · Pro 86–115 · Premium 121–150) — eski motivli shablonlar o'rniga.

Ishga tushirish:  python tools/make_art_templates.py
Natija: themes_extra.json yangilanadi (art maydoni bilan), bg_t/bg_c/bg_a4{n}.jpg, tpl_s/tpl_c/th_s/th_c{n}.jpg,
tpl_sheet_{tier}{1,2}.jpg, tpl_csheet{1..6}.jpg va index.html dagi TPL_EXTRA.
"""
import json
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tools"))
import art_design as AD  # noqa: E402
import make_templates as MT  # noqa: E402


def badge(img, n, name, tier):
    W, H = img.size
    k = W / 1280
    b = Image.new("RGBA", img.size, (0, 0, 0, 0)); bd = ImageDraw.Draw(b)
    lab, col = MT.TIER_BADGE[tier]
    txt = f"№{n} · {name}"
    tw = bd.textlength(txt, font=MT.F(15 * k)); lw = bd.textlength(lab, font=MT.F(11 * k))
    x1 = W - 14 * k; x0 = x1 - tw - lw - 60 * k
    bd.rounded_rectangle((x0, 10 * k, x1, 44 * k), radius=17 * k, fill=(10, 10, 14, 235))
    bd.text((x0 + 16 * k, 27 * k), txt, font=MT.F(15 * k), fill=(255, 255, 255), anchor="lm")
    bd.rounded_rectangle((x1 - lw - 28 * k, 16 * k, x1 - 8 * k, 38 * k), radius=11 * k, fill=col + (255,))
    bd.text((x1 - lw / 2 - 18 * k, 27 * k), lab, font=MT.F(11 * k), fill=(15, 15, 15), anchor="mm")
    return Image.alpha_composite(img.convert("RGBA"), b).convert("RGB")


def main():
    plan = AD.plan_templates()
    ex_path = ROOT / "themes_extra.json"
    extra = json.loads(ex_path.read_text(encoding="utf-8"))
    only = [a for a in sys.argv[1:] if a in ("start", "pro", "premium")]
    for n, e in plan.items():
        extra[str(n)] = e
        if only and e["tier"] not in only:
            continue
        var = e["art"]
        fam = var["fam"]
        AD.compose(fam, "cover", None, n, var).convert("RGB").resize((1600, 900)).save(ROOT / f"bg_t{n}.jpg", quality=86)
        AD.compose(fam, "content", None, n, var).convert("RGB").resize((1600, 900)).save(ROOT / f"bg_c{n}.jpg", quality=86)
        AD.compose_a4(var, n).save(ROOT / f"bg_a4{n}.jpg", quality=88)
        im = AD.preview_img(fam, "Sun'iy intellekt ta'limda", "Zamonaviy texnologiyalar o'quv jarayonini qanday o'zgartirmoqda",
                            "Aliyev Ali · 101-guruh", None, n, var, watermark=False).convert("RGB").resize((1280, 720), Image.LANCZOS)
        sp = badge(im, n, e["names"]["uz"], e["tier"])
        sp.save(ROOT / f"tpl_s{n}.jpg", quality=86)
        sp.resize((384, 216), Image.LANCZOS).save(ROOT / f"th_s{n}.jpg", quality=82)
        cp = MT.cover_preview(n, e["names"]["uz"], e["tier"], e["pal"], ROOT / f"bg_a4{n}.jpg")
        cp.save(ROOT / f"tpl_c{n}.jpg", quality=86)
        cp.resize((224, 317), Image.LANCZOS).save(ROOT / f"th_c{n}.jpg", quality=82)
        print("ok", n, e["tier"], e["names"]["uz"], flush=True)
    extra = {k: extra[k] for k in sorted(extra, key=int)}
    ex_path.write_text(json.dumps(extra, ensure_ascii=False, indent=1), encoding="utf-8")
    # varaqlar
    TT = {"start": "START", "pro": "PROFESSIONAL", "premium": "PREMIUM"}
    ci = 1
    for tier, nums in MT.TIER_SETS.items():
        for part in range(2):
            chunk = nums[part * 25:(part + 1) * 25]
            MT.sheet([ROOT / f"tpl_s{x}.jpg" for x in chunk], f"{TT[tier]} shablonlari ({part + 1}/2) · №{chunk[0]}…№{chunk[-1]}",
                     ROOT / f"tpl_sheet_{tier}{part + 1}.jpg")
            MT.sheet([ROOT / f"tpl_c{x}.jpg" for x in chunk], f"Muqova · {TT[tier]} ({part + 1}/2)", ROOT / f"tpl_csheet{ci}.jpg",
                     cols=7, cw=200, ch=283)
            ci += 1
    # Mini App: TPL_EXTRA
    code = {"start": "s", "pro": "p", "premium": "m"}
    js = {k: [code[v["tier"]], v["names"]["uz"], v["names"]["ru"], v["names"]["en"]] for k, v in extra.items()}
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    html = re.sub(r"const TPL_EXTRA = \{.*?\};", "const TPL_EXTRA = " + json.dumps(js, ensure_ascii=False, separators=(",", ":")) + ";",
                  html, count=1, flags=re.S)
    (ROOT / "index.html").write_text(html, encoding="utf-8")
    print("tayyor")


if __name__ == "__main__":
    main()
