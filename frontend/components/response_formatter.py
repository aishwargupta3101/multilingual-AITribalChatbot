"""
Language-agnostic response formatting helpers for Tribal AI Chatbot.
Presentation-only: does not translate, summarize, or intentionally remove content.
"""
import re
from typing import Optional

SUPPORTED_LANGUAGE_ALIASES = {
    "en": "english", "eng": "english", "hi": "hindi", "hin": "hindi",
    "mni": "manipuri", "mni_beng": "manipuri", "manipuri_beng": "manipuri",
    "manipuri_bengali": "manipuri", "meitei": "manipuri",
    "mni_mtei": "manipuri_mtei", "meitei_mayek": "manipuri_mtei",
    "manipuri_meitei": "manipuri_mtei", "tai_khamti": "tai_khamti",
}

def normalize_language(language: Optional[str]) -> str:
    value = str(language or "").strip().lower().replace("-", "_").replace(" ", "_")
    return SUPPORTED_LANGUAGE_ALIASES.get(value, value)

def _repair_heading_spacing(text: str) -> str:
    lines, output, in_fence = text.split("\n"), [], False
    for line in lines:
        stripped = line.lstrip()
        if stripped.startswith(("```", "~~~")):
            in_fence = not in_fence
            output.append(line)
            continue
        if not in_fence and not line.lstrip().startswith("|"):
            match = re.match(r"^(\s{0,3}#{1,6})(?!#)(?=\S)(\S.*)$", line)
            if match:
                line = f"{match.group(1)} {match.group(2)}"
        output.append(line)
    return "\n".join(output)



def _format_flat_java_code(code: str) -> str:
    """Best-effort formatting for a flattened, single-line Java code fence."""
    code = code.replace("\\n", "\n").replace("\\r", "\n")
    if "\n" in code.strip() or not code.strip():
        return code
    out, indent, parens = [], 0, 0
    buf, quote, block_comment, line_comment = "", None, False, False
    i = 0

    def flush():
        nonlocal buf
        value = buf.strip()
        if value:
            out.append("    " * max(indent, 0) + value)
        buf = ""

    while i < len(code):
        ch = code[i]
        nxt = code[i + 1] if i + 1 < len(code) else ""
        if line_comment:
            buf += ch
            if ch == "\n":
                flush()
                line_comment = False
            i += 1
            continue
        if block_comment:
            buf += ch
            if ch == "*" and nxt == "/":
                buf += nxt
                i += 2
                block_comment = False
                flush()
                continue
            i += 1
            continue
        if quote:
            buf += ch
            if ch == "\\\\" and nxt:
                buf += nxt
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ('"', "\'"):
            quote = ch
            buf += ch
        elif ch == "/" and nxt == "*":
            buf += "/*"
            i += 2
            block_comment = True
            continue
        elif ch == "/" and nxt == "/":
            buf += "//"
            i += 2
            line_comment = True
            continue
        elif ch == "(":
            parens += 1
            buf += ch
        elif ch == ")":
            parens = max(0, parens - 1)
            buf += ch
        elif ch == "{":
            buf += ch
            flush()
            indent += 1
        elif ch == "}":
            flush()
            indent = max(0, indent - 1)
            buf = "}"
            # Keep punctuation after a closing brace with that brace.
            j = i + 1
            while j < len(code) and code[j].isspace():
                j += 1
            if j < len(code) and code[j] in ";,":
                buf += code[j]
                i = j
            flush()
        elif ch == ";" and parens == 0:
            buf += ch
            flush()
        else:
            buf += ch
        i += 1
    flush()
    # Avoid returning a worse result for code the simple formatter cannot improve.
    return "\n".join(out) if len(out) > 1 else code


def _repair_fenced_code_blocks(text: str) -> str:
    """Preserve code fences and format flattened Java source inside them."""
    pattern = re.compile(
        r"(?P<opening>^[ \t]*```(?P<info>[^\n]*)\n)"
        r"(?P<code>.*?)"
        r"(?P<closing>^[ \t]*```[ \t]*$)",
        re.MULTILINE | re.DOTALL,
    )

    def replace(match):
        info = match.group("info").strip().lower()
        language = info.split()[0] if info else ""
        code = match.group("code")
        first = code.lstrip().lower()
        looks_like_java = (
            language in {"java", "java17", "java-17"}
            or (not language and (
                first.startswith(("import java.", "public class ", "class "))
                and ("class " in first or "interface " in first)
            ))
        )
        if looks_like_java and len(code.splitlines()) <= 1:
            code = _format_flat_java_code(code)
        return match.group("opening") + code + match.group("closing")

    return pattern.sub(replace, text)



def _remove_rendering_artifacts(text: str) -> str:
    """Remove only HTML-tag-only fences and stray standalone HTML tags from prose."""
    tag = re.compile(
        r"^\s*</?(?:div|span|p|section|article|main|header|footer|pre|code|"
        r"strong|em|ul|ol|li|table|thead|tbody|tr|td|th|br|hr)(?:\s+[^<>]*)?\s*/?>\s*$",
        re.IGNORECASE,
    )
    fence = re.compile(r"(?ms)^[ \t]*```[ \t]*(?:html|xml|markup)?[ \t]*\n(?P<body>.*?)^[ \t]*```[ \t]*$")
    def strip_html_fence(m):
        rows = [x.strip() for x in m.group("body").splitlines() if x.strip()]
        return "" if rows and all(tag.fullmatch(x) for x in rows) else m.group(0)
    text = fence.sub(strip_html_fence, text)
    rows, output, in_fence = text.split("\n"), [], False
    for row in rows:
        if row.lstrip().startswith(("```", "~~~")):
            in_fence = not in_fence
            output.append(row)
        elif not in_fence and tag.fullmatch(row.strip()):
            continue
        else:
            output.append(row)
    text = "\n".join(output)
    # Do not attempt to reconstruct code from serialized object placeholders.
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _final_structural_repair(text: str) -> str:
    """Repair common flattened headings/captions without touching code or table structure."""
    lines = text.split("\n")
    out = []
    i = 0
    in_fence = False
    table_sep = re.compile(r"^\s*\|?\s*:?-{3,}\s*(?:\|\s*:?-{3,}\s*)+\|?\s*$")
    known = ("Summary", "Key Differences", "Key Approaches", "Common Applications", "Comparison Table")
    while i < len(lines):
        line = lines[i]
        if line.lstrip().startswith(("```", "~~~")):
            in_fence = not in_fence
            out.append(line)
            i += 1
            continue
        if in_fence:
            out.append(line)
            i += 1
            continue
        # A caption may be fused to the first table header row.
        if i + 1 < len(lines) and table_sep.match(lines[i + 1]):
            m = re.match(r"^\s*Comparison\s+Table\s*(?:\|\s*(.*)|Aspect\s*\|\s*(.*))\s*$", line, re.I)
            if m:
                tail = m.group(1) if m.group(1) is not None else m.group(2)
                header = "| " + ("Aspect | " if m.group(2) is not None else "") + tail.strip()
                out.extend(["### Comparison Table", "", header, lines[i + 1]])
                i += 2
                while i < len(lines) and lines[i].lstrip().startswith("|"):
                    out.append(re.sub(r"(?<=\|)\s*#{1,6}\s*(?=[^|])", " ", lines[i]))
                    i += 1
                continue
        # Normalize table rows independently; heading syntax inside a cell is text, not a heading.
        if line.lstrip().startswith("|"):
            out.append(re.sub(r"(?<=\|)\s*#{1,6}\s*(?=[^|])", " ", line))
            i += 1
            continue
        # Bold section label with a dash inside the emphasis markers.
        m = re.match(r"^\s*\*\*(Common Applications|Importance with Examples|Key Approaches|Key Differences)-\*\*\s*(.*)$", line, re.I)
        if m:
            out.extend([f"### {m.group(1)}", ""])
            body = m.group(2).strip()
            body = re.sub(r"(?<=[.!?])\s*-\s+(?=[A-Z])", "\n- ", body)
            if m.group(1).lower() == "importance with examples":
                body = re.sub(r"(?<!^)(?<!\n)\s*(Efficiency Gains|Enhanced Decisions):", r"\n- **\1**:", body)
                body = re.sub(r"^\s*(Efficiency Gains|Enhanced Decisions):", r"- **\1**:", body)
            if body:
                if not body.startswith(("- ", "* ", "+ ")):
                    body = "- " + body
                out.extend(body.split("\n"))
            i += 1
            continue
        # A long bold span beginning with a section title is a heading plus list content.
        m = re.match(r"^\s*\*\*(Key Differences|Key Approaches|Common Applications)-\s*(.*?)\*\*\s*$", line, re.I)
        if m:
            out.extend([f"### {m.group(1)}", ""])
            body = re.sub(r"\s+-\s+(?=[A-Z])", "\n- ", m.group(2).strip())
            out.extend(body.split("\n"))
            i += 1
            continue
        # Bold heading directly glued to its paragraph.
        m = re.match(r"^\s*\*\*(Summary|Key Differences|Key Approaches|Common Applications)\*\*\s*(.*)$", line, re.I)
        if m and m.group(2):
            body = m.group(2).strip()
            if body.startswith("-"):
                body = "- " + body.lstrip("- ")
            out.extend([f"### {m.group(1)}", "", body])
            i += 1
            continue
        # Plain heading accidentally concatenated with the next sentence.
        matched = False
        for heading in known:
            m = re.match(r"^\s*" + re.escape(heading) + r"(?=[A-Z])(.+)$", line, re.I)
            if m:
                out.extend([f"### {heading}", "", m.group(1)])
                matched = True
                break
        if matched:
            i += 1
            continue
        # Split additional inline bold section labels that follow a preceding sentence.
        line = re.sub(
            r"(?<=[.!?])\s*\*\*(Importance with Examples|Common Applications|Key Approaches|Key Differences)-\*\*",
            lambda m: "\n\n### " + m.group(1) + "\n\n",
            line,
            flags=re.I,
        )
        # Remove heading hashes that were emitted inside table cells.
        if "|" in line and not line.lstrip().startswith("#"):
            line = re.sub(r"(?<=\|)\s*#{1,6}\s*(?=[^|])", " ", line)
        # Unbolded section labels followed by a dash and explanatory text.
        m = re.match(r"^\s*(Key Differences|Key Approaches|Common Applications)\s*-\s*(.+)$", line, re.I)
        if m:
            out.extend([f"### {m.group(1)}", "", m.group(2)])
            i += 1
            continue
        out.append(line)
        i += 1
    return "\n".join(out)


def _normalize_flattened_prose(text: str) -> str:
    """Repair common provider/translation flattening without editing code or tables."""
    lines = text.split("\n")
    out = []
    in_fence = False
    table_sep = re.compile(r"^\s*\|?\s*:?-{3,}\s*(?:\|\s*:?-{3,}\s*)+\|?\s*$")
    section_words = (
        "definition", "overview", "core idea", "core concepts", "core techniques",
        "key techniques", "key features", "key points", "key differences",
        "key approaches", "common applications", "applications", "everyday examples",
        "examples", "how it works", "how it works", "how it is measured",
        "how developers use them", "main causes", "key impacts", "mitigation strategies",
        "why it matters", "why it matters", "why ios ai matters", "typical ranges",
        "relationship", "summary", "in short", "built-in ai services",
        "built in ai services", "importance", "advantages", "disadvantages",
        "steps", "process", "features", "use cases",
    )
    section_pattern = "|".join(sorted((re.escape(x) for x in section_words), key=len, reverse=True))

    def split_numbered_steps(value: str) -> str:
        # Split only a consecutive numbered sequence (1., 2., 3.); avoids years/decimals.
        value = re.sub(r"(?<=[A-Za-z])(?=1[.)]\s+)", "\n", value)
        matches = list(re.finditer(r"(?<!\w)(\d{1,2})[.)]\s+", value))
        if len(matches) < 2:
            return value
        nums = [int(m.group(1)) for m in matches]
        if nums[:2] != [1, 2] or any(b != a + 1 for a, b in zip(nums, nums[1:])):
            return value
        first = matches[0].start()
        prefix = value[:first].rstrip()
        chunks = []
        for idx, match in enumerate(matches):
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(value)
            chunks.append(f"{match.group(1)}. {value[match.end():end].strip()}")
        if prefix:
            prefix = prefix.strip()
            if prefix and len(prefix) <= 70 and not re.search(r"[.!?]", prefix):
                prefix = "### " + prefix
            return prefix + "\n\n" + "\n".join(chunks)
        return "\n".join(chunks)

    for idx, original in enumerate(lines):
        line = original
        stripped = line.strip()
        if stripped.startswith(("```", "~~~")):
            in_fence = not in_fence
            out.append(line)
            continue
        if in_fence:
            out.append(line)
            continue

        # Common glued comparison-table captions.
        table_caption = re.match(r"^\s*Comparison\s+Table\s*(?:\|\s*(.*)|Aspect\s*\|\s*(.*))$", line, re.I)
        if table_caption and idx + 1 < len(lines) and table_sep.match(lines[idx + 1]):
            tail = table_caption.group(1) if table_caption.group(1) is not None else table_caption.group(2)
            out.extend(["### Comparison Table", "", "| " + ("Aspect | " if table_caption.group(2) is not None else "") + tail.strip()])
            continue
        if stripped.startswith("|") or (idx + 1 < len(lines) and table_sep.match(lines[idx + 1])):
            out.append(line)
            continue

        # Bold heading/label glued to its body: **Summary**text or **Definition-** text.
        m = re.match(r"^\s*\*\*([^*\n]{2,65}?)\s*(?:[-:])?\*\*\s*(.*)$", line)
        if m and m.group(2):
            label, body = m.group(1).strip(" -:"), m.group(2).strip()
            if label and not re.search(r"[.!?]", label):
                canonical = label[0].upper() + label[1:]
                out.extend([f"### {canonical}", ""])
                out.append(body)
                continue

        # Unbolded section label followed by a dash/colon, using a conservative
        # section vocabulary so ordinary sentences are not promoted to headings.
        m = re.match(r"^\s*(" + section_pattern + r")\s*[-:]\s*(.+)$", line, re.I)
        if m:
            label, body = m.group(1), m.group(2).strip()
            out.extend([f"### {label[0].upper() + label[1:]}", ""])
            body = re.sub(
                r"\s*-\s*(?=(?:Privacy|Performance|Ecosystem|Training|Depth|Efficiency|Enhanced Decisions)\s*:)",
                "\n- ", body, flags=re.I,
            )
            out.append(body)
            continue

        # A bold section label appearing after prose is promoted to its own heading.
        line = re.sub(
            r"(?<=[.!?])\s+\*\*(" + section_pattern + r")\s*[-:]?\*\*\s*",
            lambda x: "\n\n### " + x.group(1)[0].upper() + x.group(1)[1:] + "\n\n",
            line, flags=re.I,
        )
        # Separate numbered steps even when the provider flattened them into one line.
        line = split_numbered_steps(line)

        # Turn inline label-value pairs into readable bullets for common explanatory sections.
        if not line.startswith("#") and not line.lstrip().startswith(("-", "* ", "+ ")):
            line = re.sub(
                r"\s*-?\s+(?=(?:Privacy|Performance|Ecosystem|Training|Depth|Efficiency|"
                r"Enhanced Decisions|Carbon sequestration|Policy measures|Deforestation|"
                r"Industrial processes)\s*:)",
                "\n- ",
                line,
                flags=re.I,
            )
        out.append(line)

    text = "\n".join(out)
    text = re.sub(r"(?m)^## (Summary|Key Differences|Key Approaches|Common Applications)$", r"### \1", text)
    # Clean heading hashes that leaked into table cells, preserving cell content.
    rows = []
    for line in text.split("\n"):
        if line.lstrip().startswith("|"):
            line = re.sub(r"(?<=\|)\s*#{1,6}\s*(?=[^|])", " ", line)
        rows.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(rows)).strip()

def format_response(text: str, language: Optional[str] = None) -> str:
    """Normalize Markdown layout for English, Hindi, Manipuri, Tai Khamti, and other languages."""
    if text is None:
        return ""
    if not isinstance(text, str):
        text = str(text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\u2028", "\n").replace("\ufeff", "").replace("\u200b", "")
    text = text.replace("\u00a0", " ")
    text = _remove_rendering_artifacts(text)
    text = _repair_fenced_code_blocks(text)
    # Repair recognizable flattened structures before generic Markdown cleanup.
    text = _final_structural_repair(text)
    text = _repair_heading_spacing(text)

    # Repair heading markers that translation has joined to Gujarati
    # or other Indic-script words. Leave fenced code blocks untouched.
    lines, repaired, in_fence = text.split("\n"), [], False

    for line in lines:
        stripped = line.lstrip()

        if stripped.startswith(("```", "~~~")):
            in_fence = not in_fence
            repaired.append(line)
            continue

        if not in_fence and not stripped.startswith("|"):
            # Heading spacing was repaired by _repair_heading_spacing above.
            # Do not split an already-valid heading marker here.
            # Remove stray emphasis markers at the end of a line.
            line = re.sub(r"[ \t]+\*{1,2}[ \t]*$", "", line)
            line = re.sub(r"[ \t]+_{1,2}[ \t]*$", "", line)

        repaired.append(line)

    text = "\n".join(repaired)

    lines, output, in_fence = text.split("\n"), [], False
    for line in lines:
        stripped = line.lstrip()
        if stripped.startswith(("```", "~~~")):
            in_fence = not in_fence
            output.append(line.rstrip())
            continue
        if not in_fence:
            # Put headings, bullets and numbered items on their own lines
            # when a model/translation has flattened Markdown into a paragraph.
            line = re.sub(r"\s+(?=#{1,6}\s)", "\n\n", line)
            line = re.sub(r"(?<=[.!?。！？])\s+(?=(?:[-*+]|\d+[.)])\s+)", "\n", line)
            # Give common South Asian-script MCQ options their own lines when
            # translation returns the question and options as one long line.
            # This only inserts presentation newlines; it does not rewrite text.
            line = re.sub(
                r"(?<!^)[ \t]+(?=(?:\([কখগঘঙচছজঝঞটঠডঢণতথদধনপফবভমযরলশষসহড়ঢ়য়]\)|"
                r"[কখগঘঙচছজঝঞটঠডঢণতথদধনপফবভমযরলশষসহড়ঢ়য়][.)]))[ \t]*",
                "\\n",
                line,
            )
            # Repair malformed translated bold markers while preserving words.
            line = re.sub(r"\*\*[ \t]+(.*?)[ \t]+\*\*", r"\1", line)
            if line.count("**") % 2:
                line = line.replace("**", "")
        output.append(line.rstrip())
    text = "\n".join(output)
    text = _final_structural_repair(text)
    text = re.sub(r"(?m)(### Importance with Examples\n\n)\s*(Efficiency Gains|Enhanced Decisions):", r"\1- **\2**:", text)
    text = re.sub(r"(?m)^\s*(Enhanced Decisions):", r"- **\1**:", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = _normalize_flattened_prose(text)
    return text.strip()

def format_for_display(text: str, language: Optional[str] = None) -> str:
    return format_response(text, language)

def format_for_voice(text: str, language: Optional[str] = None) -> str:
    """Return plain text for TTS while preserving words and paragraph breaks."""
    formatted = format_response(text, language)
    if not formatted:
        return ""
    output, in_fence = [], False
    for line in formatted.split("\n"):
        stripped = line.strip()
        if stripped.startswith(("```", "~~~")):
            in_fence = not in_fence
            continue
        if not in_fence:
            line = re.sub(r"^\s{0,3}#{1,6}\s*", "", line)
            line = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", line)
            line = re.sub(r"!\[([^\]]*)\]\([^)]+\)", r"\1", line)
            line = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)
            line = re.sub(r"(\*\*|__)(.*?)\1", r"\2", line)
            line = re.sub(r"(?<!\*)\*(?!\*)(.*?)\*(?!\*)", r"\1", line)
            line = re.sub(r"(?<!_)_(?!_)(.*?)_(?!_)", r"\1", line)
            line = re.sub(r"`([^`]*)`", r"\1", line)
        output.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(output)).strip()

if __name__ == "__main__":
    examples = [
        ("english", "##Artificial Intelligence\n\nAI is **useful**.\n- Example one"),
        ("hindi", "##कृत्रिम बुद्धिमत्ता\n\nAI उपयोगी है।\n- पहला उदाहरण"),
        ("manipuri", "##ꯃꯤꯇꯩ\n\nꯃꯁꯤ **ꯐꯖꯩ**।"),
        ("manipuri_mtei", "##ꯃꯤꯇꯩ\n\nꯃꯁꯤ ꯐꯖꯩ।"),
        ("tai_khamti", "##Example\n\nA paragraph.\n1. First item"),
    ]
    for language, sample in examples:
        print(f"--- {language} ---")
        print(format_response(sample, language))
        print("[TTS]", format_for_voice(sample, language))
