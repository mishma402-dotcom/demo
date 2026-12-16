"""cv_parser.py - pull profile details out of an uploaded CV (PDF, DOCX, DOC, TXT).

No internet and no AI service is used. Text is extracted locally, then simple rules find:
full name, email, phone, LinkedIn / website, designation (current title), skills, education,
experience, address and a short summary. Anything not found is left blank so the employee can type it.

PDF text needs `pypdf` (in requirements.txt). DOCX is read directly from its XML. Old binary .DOC
files are read on a best-effort basis (printable text only).
"""
import html
import re
import zipfile

SECTION_ALIASES = {
    "summary": ("summary", "profile", "professional summary", "career objective", "objective", "about me",
                "about", "personal statement", "career summary", "profile summary"),
    "skills": ("skills", "technical skills", "key skills", "core skills", "skill set", "competencies",
               "core competencies", "expertise", "areas of expertise", "tools", "technologies", "it skills"),
    "education": ("education", "academic", "academics", "qualification", "qualifications",
                  "academic qualification", "academic qualifications", "educational background", "education & training"),
    "experience": ("experience", "work experience", "professional experience", "employment history",
                   "work history", "career history", "employment", "professional background", "internships",
                   "internship", "experience & projects"),
    "address": ("address", "contact", "contact details", "personal information", "personal details",
                "contact information"),
    "other": ("projects", "certifications", "certificates", "languages", "hobbies", "interests",
              "references", "achievements", "awards", "declaration", "publications", "courses", "training"),
}
_HEADING_LOOKUP = {alias: key for key, aliases in SECTION_ALIASES.items() for alias in aliases}

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:\+?\d[\d\s\-().]{8,17}\d)")
LINKEDIN_RE = re.compile(r"(?:https?://)?(?:[a-z]{2,3}\.)?linkedin\.com/[^\s,;|)]+", re.I)
URL_RE = re.compile(r"(?:https?://|www\.)[^\s,;|)]+", re.I)
TITLE_WORDS = ("developer", "engineer", "manager", "officer", "designer", "accountant", "analyst",
               "consultant", "executive", "assistant", "intern", "specialist", "administrator", "coordinator",
               "teacher", "lecturer", "architect", "lead", "director", "supervisor", "technician", "marketer",
               "representative", "associate", "programmer", "scientist", "clerk", "operator", "agent", "head",
               "hr", "sales", "graphic", "full stack", "frontend", "backend", "devops", "qa")


# ------------------------------------------------------------------ text extraction
def _pdf_text(path):
    try:
        from pypdf import PdfReader
    except ImportError:
        try:
            from PyPDF2 import PdfReader  # older name
        except ImportError:
            return ""
    try:
        reader = PdfReader(path)
        return "\n".join((p.extract_text() or "") for p in reader.pages[:8])
    except Exception:
        return ""


def _docx_text(path):
    try:
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8", "ignore")
    except Exception:
        return ""
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"<w:tab/>", "\t", xml)
    xml = re.sub(r"<w:br[^>]*/>", "\n", xml)
    return html.unescape(re.sub(r"<[^>]+>", "", xml))


def _doc_text(path):
    try:
        with open(path, "rb") as fh:
            raw = fh.read(3_000_000)
    except OSError:
        return ""
    # Word 97 stores text as UTF-16LE or cp1252 runs: keep readable runs only.
    parts = re.findall(rb"(?:[\x20-\x7e]\x00){4,}", raw)
    text = "\n".join(p.decode("utf-16le", "ignore") for p in parts)
    if len(text) < 200:
        text += "\n" + "\n".join(p.decode("latin-1") for p in re.findall(rb"[\x20-\x7e\r\n\t]{6,}", raw))
    return text


def extract_text(path):
    low = path.lower()
    if low.endswith(".pdf"):
        text = _pdf_text(path)
    elif low.endswith(".docx"):
        text = _docx_text(path)
    elif low.endswith(".doc"):
        text = _doc_text(path)
    else:
        try:
            with open(path, encoding="utf-8", errors="ignore") as fh:
                text = fh.read(500_000)
        except OSError:
            text = ""
    text = text.replace("\r", "\n").replace("•", "\n• ").replace("", "\n• ")
    return re.sub(r"[ \t ]+", " ", text)


# ------------------------------------------------------------------ parsing
def _clean_lines(text):
    return [ln.strip(" \t•·-–—|*") for ln in text.split("\n") if ln.strip(" \t•·-–—|*")]


def _heading_key(line):
    t = re.sub(r"[^a-z& ]", "", line.lower()).strip()
    if not t or len(t) > 40:
        return None
    return _HEADING_LOOKUP.get(t)


def _looks_like_name(line):
    if EMAIL_RE.search(line) or any(ch.isdigit() for ch in line) or len(line) > 45:
        return False
    words = [w for w in re.split(r"\s+", line) if w]
    if not 2 <= len(words) <= 5:
        return False
    if _heading_key(line) or any(w.lower() in ("curriculum", "vitae", "resume", "cv") for w in words):
        return False
    return all(re.fullmatch(r"[A-Za-z][A-Za-z.'\-]*", w) for w in words)


def _title_case(s):
    return " ".join(w if w.isupper() and len(w) <= 3 else w.capitalize() for w in s.split())


def _phone(text):
    for m in PHONE_RE.finditer(text):
        raw = m.group(0)
        digits = re.sub(r"\D", "", raw)
        if 10 <= len(digits) <= 15 and not re.fullmatch(r"(19|20)\d{2}\D+(19|20)\d{2}", raw.strip()):
            return raw.strip()
    return ""


def _join(lines, limit, sep="\n"):
    out = sep.join(lines).strip()
    return out[:limit].rsplit(" ", 1)[0] if len(out) > limit else out


def parse_text(text):
    lines = _clean_lines(text)
    result = {k: "" for k in ("full_name", "email", "phone", "social_linkedin", "social_website",
                              "designation", "skills", "education", "experience", "address", "bio")}
    if not lines:
        return result

    m = EMAIL_RE.search(text)
    result["email"] = m.group(0) if m else ""
    result["phone"] = _phone(text)
    m = LINKEDIN_RE.search(text)
    if m:
        link = m.group(0)
        result["social_linkedin"] = link if link.lower().startswith("http") else "https://" + link
    for m in URL_RE.finditer(text):
        u = m.group(0)
        if "linkedin.com" not in u.lower():
            result["social_website"] = u if u.lower().startswith("http") else "https://" + u
            break

    # Name: first name-like line near the top.
    for ln in lines[:12]:
        if _looks_like_name(ln):
            result["full_name"] = _title_case(ln)
            break

    # Sections.
    sections, current = {}, None
    for ln in lines:
        key = _heading_key(ln.rstrip(":"))
        if key is None and ":" in ln[:30]:
            head, rest = ln.split(":", 1)
            key2 = _heading_key(head)
            if key2:
                current = key2
                if rest.strip():
                    sections.setdefault(current, []).append(rest.strip())
                continue
        if key:
            current = key
            continue
        if current:
            sections.setdefault(current, []).append(ln)

    skills = sections.get("skills", [])
    if skills:
        items = []
        for s in skills[:25]:
            items += [x.strip() for x in re.split(r"[,;|•·]", s) if 1 < len(x.strip()) <= 60]
        seen, uniq = set(), []
        for it in items:
            if it.lower() not in seen:
                seen.add(it.lower())
                uniq.append(it)
        result["skills"] = ", ".join(uniq[:40])[:1000]
    result["education"] = _join(sections.get("education", [])[:6], 300, "; ")
    result["experience"] = _join(sections.get("experience", [])[:18], 1500)
    result["bio"] = _join(sections.get("summary", [])[:6], 1000, " ")

    # Address: a line containing "address" or the contact section line with a comma and no email.
    for ln in lines[:40]:
        if re.match(r"(?i)^(address|location|residence)\s*[:\-]", ln):
            result["address"] = ln.split(":", 1)[-1].split("-", 1)[-1].strip()[:200] if ":" in ln else ln[:200]
            break
    if not result["address"]:
        for ln in sections.get("address", [])[:6]:
            if "," in ln and not EMAIL_RE.search(ln) and not _phone(ln):
                result["address"] = ln[:200]
                break

    # Designation: line just after the name, or first line in the experience block with a title word.
    cand = []
    if result["full_name"]:
        for i, ln in enumerate(lines[:12]):
            if _title_case(ln) == result["full_name"] and i + 1 < len(lines):
                cand.append(lines[i + 1])
                break
    cand += sections.get("experience", [])[:4]
    for c in cand:
        low = c.lower()
        if len(c) <= 70 and not EMAIL_RE.search(c) and any(w in low for w in TITLE_WORDS):
            result["designation"] = re.split(r"\s[|@–—-]\s|,| at ", c)[0].strip()[:100]
            break
    return result


def parse_cv(path):
    """Returns (fields: dict, text_length: int)."""
    text = extract_text(path)
    return parse_text(text), len(text.strip())
