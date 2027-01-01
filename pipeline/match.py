"""Find roster people named in a video's title/description."""
import re, unicodedata

COMMON = set("""gates page brin cook jobs ford bloomberg ma lee wang zhang li chen liu yang huang wu zhou
smith johnson brown jones miller davis wilson moore taylor anderson thomas jackson white harris martin
thompson young allen king wright scott green baker adams nelson hill campbell mitchell roberts carter
phillips evans turner torres parker collins edwards stewart morris murphy cook rogers morgan peterson
cooper reed bailey bell gomez kelly howard ward cox diaz richardson wood watson brooks bennett gray james
hughes price sanders myers long ross foster koch walton mars march may love rich gold stone money
singh kumar shah patel gupta jain bajaj mittal agarwal kapoor mehta tata bansal
schwarz albrecht porsche quandt kim park choi""".split())


def norm(s):
    s = unicodedata.normalize("NFKC", s or "")
    return s.replace("’", "'").replace("‘", "'")


def strip_accents(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def name_variants(person):
    famous = person.get("sitelinks", 0) >= 30
    names = {person["name"]}
    for a in person.get("aliases", []) or []:
        toks_ = a.split()
        # skip "M. Gates"-style aliases: an initial plus a surname collides with relatives and namesakes
        if len(toks_) == 2 and re.fullmatch(r"[A-Z]\.?", toks_[0]):
            continue
        if len(a) >= 5 and (" " in a.strip() or not a.isascii()):
            names.add(a)
    for a in person.get("labels_other", []) or []:
        if len(a) >= 2:
            names.add(a)
    out = set()
    for n in names:
        n = norm(n).strip()
        n = re.sub(r"\s*\(.*?\)\s*", " ", n).strip()
        if not n:
            continue
        out.add(n)
        out.add(strip_accents(n))
        # drop middle initials: "Jeffrey P. Bezos" -> "Jeffrey Bezos"
        short = re.sub(r"\s+[A-Z]\.(\s+[A-Z]\.)*\s+", " ", n)
        if famous or len(short.split()) > 2:
            out.add(short)
        # drop generational suffix
        out.add(re.sub(r",?\s+(Jr\.?|Sr\.?|III|II|IV)$", "", n))
    return {o for o in out if len(o) >= 4 or not o.isascii()}


TOK = re.compile(r"[^\s\-\u2013\u2014:|｜,.!?()\[\]\"'\u201c\u201d\u2018\u2019/&+#@;]+")


def toks(text):
    return [(m.group(0), m.start()) for m in TOK.finditer(text)]


class Matcher:
    """Token n-gram lookup (fast for thousands of names): name tuple -> qid."""

    def __init__(self, people):
        self.full = {}      # tuple(lower tokens) -> qid
        self.surname = {}   # lower surname -> qid (only safe, famous ones)
        self.maxn = 1
        sur_count = {}
        for p in people:
            for v in name_variants(p):
                key = tuple(t.lower() for t, _ in toks(strip_accents(v)))
                if not key or (len(key) == 1 and key[0].isascii()):
                    continue
                self.full.setdefault(key, p["qid"])
                self.maxn = max(self.maxn, len(key))
            parts = strip_accents(norm(p["name"])).split()
            if len(parts) >= 2:
                sur_count[parts[-1].lower()] = sur_count.get(parts[-1].lower(), 0) + 1
        for p in people:
            parts = strip_accents(norm(p["name"])).split()
            if len(parts) >= 2:
                sn = parts[-1].lower()
                if (sur_count[sn] == 1 and len(sn) >= 5 and sn not in COMMON and sn.isalpha()
                        and p.get("sitelinks", 0) >= 90):
                    self.surname[sn] = p["qid"]
        self.maxn = min(self.maxn, 7)
        self.lowfame = {p["qid"] for p in people if p.get("sitelinks", 0) < 40}
        self.obscure = {p["qid"] for p in people if p.get("sitelinks", 0) < 10}   # name-collision risk

    def find(self, text, with_pos=False):
        """Ordered list of (qid, how[, pos]) with how in {full, surname}."""
        flat = strip_accents(norm(text))
        tk = toks(flat)
        low = [t.lower() for t, _ in tk]
        hits, used = [], set()
        i = 0
        while i < len(tk):
            for n in range(min(self.maxn, len(tk) - i), 0, -1):
                q = self.full.get(tuple(low[i:i + n]))
                if q and q in self.lowfame and i > 0:
                    prev, ppos = tk[i - 1]
                    if prev[:1].isupper() and prev.isalpha() and flat[ppos + len(prev):tk[i][1]] == " " and \
                            prev not in ("CEO", "Chairman", "Founder", "Billionaire", "Entrepreneur", "Investor", "Chair", "Dr", "Sir", "Lord", "With", "And", "Ft", "Feat", "Featuring", "With"):
                        q = None
                if q:
                    hits.append((tk[i][1], q, "full", tk[i + n - 1][1] + len(tk[i + n - 1][0])))
                    used.update(range(i, i + n))
                    i += n - 1
                    break
            i += 1
        seen = {h[1] for h in hits}
        for i, (t, pos) in enumerate(tk):
            q = self.surname.get(low[i])
            if not q or q in seen or i in used:
                continue
            nxt = tk[i + 1][0] if i + 1 < len(tk) else ""
            prev = tk[i - 1][0] if i > 0 else ""
            gap_next = flat[pos + len(t):tk[i + 1][1]] if i + 1 < len(tk) else ""
            gap_prev = flat[tk[i - 1][1] + len(prev):pos] if i > 0 else ""
            if (nxt[:1].isupper() and nxt.isalpha() and gap_next.strip() == "") or \
               (prev[:1].isupper() and prev.isalpha() and gap_prev.strip() in ("", ".") and prev not in ("CEO", "Chairman", "Founder", "Mr", "Ms", "Mrs", "Dr", "Sir", "Billionaire")):
                continue
            if t[:1].isupper():
                hits.append((pos, q, "surname", pos + len(t)))
        hits.sort()
        out, s2 = [], set()
        for pos, q, how, end in hits:
            if q not in s2:
                s2.add(q); out.append((q, how) if not with_pos else (q, how, pos, end))
        return out

    def roles(self, title):
        """Split title hits into speakers and mere mentions, using title structure.
        "Guest: topics, Other Name | Show"  -> Guest speaks, Other Name is a topic.
        "Google CEO on Elon Musk"           -> Elon Musk is a topic.
        Returns (speakers[(qid,how)], mentions[qid], head_is_other_person)."""
        flat = strip_accents(norm(title))
        hits = self.find(title, with_pos=True)
        if not hits:
            return [], [], False
        m = re.match(r"^([^:|｜]{3,70}?)\s*[:｜|]\s", flat)
        head_end = m.end(1) if m else -1
        head = m.group(1) if m else ""
        generic = re.fullmatch(r"(?i)\W*(exclusive|full|interview|full interview|watch|breaking|live|update|update:?|special|in conversation|podcast|episode \d+|ep\.? ?\d+|#\d+|keynote|replay|video|new|bonus|part \d+|the [\w ]{0,25}(show|podcast)|[\w ]{0,30}(summit|conference|forum)\s*\d{0,4})\W*", head or "") is not None
        speakers, mentions = [], []
        prev_end, prev_mention = None, False
        for q, how, pos, end in hits:
            # "The Problem Solver for Elon Musk, Jay-Z & Tom Brady": everyone in the list is a topic if the first one is
            if prev_mention and re.fullmatch(r"\s*(?:,|&|and|,\s*and|,\s*&)\s*", flat[prev_end:pos]):
                mentions.append(q); prev_end = end
                continue
            pre = flat[max(0, pos - 14):pos].lower()
            topic_word = re.search(r"\b(on|about|vs\.?|versus|against|to|slams|blasts|praises|calls|says|responds to|reacts to|why|how|and his|meets?|with|does|did|is|can|will|what|for|of|from|inside|like|than|beat|beats|after|without|changed|shaped|made|defined|remembering|remembers|honoring|understanding|following|recapping|tribute to|mourns|the life of|the story of|the mind of|the genius of|secrets of|the rise of|the fall of|biography of|investigated|probed|sued|fired|blamed|attacked|criticized|criticises|criticizes|praised|thanks|backs|hires|meets with)\s+$", pre)
            possessive = re.match(r"(?:'s|’s|')\s+\w", flat[end:end + 5]) is not None   # "Musk's pay package" = topic
            if possessive and re.match(r"(?:'s|’s|')\s+(?:(?:19|20)\d\d\s+)?(?:\w+\s+){0,2}?(address|speech|keynote|interview|talk|lecture|remarks|commencement|conversation|podcast|q&a|fireside|testimony|opening statement|presentation)\b", flat[end:end + 60], re.I) and \
                    __import__("rules").OPENER.match(flat[:pos]):
                possessive = False   # "Steve Jobs' 2005 Stanford Commencement Address" = he speaks
            if possessive:
                topic_word = topic_word or True
            prev_end, prev_mention = end, False
            in_head = head_end >= 0 and pos < head_end and not topic_word
            after_head = head_end >= 0 and pos > head_end and not generic
            if in_head or (not after_head and not topic_word):
                speakers.append((q, how))
            elif topic_word and topic_word is not True and topic_word.group(1) in ("with", "meets", "meet") and not after_head:
                speakers.append((q, how))   # "in conversation with X", "X meets Y"
            elif re.search(r"\w+\s+\w+\s+\w+.*:\s+(?:[\w.'&-]+\s+){0,4}$", flat[:pos]) and re.fullmatch(r"[\W\d]*(?:\|.*)?", flat[end:]) and not topic_word:
                speakers.append((q, how))   # "China is using economics as a weapon: Entrepreneur Palmer Luckey"
            else:
                mentions.append(q)
                prev_mention = True
        head_other = bool(m) and not generic and not any(h[2] < head_end for h in hits) and \
            re.fullmatch(r"(?:[A-Z][\w.'-]+\s?){2,4}", head.strip()) is not None
        if head_other:  # "Walter Isaacson: Elon Musk, ..." -> someone else is the guest
            mentions += [q for q, _ in speakers]
            speakers = []
        return speakers, list(dict.fromkeys(mentions)), head_other
