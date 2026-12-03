"""Build the project website from README.md.

    pip install "markdown==3.7"
    python site/build.py --out _site

The page is the README rendered to HTML, with a title, description and
structured data for search engines. Relative links in the README point to
the files on GitHub, and code spans that name a file or folder in the
repository become links to it. SEARCH_CONSOLE_TOKEN goes into the
google-site-verification meta tag that verifies the site in Google Search
Console (HTML tag method).
"""

import argparse
import datetime
import html
import json
import re
import shutil
import string
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent.parent
HERE = Path(__file__).resolve().parent

REPO = "Gix210/verbalized-monte-carlo"
REPO_URL = f"https://github.com/{REPO}"
BRANCH = "main"
SITE_URL = "https://gix210.github.io/verbalized-monte-carlo/"

TITLE = "Verbalized Monte Carlo (VMC): LLM forecasts by simulation"
DESCRIPTION = (
    "Verbalized Monte Carlo (VMC) has an LLM give quantiles for each input of a "
    "Fermi problem and combines them by quasi-Monte Carlo simulation, tested "
    "against direct elicitation on 326 questions."
)
SEARCH_CONSOLE_TOKEN = "5uiqyTIB_Rf-mmb8pGDE_n4cJMwXLvgEcVJN7sgrO6k"


def author_from_license():
    m = re.search(r"Copyright \(c\) \d{4}\s+(.+)", (ROOT / "LICENSE").read_text())
    return m.group(1).strip() if m else None


def repo_link(path):
    """GitHub URL for a path in the repository, or None if it does not exist."""
    clean = path.strip().lstrip("./")
    if not clean or clean.startswith(("-", "/")) or ".." in clean.split("/"):
        return None
    target = ROOT / clean
    if target.is_dir():
        return f"{REPO_URL}/tree/{BRANCH}/{clean.rstrip('/')}"
    if target.is_file():
        return f"{REPO_URL}/blob/{BRANCH}/{clean}"
    return None


def fix_links(body):
    def href(m):
        url = html.unescape(m.group(1))
        if re.match(r"[a-z][a-z0-9+.-]*:|#", url):
            return m.group(0)
        path, _, frag = url.partition("#")
        new = repo_link(path) or f"{REPO_URL}/blob/{BRANCH}/{path}"
        return f'href="{html.escape(new + ("#" + frag if frag else ""))}"'

    body = re.sub(r'href="([^"]*)"', href, body)

    def code(m):
        text = html.unescape(m.group(1))
        looks_like_path = re.fullmatch(r"[\w.\-/]+", text) and (
            "/" in text or re.search(r"\.[A-Za-z]\w*$", text)
        )
        url = repo_link(text) if looks_like_path else None
        return f'<a href="{html.escape(url)}">{m.group(0)}</a>' if url else m.group(0)

    # Leave code blocks and code that is already inside a link alone.
    parts = re.split(r"(<pre\b.*?</pre>|<a\b.*?</a>)", body, flags=re.S)
    for i in range(0, len(parts), 2):
        parts[i] = re.sub(r"<code>([^<]+)</code>", code, parts[i])
    return "".join(parts)


def contents_nav(toc_tokens):
    items = []
    for top in toc_tokens:
        for h2 in top.get("children", []) if top["level"] == 1 else [top]:
            items.append(f'<li><a href="#{h2["id"]}">{h2["name"]}</a></li>')
    if not items:
        return ""
    return (
        '<nav class="contents" aria-label="Contents">\n<h2>Contents</h2>\n<ol>\n'
        + "\n".join(items)
        + "\n</ol>\n</nav>\n"
    )


def build(out):
    md = markdown.Markdown(
        extensions=["tables", "fenced_code", "toc", "sane_lists"],
        extension_configs={"toc": {"toc_depth": "1-2"}},
        output_format="html",
    )
    body = md.convert((ROOT / "README.md").read_text(encoding="utf-8"))
    body = fix_links(body)
    body = body.replace("<table>", '<div class="table-wrap"><table>').replace(
        "</table>", "</table></div>"
    )
    nav = contents_nav(md.toc_tokens)
    first_h2 = body.find("<h2")
    if nav and first_h2 != -1:
        body = body[:first_h2] + nav + body[first_h2:]

    author = author_from_license()
    data = {
        "@context": "https://schema.org",
        "@type": "SoftwareSourceCode",
        "name": "Verbalized Monte Carlo (VMC)",
        "alternateName": ["VMC", "Verbalised Monte Carlo"],
        "description": DESCRIPTION,
        "url": SITE_URL,
        "codeRepository": REPO_URL,
        "programmingLanguage": "Python",
        "license": "https://opensource.org/licenses/MIT",
    }
    if author:
        data["author"] = {"@type": "Person", "name": author, "url": f"https://github.com/{REPO.split('/')[0]}"}

    token = SEARCH_CONSOLE_TOKEN.strip()
    if token and not re.fullmatch(r"[\w-]+", token):
        raise SystemExit("SEARCH_CONSOLE_TOKEN should be the content value only, e.g. AbC123-xyz")
    verification = f'<meta name="google-site-verification" content="{token}">\n' if token else ""

    page = string.Template((HERE / "template.html").read_text(encoding="utf-8")).substitute(
        title=html.escape(TITLE),
        description=html.escape(DESCRIPTION),
        site_url=SITE_URL,
        repo_url=REPO_URL,
        verification=verification,
        json_ld=json.dumps(data, indent=2).replace("</", "<\\/"),
        css=(HERE / "style.css").read_text(encoding="utf-8"),
        body=body,
        year=datetime.date.today().year,
    )

    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    (out / "index.html").write_text(page, encoding="utf-8")
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    (out / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"  <url><loc>{SITE_URL}</loc><lastmod>{today}</lastmod></url>\n"
        "</urlset>\n",
        encoding="utf-8",
    )
    print(f"wrote {out / 'index.html'} and {out / 'sitemap.xml'}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=ROOT / "_site")
    build(ap.parse_args().out)
