"""Just enough Markdown for the digests: #/##, paragraphs, lists, links, bold, italics, ---."""
import html, re


def inline(s):
    s = html.escape(s, quote=False)
    s = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+|/[^)\s]*)\)", r'<a href="\2">\1</a>', s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)", r"<i>\1</i>", s)
    return s


def render(md):
    out, para, ul = [], [], False

    def flush():
        nonlocal para
        if para:
            out.append("<p>" + inline(" ".join(para)) + "</p>")
            para = []
    for line in md.splitlines():
        l = line.rstrip()
        if not l:
            flush()
            if ul:
                out.append("</ul>"); ul = False
            continue
        m = re.match(r"^(#{1,3})\s+(.*)", l)
        if m:
            flush(); n = len(m.group(1)); out.append(f"<h{n}>{inline(m.group(2))}</h{n}>"); continue
        if l.strip() == "---":
            flush(); out.append("<hr>"); continue
        if re.match(r"^[-*]\s+", l):
            flush()
            if not ul:
                out.append("<ul>"); ul = True
            out.append("<li>" + inline(re.sub(r"^[-*]\s+", "", l)) + "</li>"); continue
        para.append(l)
    flush()
    if ul:
        out.append("</ul>")
    return "\n".join(out)
