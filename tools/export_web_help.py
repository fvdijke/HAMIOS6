"""Zet de help van de app op de website (hamios.space/help.html).

    python tools/export_web_help.py [pad/naar/Hamios-Website]

Schrijft per taal help/<taal>.json (onderwerpen met html) en kopieert de
help-afbeeldingen naar help/img/<taal>/. Opnieuw draaien als de help verandert;
de onderwerpen komen uit hud/help6.topics(), dus app en site blijven gelijk."""

import json
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from hud import help6                                   # noqa: E402

LANGS = ("en", "nl", "de", "fr")


def slug(title: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return s or "topic"


def web_html(html: str, lang: str) -> str:
    """Qt-opmaak van de help omzetten naar opmaak voor de site."""
    html = re.sub(r"<img src='([a-z]{2})/([a-z0-9_]+)\.jpg' width='\d+'>",
                  lambda m: f"<img src='help/img/{m.group(1)}/{m.group(2)}.jpg' alt='' loading='lazy'>", html)
    html = html.replace("<table cellspacing='0' cellpadding='0'>", "<table class='figcap'>")
    html = html.replace("<td valign='top' style='padding:3px 10px 3px 0'>", "<td class='n'>")
    html = html.replace("<td style='padding:3px 0'>", "<td>")
    html = re.sub(r"<span style='background:#ff9a1f; color:#1a0f00; font-weight:700;'>&nbsp;(\d+)&nbsp;</span>",
                  r"<span class='num'>\1</span>", html)
    assert "style=" not in html, "onbekende inline-opmaak in de help"
    return html.strip()


def main(site: str) -> int:
    from modules.i18n import set_language
    ids = [slug(t) for _c, t, _h in help6.topics("en")]
    assert len(ids) == len(set(ids)), "dubbele onderwerp-id"
    out_dir = os.path.join(site, "help")
    for lang in LANGS:
        set_language(lang)
        tps = help6.topics(lang)
        assert len(tps) == len(ids), lang
        data = [{"id": i, "cat": c, "title": t, "html": web_html(h, lang)} for i, (c, t, h) in zip(ids, tps)]
        os.makedirs(os.path.join(out_dir, "img", lang), exist_ok=True)
        with open(os.path.join(out_dir, f"{lang}.json"), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        src = os.path.join(help6.help_img_dir(), lang)
        for name in sorted(os.listdir(src)):
            if name.endswith(".jpg"):
                shutil.copy2(os.path.join(src, name), os.path.join(out_dir, "img", lang, name))
        print(f"{lang}: {len(data)} onderwerpen")
    set_language("en")
    return 0


if __name__ == "__main__":
    default = os.path.join(os.path.dirname(ROOT), "Hamios-Website")
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else default))
