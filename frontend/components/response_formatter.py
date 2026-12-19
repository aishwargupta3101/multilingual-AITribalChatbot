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
        if not in_fence:
            match = re.match(r"^(\s{0,3}#{1,6})(?!#)(?=\S)(\S.*)$", line)
            if match:
                line = f"{match.group(1)} {match.group(2)}"
        output.append(line)
    return "\n".join(output)



def _repair_flattened_tables(text: str) -> str:
    """Recover common single-line Markdown tables without interpreting cells as headings."""
    lines = text.split("\n")
    out = []
    i = 0
    while i < len(lines):
        line = lines[i]
        # Caption and first header row were sometimes concatenated by translation.
        m = re.match(r"^\s*Comparison\s+Table\s*(?:\|\s*)?(Aspect\s*\|.*)$", line, re.I)
        if m:
            out.extend(["### Comparison Table", "", "| " + m.group(1).strip()])
            i += 1
            continue
        m = re.match(r"^\s*Comparison\s+Table\s+(.+\|.+)$", line, re.I)
        if m and not line.lstrip().startswith("|"):
            out.extend(["### Comparison Table", "", "| " + m.group(1).strip()])
            i += 1
            continue
        # Table cells may contain accidental Markdown heading markers. Remove
        # only the marker inside the cell; preserve its actual text and pipes.
        if line.lstrip().startswith("|") and line.rstrip().endswith("|"):
            line = re.sub(r"(?<=\|)\s*#{1,6}\s*(?=[^|])", " ", line)
        # If a header row is followed by a separator, leave the entire table alone.
        if "|" in line and i + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{3,}", lines[i + 1]):
            out.append(line if line.lstrip().startswith("|") else "| " + line.strip().strip("|"))
            i += 1
            continue
        out.append(line)
        i += 1
    return "\n".join(out)


def _split_consecutive_numbered_items(value: str) -> str:
    """Put flattened 1., 2., 3. sequences on separate lines."""
    matches = list(re.finditer(r"(?<!\d)(\d{1,2})[.)]\s*(?=[A-Z])", value))
    if len(matches) < 2:
        return value
    nums = [int(m.group(1)) for m in matches]
    if nums[0] != 1 or any(b != a + 1 for a, b in zip(nums, nums[1:])):
        return value
    prefix = value[:matches[0].start()].strip()
    items = []
    for j, m in enumerate(matches):
        end = matches[j + 1].start() if j + 1 < len(matches) else len(value)
        items.append(f"{m.group(1)}. {value[m.end():end].strip()}")
    return (prefix + "\n\n" if prefix else "") + "\n".join(items)


def _repair_inline_section_labels(text: str) -> str:
    """Repair known flattened section labels without touching tables or code."""
    labels = (
        "Importance with Examples", "Common Applications", "Key Approaches",
        "Key Differences", "Common Types", "How It Works", "Typical Applications",
        "Key Features", "Key Points", "Everyday Examples", "Use Cases",
        "Definition", "Overview", "Common Examples", "Examples", "Applications", "Summary",
        "Importance", "Advantages", "Disadvantages", "Steps", "Process",
    )
    alt = "|".join(re.escape(x) for x in sorted(labels, key=len, reverse=True))
    # Two distinct source forms must be supported without consuming the
    # opening bold marker of the first list item:
    #   **Heading-** body       (legacy translated form)
    #   **Heading**- **Item**  (normal Markdown form)
    # In the second form the match deliberately ends before the item's **.
    bold_start = re.compile(
        rf"\*\*(?P<label>{alt})(?:(?:\s*[-:：–—]\*\*)|(?:\*\*\s*[-:：–—]\s*))",
        re.I,
    )
    plain_start = re.compile(
        rf"(?<![\w*])(?P<label>{alt})\s*[-:：–—]\s*(?=[A-Z0-9])",
        re.I,
    )
    out, in_fence = [], False

    def add_section(label, body):
        body = body.strip()
        # Remove only the unmatched closing bold marker from a flattened
        # long-bold paragraph; keep other inline emphasis intact.
        if body.endswith("**") and body.count("**") % 2:
            body = body[:-2].rstrip()
        if out and out[-1].strip():
            out.append("")
        out.append(f"### {label}")
        if not body:
            return
        # The dash immediately after a section label is a separator, not a
        # list marker. Convert subsequent dash-separated examples to bullets.
        body = re.sub(r"^[-–—]\s+", "", body)
        # Normalize dash-prefixed items even when translation removed the space.
        body = re.sub(r"(?<!\S)-(?=[A-Z0-9])", "- ", body)
        parts = re.split(
            r"(?:\s+-\s+(?=[A-Z0-9])|(?<=[.!?])-(?=\s+[A-Z0-9])|(?<=[a-z])-(?=\s+[A-Z]))",
            body,
        )
        if len(parts) > 1:
            for part in parts:
                part = part.strip()
                if not part:
                    continue
                # Preserve semantic lead-ins such as Efficiency Gains:.
                part = re.sub(r"^([A-Z][A-Za-z0-9 /&()-]{1,45})(:)", r"**\1**\2", part)
                out.append(f"- {part}")
        elif label.casefold() in {"common examples", "examples"}:
            out.extend(["", f"- {body}"])
        else:
            out.extend(["", body])

    for line in text.split("\n"):
        stripped = line.lstrip()
        if stripped.startswith(("```", "~~~")):
            in_fence = not in_fence
            out.append(line)
            continue
        if in_fence or stripped.startswith("|") or line.count("|") >= 2:
            out.append(line)
            continue

        # Process one or more known section labels on the line.
        # Legacy long-bold form: the section label opens a bold span that
        # accidentally covers the entire paragraph, e.g.
        # **Key Differences- Scope: ... - Output: ...**. Treat the known
        # label as the heading and let add_section repair the remaining items.
        long_bold = re.match(
            rf"^\s*\*\*(?P<label>{alt})\s*[-:：–—]\s*(?P<body>.+)\*\*\s*$",
            line,
            re.I,
        )
        if long_bold:
            add_section(long_bold.group("label"), long_bold.group("body"))
            continue

        matches = list(bold_start.finditer(line))
        if not matches:
            matches = list(plain_start.finditer(line))
        if matches:
            if matches[0].start() > 0:
                prefix = line[:matches[0].start()].strip()
                if prefix:
                    out.append(prefix)
            for i, match in enumerate(matches):
                stop = matches[i + 1].start() if i + 1 < len(matches) else len(line)
                add_section(match.group("label"), line[match.end():stop])
            continue

        # Unbolded heading/body joins, optionally prefixed with Markdown hashes.
        hm = re.match(r"^(?P<indent>\s{0,3})(?P<hash>#{1,6}\s*)?(?P<rest>.*)$", line)
        rest = hm.group("rest") if hm else line
        glued = re.match(rf"^(?P<label>{alt})(?P<body>(?:[A-Z][A-Za-z]|\d+[.)]).*)$", rest, re.I)
        if glued:
            add_section(glued.group("label"), glued.group("body"))
            continue

        # Common types1. ... is a heading followed by the first numbered item.
        numbered = re.match(r"^(?P<label>Common\s+Types)(?P<num>1[.)]\s+.*)$", rest, re.I)
        if numbered:
            if out and out[-1].strip(): out.append("")
            out.extend([f"### {numbered.group('label')}", "", numbered.group("num")])
            continue
        out.append(line)
    return "\n".join(out)

def _repair_known_missing_word_spaces(text: str) -> str:
    """Repair a few unambiguous AI/ML term joins seen in flattened answers."""
    replacements = (
        (r"\bMachine learning(?=[a-z])", "Machine learning "),
        (r"\bDeep learning(?=[a-z])", "Deep learning "),
        (r"\bSymbolic AI(?=[a-z])", "Symbolic AI "),
        (r"\bAI(?=(?:encompasses|is|uses|enables)\b)", "AI "),
    )
    lines, output, in_fence = text.split("\n"), [], False
    for line in lines:
        if line.lstrip().startswith(("```", "~~~")):
            in_fence = not in_fence
            output.append(line)
        elif in_fence or line.lstrip().startswith("|"):
            output.append(line)
        else:
            for pattern, replacement in replacements:
                line = re.sub(pattern, replacement, line, flags=re.IGNORECASE)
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


def _repair_flattened_markdown_structure(text: str) -> str:
    """Restore common flattened headings and list boundaries without changing wording."""
    output, in_fence = [], False
    heading_labels = (
        "Definition", "How It Works (Brief)", "Main Types", "Common Examples",
        "Common Applications", "Applications", "Summary", "Overview",
        "Key Features", "Key Points", "Importance", "Advantages",
        "Disadvantages", "Steps", "Process", "Conclusion",
    )
    heading_alt = "|".join(re.escape(x) for x in sorted(heading_labels, key=len, reverse=True))

    for original in text.split("\n"):
        stripped = original.lstrip()
        if stripped.startswith(("```", "~~~")):
            in_fence = not in_fence
            output.append(original)
            continue
        if in_fence or stripped.startswith("|") or original.count("|") >= 2:
            output.append(original)
            continue

        line = original
        # A bold section title followed immediately by its body or a separator.
        line = re.sub(
            rf"^\s*\*\*(?P<h>{heading_alt})\*\*\s*(?P<sep>[-:：–—]\s*)?(?P<body>\S.*)?$",
            lambda m: f"### {m.group('h')}" + (
                f"\n\n" + ("- " if m.group("h").casefold() == "main types" else "")
                + m.group("body").lstrip('-–—:： ').strip()
                if m.group("body") else ""
            ),
            line,
            flags=re.I,
        )
        # Split headings that have been attached to the preceding sentence.
        line = re.sub(
            rf"(?<!^)(?<!\n)###\s*(?=(?:{heading_alt})\b)",
            "\n\n### ",
            line,
            flags=re.I,
        )
        # Separate an already-marked heading from a hyphen-joined first item.
        line = re.sub(
            rf"^(?P<h>\\s{{0,3}}###\\s+(?:{heading_alt}))\\s*[-–—]\\s*(?P<body>.+)$",
            lambda m: m.group("h") + "\\n\\n" + (
                "- " if m.group("h").strip().endswith("Main Types") else ""
            ) + m.group("body").strip(),
            line,
            flags=re.I,
        )
        # Separate a heading from its first inline item.
        line = re.sub(
            rf"(?<!^)\*\*(?P<h>{heading_alt})\*\*\s*[-–—]\s*(?=(?:\*\*)?[A-Z0-9])",
            lambda m: f"\n\n### {m.group('h')}\n\n",
            line,
            flags=re.I,
        )
        # Repair heading markers fused to prose, e.g. "ChatGPT### Applications-".
        line = re.sub(
            rf"###\s*(?P<h>{heading_alt})\s*[-–—]\s*",
            lambda m: f"\n\n### {m.group('h')}\n\n- ",
            line,
            flags=re.I,
        )
        # Models frequently flatten bullet boundaries as ".- **Label**" or ")- Label".
        line = re.sub(
            r"(?<=[.!?])\s*-\s*(?=(?:\*\*)?[A-Z0-9])",
            "\n- ",
            line,
        )
        line = re.sub(
            r"(?<=\))\s*-\s*(?=(?:\*\*)?[A-Z0-9])",
            "\n- ",
            line,
        )
        # Also split compact examples such as "Alexa)- Recommendation engines".
        line = re.sub(r"(?<=[a-z])-\s+(?=[A-Z][A-Za-z ]{2,35}(?:\(|:))", "\n- ", line)
        output.extend(line.split("\n"))

    return "\n".join(output)

def format_response(text: str, language: Optional[str] = None) -> str:
    """Normalize Markdown layout for English, Hindi, Manipuri, Tai Khamti, and other languages."""
    if text is None:
        return ""
    if not isinstance(text, str):
        text = str(text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\u2028", "\n").replace("\ufeff", "").replace("\u200b", "")
    text = text.replace("\u00a0", " ")
    text = text.replace("\\n", "\n")
    # Repair bold section labels joined directly to their first sentence.
    # Apply only to known headings and leave fenced code/table rows untouched.
    text = re.sub(
        r"(?m)(?<!\w)\*\*(Summary|Conclusion|Overview|Definition)(?:\*\*)?(?=[A-Z])",
        r"### \1\n\n",
        text,
        flags=re.I,
    )
    text = _remove_rendering_artifacts(text)
    text = _repair_fenced_code_blocks(text)
    text = _repair_heading_spacing(text)
    text = _repair_flattened_tables(text)
    text = _repair_flattened_markdown_structure(text)
    text = _repair_inline_section_labels(text)
    text = _repair_known_missing_word_spaces(text)
    # Split a heading marker fused directly to the previous prose token, e.g.
    # "perception## SummaryMachine learning...". Do not run inside code or tables.
    lines, split_lines, in_fence = text.split("\n"), [], False
    for line in lines:
        if line.lstrip().startswith(("```", "~~~")):
            in_fence = not in_fence
            split_lines.append(line)
        elif not in_fence and not line.lstrip().startswith("|"):
            line = re.sub(r"(?<!^)#{1,6}(?=[A-Z])", lambda m: "\n" + m.group(0) + " ", line)
            split_lines.extend(line.split("\n"))
        else:
            split_lines.append(line)
    text = "\n".join(split_lines)

    # Repair heading markers that translation has joined to Gujarati
    # or other Indic-script words. Leave fenced code blocks untouched.
    lines, repaired, in_fence = text.split("\n"), [], False

    for line in lines:
        stripped = line.lstrip()

        if stripped.startswith(("```", "~~~")):
            in_fence = not in_fence
            repaired.append(line)
            continue

        if not in_fence and (stripped.startswith("|") or line.count("|") >= 2):
            repaired.append(line)
            continue
        if not in_fence:
            # Turn inline heading markers into proper Markdown headings.
            line = re.sub(
                r"(?<!^)(?<!\S)(#{1,6})(?=\S)",
                r"\n\1 ",
                line,
            )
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
        if not in_fence and (stripped.startswith("|") or line.count("|") >= 2):
            output.append(line.rstrip())
            continue
        if not in_fence:
            line = _split_consecutive_numbered_items(line)
            # Split compact example lists such as "email- Speech ...- Recommendation".
            line = re.sub(r"(?<=[a-z])-(?=\s+[A-Z])", "\n-", line)
            line = re.sub(r"(?<=[.!?])-(?=\s+[A-Z0-9])", "\n-", line)
            # Separate a fused Summary heading from the preceding list item/body.
            line = re.sub(r"(?<!^)##\s*Summary(?=[A-Z])", "\n\n### Summary\n\n", line)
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
    # The first item under Typical Applications is often emitted as plain text,
    # while later items already carry dash markers. Normalize the whole section.
    text = re.sub(
        r"(?m)(^### Typical Applications)\n(?!\n)(?![-*+]\s)([^\n]+)",
        r"\1\n\n- \2",
        text,
    )
    # Promote bold item labels beneath Key Approaches to real, bold bullets.
    # Keep this scoped to that section so ordinary bold paragraphs are untouched.
    lines = text.split("\n")
    normalized, active_section, in_fence = [], "", False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith(("```", "~~~")):
            in_fence = not in_fence
            normalized.append(line)
            continue
        if in_fence or stripped.startswith("|") or line.count("|") >= 2:
            normalized.append(line)
            continue
        heading = re.match(r"^\s{0,3}#{1,6}\s+(.+?)\s*$", line)
        if heading:
            active_section = heading.group(1).casefold()
            normalized.append(line)
            continue
        if active_section == "key approaches" and stripped:
            item = re.match(r"^(?P<indent>\s*)(?P<bold>\*\*.+?\*\*)(?P<tail>\s*[–—-]\s*.+)$", line)
            if item and not stripped.startswith(("- ", "* ", "+ ")):
                line = f"{item.group('indent')}- {item.group('bold')}{item.group('tail')}"
        normalized.append(line)
    text = "\n".join(normalized)
    # Normalize the Summary heading level consistently with other section headings.
    text = re.sub(r"(?m)^(\s{0,3})##\s+Summary\s*$", r"\1### Summary", text, flags=re.I)
    text = re.sub(r"\n{3,}", "\n\n", text)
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
