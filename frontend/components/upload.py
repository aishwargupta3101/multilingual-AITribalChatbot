import html
import streamlit as st

from api.client import APIClient
from api.endpoints import UPLOAD_ENDPOINT

LANGUAGE_OPTIONS = {
    "English": "english",
    "Hindi": "hindi",
    "Manipuri (Bengali script)": "manipuri",
    "Manipuri (Meitei Mayek)": "manipuri_mtei",
    "Assamese": "assamese",
    "Bengali": "bengali",
    "Bodo": "bodo",
    "Dogri": "dogri",
    "Gujarati": "gujarati",
    "Kannada": "kannada",
    "Kashmiri": "kashmiri",
    "Kashmiri (Devanagari)": "kashmiri_deva",
    "Konkani": "konkani",
    "Maithili": "maithili",
    "Malayalam": "malayalam",
    "Marathi": "marathi",
    "Nepali": "nepali",
    "Odia": "odia",
    "Punjabi": "punjabi",
    "Sanskrit": "sanskrit",
    "Santali": "santali",
    "Sindhi": "sindhi",
    "Sindhi (Devanagari)": "sindhi_deva",
    "Tamil": "tamil",
    "Telugu": "telugu",
    "Urdu": "urdu",
}


def _html(content: str) -> None:
    """Render HTML snippets without allowing filenames to inject markup."""
    st.markdown(content, unsafe_allow_html=True)


def _render_document_sources(sources) -> None:
    """Render only source locations returned by the document RAG API."""
    if not isinstance(sources, list) or not sources:
        return

    valid_sources = [item for item in sources if isinstance(item, dict)]
    if not valid_sources:
        return

    with st.expander(f"📚 Sources and document locations ({len(valid_sources)})", expanded=False):
        for index, source in enumerate(valid_sources, start=1):
            name = str(source.get("source") or "Uploaded document")
            chunk = source.get("chunk", source.get("chunk_index"))
            details = []
            for key, label in (
                ("page_number", "Page"),
                ("slide_number", "Slide"),
                ("sheet_name", "Sheet"),
                ("section", "Section"),
                ("subsection", "Subsection"),
                ("table_name", "Table"),
            ):
                value = source.get(key)
                if value not in (None, ""):
                    details.append(f"{label}: {value}")
            if chunk not in (None, ""):
                details.append(f"Chunk: {chunk}")
            category = source.get("category")
            if category not in (None, "", "Unknown"):
                details.append(f"Category: {category}")

            st.markdown(f"**{index}. {html.escape(name)}**")
            if details:
                st.caption(" · ".join(html.escape(str(value)) for value in details))
            else:
                st.caption("Source retrieved; no page, slide, or sheet location was provided.")


def _render_document_styles() -> None:
    """High-contrast, theme-aware styles scoped to the document workspace."""
    theme_base = "light"  # Documents Studio always uses a light, high-contrast palette.
    if theme_base == "light":
        text = "#17231b"
        muted = "#526258"
        border = "#d7e3da"
        panel = "#ffffff"
        panel_soft = "#f3f8f4"
        tab_text = "#24352a"
        upload_text = "#24352a"
    else:
        text = "#f4f8f5"
        muted = "#c0ccc3"
        border = "#34483b"
        panel = "#151d17"
        panel_soft = "#101712"
        tab_text = "#e8f1eb"
        upload_text = "#f4f8f5"

    st.markdown(f"""
    <style>
    /* Document workspace palette: colors are explicit so Streamlit's default
       widget styles cannot turn labels/tabs black on the dark page. */
    .main {{
      --doc-text: {text}; --doc-muted: {muted}; --doc-border: {border};
      --doc-panel: {panel}; --doc-panel-soft: {panel_soft};
      --doc-accent: #28a65b; --doc-accent-bright: #55d982;
    }}
    /* Light workspace canvas and Streamlit chrome, matching the other pages. */
    [data-testid="stAppViewContainer"]:has(.doc-page) {{
      background: linear-gradient(145deg, #f7fbf8 0%, #eef7f1 55%, #e8f4ec 100%) !important;
      background-color: #f7fbf8 !important;
    }}
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stHeader"],
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stToolbar"],
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stDecoration"] {{
      background: #f7fbf8 !important;
      color: #17231b !important;
    }}
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stHeader"] {{
      border-bottom: 1px solid #dce7df !important;
    }}
    [data-testid="stAppViewContainer"]:has(.doc-page) .main,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stMain"],
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stMainBlockContainer"] {{
      background: transparent !important;
      background-color: transparent !important;
    }}
    /* Change the background only while the document workspace is present.
       Other Streamlit pages keep the application's existing theme. */
    [data-testid="stAppViewContainer"]:has(.doc-page) {{
      background:
        radial-gradient(ellipse at 12% 0%, rgba(34, 197, 94, .12), transparent 38%),
        radial-gradient(ellipse at 92% 18%, rgba(16, 185, 129, .08), transparent 34%),
        linear-gradient(145deg, #07110c 0%, #0b1b12 52%, #0d2117 100%) !important;
      background-color: #09160f !important;
    }}
    [data-testid="stAppViewContainer"]:has(.doc-page) .main,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stMain"] {{
      background: transparent !important;
      background-color: transparent !important;
    }}
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stMainBlockContainer"] {{
      background: transparent !important;
    }}
    .doc-page {{max-width:1240px;margin:0 auto;}}
    .doc-hero {{position:relative;overflow:hidden;padding:34px 34px;border:1px solid var(--doc-border);
      border-radius:22px;background:radial-gradient(ellipse at top right,rgba(40,166,91,.16),transparent 48%),
      linear-gradient(130deg,var(--doc-panel),var(--doc-panel-soft));margin-bottom:22px;}}
    .doc-eyebrow {{font-size:11px;font-weight:850;letter-spacing:1.8px;text-transform:uppercase;color:var(--doc-accent-bright);}}
    .doc-hero h1 {{font-size:clamp(28px,3vw,40px);line-height:1.12;margin:12px 0 12px;color:var(--doc-text)!important;letter-spacing:-.8px;}}
    .doc-hero p {{font-size:15px;line-height:1.75;color:var(--doc-muted)!important;margin:0;max-width:780px;}}
    .doc-pills {{display:flex;flex-wrap:wrap;gap:8px;margin-top:18px;}}
    .doc-pill {{padding:7px 11px;border-radius:999px;border:1px solid var(--doc-border);background:rgba(127,150,133,.08);color:var(--doc-text)!important;font-size:12px;}}
    .doc-section-heading {{color:var(--doc-text)!important;font-size:21px;font-weight:800;margin:8px 0 5px;letter-spacing:-.25px;}}
    .doc-section-sub,.doc-muted {{color:var(--doc-muted)!important;font-size:14px;line-height:1.7;}}
    .doc-section-sub {{margin-bottom:15px;}}
    .doc-panel {{border:1px solid var(--doc-border);background:var(--doc-panel);border-radius:16px;padding:18px;}}
    .doc-file-card {{display:flex;align-items:center;gap:12px;padding:13px 15px;border:1px solid var(--doc-border);border-radius:13px;background:var(--doc-panel);margin:12px 0 15px;}}
    .doc-file-icon {{width:42px;height:42px;display:flex;align-items:center;justify-content:center;border-radius:12px;background:rgba(40,166,91,.16);color:var(--doc-accent-bright);font-size:20px;flex-shrink:0;}}
    .doc-file-name {{font-weight:750;font-size:14px;color:var(--doc-text)!important;overflow-wrap:anywhere;}}
    .doc-file-size {{color:var(--doc-muted)!important;font-size:12px;margin-top:4px;}}
    .doc-callout {{border:1px solid rgba(40,166,91,.32);border-radius:14px;padding:15px 17px;background:rgba(40,166,91,.09);color:var(--doc-text)!important;line-height:1.65;margin:10px 0 16px;}}
    .doc-answer {{border:1px solid var(--doc-border);background:var(--doc-panel);border-radius:14px;padding:15px;margin:8px 0;color:var(--doc-text)!important;}}

    /* Make every native Streamlit label, hint and tab readable. */
    [data-testid="stAppViewContainer"] .main label,
    [data-testid="stAppViewContainer"] .main [data-testid="stWidgetLabel"],
    [data-testid="stAppViewContainer"] .main [data-testid="stWidgetLabel"] *,
    [data-testid="stAppViewContainer"] .main [data-testid="stMarkdownContainer"] p,
    [data-testid="stAppViewContainer"] .main [data-testid="stCaptionContainer"],
    [data-testid="stAppViewContainer"] .main [data-testid="stFileUploaderDropzoneInstructions"],
    [data-testid="stAppViewContainer"] .main [data-testid="stFileUploaderDropzoneInstructions"] *,
    [data-testid="stAppViewContainer"] .main [data-testid="stFileUploader"] small,
    [data-testid="stAppViewContainer"] .main [data-testid="stFileUploader"] span,
    [data-testid="stAppViewContainer"] .main [data-testid="stFileUploader"] p,
    [data-testid="stAppViewContainer"] .main [data-testid="stFileUploader"] small,
    [data-testid="stAppViewContainer"] .main [data-testid="stFileUploader"] [data-testid] {{
      color:var(--doc-text)!important; -webkit-text-fill-color:var(--doc-text)!important; opacity:1!important;
    }}
    [data-testid="stAppViewContainer"] .main [data-testid="stWidgetLabel"] p,
    [data-testid="stAppViewContainer"] .main label p {{
      color:var(--doc-text)!important; -webkit-text-fill-color:var(--doc-text)!important; opacity:1!important;
    }}
    /* Streamlit versions place tab labels in different nested elements.
       Target all of them so inactive tabs never inherit black text. */
    [data-testid="stTabs"] [data-baseweb="tab-list"],
    [data-testid="stTabs"] [role="tablist"] {{
      gap:10px!important; border-bottom:1px solid var(--doc-border)!important;
      flex-wrap:wrap!important; overflow:visible!important;
    }}
    [data-testid="stTabs"] button[role="tab"],
    [data-testid="stTabs"] [data-baseweb="tab"],
    [data-testid="stTabs"] button[data-baseweb="tab"],
    [data-testid="stTabs"] button[role="tab"] *,
    [data-testid="stTabs"] [data-baseweb="tab"] *,
    [data-testid="stTabs"] button[data-baseweb="tab"] * {{
      color:{tab_text}!important; -webkit-text-fill-color:{tab_text}!important;
      opacity:1!important; visibility:visible!important; font-weight:700!important;
    }}
    [data-testid="stTabs"] button[role="tab"],
    [data-testid="stTabs"] [data-baseweb="tab"] {{
      background:var(--doc-panel)!important; border:1px solid var(--doc-border)!important;
      border-radius:12px 12px 0 0!important; padding:10px 14px!important;
      min-height:46px!important; white-space:nowrap!important;
    }}
    [data-testid="stTabs"] button[aria-selected="true"],
    [data-testid="stTabs"] [aria-selected="true"] {{
      background:rgba(40,166,91,.16)!important; border-color:#28a65b!important;
      box-shadow:inset 0 -3px 0 #28a65b!important;
    }}
    [data-testid="stTabs"] button[aria-selected="false"]:hover,
    [data-testid="stTabs"] [aria-selected="false"]:hover {{
      background:rgba(40,166,91,.09)!important; border-color:var(--doc-accent-bright)!important;
    }}
    [data-testid="stAppViewContainer"] .main [data-baseweb="select"] > div,
    [data-testid="stAppViewContainer"] .main [data-baseweb="input"] > div {{
      background:var(--doc-panel)!important;border-color:var(--doc-border)!important;color:var(--doc-text)!important;
    }}
    [data-testid="stAppViewContainer"] .main [data-baseweb="select"] input,
    [data-testid="stAppViewContainer"] .main [data-baseweb="select"] span,
    [data-testid="stAppViewContainer"] .main input,
    [data-testid="stAppViewContainer"] .main textarea {{
      color:var(--doc-text)!important;-webkit-text-fill-color:var(--doc-text)!important;background:var(--doc-panel)!important;
    }}
    [data-testid="stAppViewContainer"] .main [data-testid="stFileUploader"] {{
      background:var(--doc-panel-soft)!important;border:1px dashed var(--doc-border)!important;border-radius:15px!important;color:{upload_text}!important;padding:12px!important;
    }}
    [data-testid="stAppViewContainer"] .main [data-testid="stFileUploader"] section,
    [data-testid="stAppViewContainer"] .main [data-testid="stFileUploader"] section > div {{background:transparent!important;color:{upload_text}!important;}}
    [data-testid="stAppViewContainer"] .main [data-testid="stFileUploader"] button {{
      background:var(--doc-panel)!important;color:var(--doc-text)!important;border:1px solid var(--doc-border)!important;border-radius:10px!important;
    }}
    [data-testid="stAppViewContainer"] .main .stButton button,
    [data-testid="stAppViewContainer"] .main .stDownloadButton button {{border-radius:11px;min-height:43px;font-weight:700;transition:all .15s ease;}}
    [data-testid="stAppViewContainer"] .main .stButton button[kind="primary"],
    [data-testid="stAppViewContainer"] .main .stDownloadButton button {{background:#218c4d!important;color:#fff!important;border-color:#218c4d!important;}}
    [data-testid="stAppViewContainer"] .main .stButton button:hover,
    [data-testid="stAppViewContainer"] .main .stDownloadButton button:hover {{border-color:#55d982!important;filter:brightness(1.08);}}
    [data-testid="stAppViewContainer"] .main [data-testid="stAlert"] p {{color:inherit!important;}}
    [data-testid="stAppViewContainer"] .main [data-testid="stTabs"] [data-baseweb="tab-list"] {{gap:10px;border-bottom:1px solid var(--doc-border);}}
    @media(max-width:700px) {{.doc-hero{{padding:23px 20px;}}.doc-hero h1{{font-size:29px;}}}}
    /* FINAL VISIBILITY OVERRIDES: target Streamlit/BaseWeb DOM variants. */
    [data-testid="stAppViewContainer"] .main,
    [data-testid="stAppViewContainer"] .main [data-testid="stMarkdownContainer"],
    [data-testid="stAppViewContainer"] .main [data-testid="stMarkdownContainer"] p,
    [data-testid="stAppViewContainer"] .main [data-testid="stMarkdownContainer"] li,
    [data-testid="stAppViewContainer"] .main [data-testid="stWidgetLabel"],
    [data-testid="stAppViewContainer"] .main [data-testid="stWidgetLabel"] *,
    [data-testid="stAppViewContainer"] .main label,
    [data-testid="stAppViewContainer"] .main label *,
    [data-testid="stAppViewContainer"] .main .stCaption,
    [data-testid="stAppViewContainer"] .main small,
    [data-testid="stAppViewContainer"] .main [data-testid="stCaptionContainer"] * {{
      color: #F4F8F5 !important;
      -webkit-text-fill-color: #F4F8F5 !important;
      opacity: 1 !important;
    }}
    [data-testid="stAppViewContainer"] .main .doc-muted,
    [data-testid="stAppViewContainer"] .main .doc-section-sub,
    [data-testid="stAppViewContainer"] .main .doc-file-size,
    [data-testid="stAppViewContainer"] .main .doc-hero p {{
      color: #D0DDD4 !important;
      -webkit-text-fill-color: #D0DDD4 !important;
    }}
    /* Tabs: explicitly set text on the tab button, its label container and every child. */
    [data-testid="stTabs"] button,
    [data-testid="stTabs"] button *,
    [data-testid="stTabs"] [role="tab"],
    [data-testid="stTabs"] [role="tab"] *,
    [data-testid="stTabs"] [data-baseweb="tab"],
    [data-testid="stTabs"] [data-baseweb="tab"] *,
    [data-testid="stTabs"] [data-testid="stMarkdownContainer"],
    [data-testid="stTabs"] [data-testid="stMarkdownContainer"] * {{
      color: #F4F8F5 !important;
      -webkit-text-fill-color: #F4F8F5 !important;
      opacity: 1 !important;
      visibility: visible !important;
      text-shadow: none !important;
    }}
    [data-testid="stTabs"] button[aria-selected="true"],
    [data-testid="stTabs"] button[aria-selected="true"] * {{
      color: #FFFFFF !important;
      -webkit-text-fill-color: #FFFFFF !important;
    }}
    /* Keep uploader styling local to its own document panel. */
    .st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"],
    .st-key-doc_knowledge_panel [data-testid="stFileUploaderDropzone"] {{
      background: #F5FBF7 !important;
      background-color: #F5FBF7 !important;
      border: 1px dashed #79BD91 !important;
      border-radius: 13px !important;
    }}
    .st-key-doc_upload_panel [data-testid="stFileUploaderDropzoneInstructions"],
    .st-key-doc_upload_panel [data-testid="stFileUploaderDropzoneInstructions"] *,
    .st-key-doc_knowledge_panel [data-testid="stFileUploaderDropzoneInstructions"],
    .st-key-doc_knowledge_panel [data-testid="stFileUploaderDropzoneInstructions"] * {{
      color: #244B32 !important;
      -webkit-text-fill-color: #244B32 !important;
      opacity: 1 !important;
    }}
    [data-testid="stAppViewContainer"] .main input,
    [data-testid="stAppViewContainer"] .main textarea,
    [data-testid="stAppViewContainer"] .main [data-baseweb="select"] span {{
      color: #F4F8F5 !important;
      -webkit-text-fill-color: #F4F8F5 !important;
      opacity: 1 !important;
    }}

    /* Example-question buttons: high contrast in both themes. */
    [data-testid="stAppViewContainer"] .main .st-key-doc_quick_0 button,
    [data-testid="stAppViewContainer"] .main .st-key-doc_quick_1 button,
    [data-testid="stAppViewContainer"] .main .st-key-doc_quick_2 button,
    [data-testid="stAppViewContainer"] .main .st-key-doc_quick_3 button,
    [data-testid="stAppViewContainer"] .main .st-key-doc_quick_4 button {{
      background: #142c20 !important;
      background-color: #142c20 !important;
      color: #f4f8f5 !important;
      -webkit-text-fill-color: #f4f8f5 !important;
      border: 1px solid #2d6041 !important;
      border-radius: 12px !important;
      min-height: 48px !important;
      text-align: left !important;
      box-shadow: 0 2px 8px rgba(0,0,0,.18) !important;
    }}
    [data-testid="stAppViewContainer"] .main .st-key-doc_quick_0 button *,
    [data-testid="stAppViewContainer"] .main .st-key-doc_quick_1 button *,
    [data-testid="stAppViewContainer"] .main .st-key-doc_quick_2 button *,
    [data-testid="stAppViewContainer"] .main .st-key-doc_quick_3 button *,
    [data-testid="stAppViewContainer"] .main .st-key-doc_quick_4 button * {{
      color: #f4f8f5 !important;
      -webkit-text-fill-color: #f4f8f5 !important;
      opacity: 1 !important;
    }}
    [data-testid="stAppViewContainer"] .main .st-key-doc_quick_0 button:hover,
    [data-testid="stAppViewContainer"] .main .st-key-doc_quick_1 button:hover,
    [data-testid="stAppViewContainer"] .main .st-key-doc_quick_2 button:hover,
    [data-testid="stAppViewContainer"] .main .st-key-doc_quick_3 button:hover,
    [data-testid="stAppViewContainer"] .main .st-key-doc_quick_4 button:hover {{
      background: #1b4530 !important;
      background-color: #1b4530 !important;
      border-color: #55d982 !important;
    }}


    /* FINAL: Streamlit fades disabled buttons and can restore its white
       secondary-button surface. Keep the five sample prompts readable before
       a file is selected, while preserving their disabled behavior. */
    [data-testid="stAppViewContainer"] .main [class*="st-key-doc_quick_"] button,
    [data-testid="stAppViewContainer"] .main [class*="st-key-doc_quick_"] [data-testid^="stBaseButton"] {{
      background: #153a28 !important;
      background-color: #153a28 !important;
      color: #ffffff !important;
      -webkit-text-fill-color: #ffffff !important;
      border: 1px solid #36865a !important;
      opacity: 1 !important;
      filter: none !important;
    }}
    [data-testid="stAppViewContainer"] .main [class*="st-key-doc_quick_"] button:disabled,
    [data-testid="stAppViewContainer"] .main [class*="st-key-doc_quick_"] button[disabled],
    [data-testid="stAppViewContainer"] .main [class*="st-key-doc_quick_"] [data-testid^="stBaseButton"]:disabled {{
      background: #153a28 !important;
      background-color: #153a28 !important;
      color: #ffffff !important;
      -webkit-text-fill-color: #ffffff !important;
      opacity: 1 !important;
      cursor: not-allowed !important;
    }}
    [data-testid="stAppViewContainer"] .main [class*="st-key-doc_quick_"] button *,
    [data-testid="stAppViewContainer"] .main [class*="st-key-doc_quick_"] button:disabled *,
    [data-testid="stAppViewContainer"] .main [class*="st-key-doc_quick_"] [data-testid^="stBaseButton"] * {{
      color: #ffffff !important;
      -webkit-text-fill-color: #ffffff !important;
      opacity: 1 !important;
    }}
    [data-testid="stAppViewContainer"] .main [class*="st-key-doc_quick_"] button:not(:disabled):hover {{
      background: #1d5638 !important;
      background-color: #1d5638 !important;
      border-color: #65e795 !important;
    }}

    /* Dropdowns: dark surface with clear selected text and arrow. */
    [data-testid="stAppViewContainer"] .main [data-baseweb="select"] > div {{
      background: #151d17 !important;
      border: 1px solid #526b59 !important;
      color: #f4f8f5 !important;
      box-shadow: none !important;
    }}
    [data-testid="stAppViewContainer"] .main [data-baseweb="select"] input,
    [data-testid="stAppViewContainer"] .main [data-baseweb="select"] span,
    [data-testid="stAppViewContainer"] .main [data-baseweb="select"] svg {{
      color: #f4f8f5 !important;
      fill: #f4f8f5 !important;
      -webkit-text-fill-color: #f4f8f5 !important;
      opacity: 1 !important;
    }}
    [data-testid="stAppViewContainer"] .main [data-baseweb="popover"],
    [data-testid="stAppViewContainer"] .main [role="listbox"],
    [data-testid="stAppViewContainer"] .main [role="option"] {{
      background: #151d17 !important;
      color: #f4f8f5 !important;
    }}
    [data-testid="stAppViewContainer"] .main [role="option"] * {{
      color: #f4f8f5 !important;
      -webkit-text-fill-color: #f4f8f5 !important;
    }}

    /* Primary and disabled buttons must both keep readable labels. */
    [data-testid="stAppViewContainer"] .main .stButton button,
    [data-testid="stAppViewContainer"] .main .stDownloadButton button {{
      border-radius: 11px !important;
      min-height: 43px !important;
      font-weight: 700 !important;
      transition: all .15s ease;
    }}
    [data-testid="stAppViewContainer"] .main .stButton button[kind="primary"],
    [data-testid="stAppViewContainer"] .main .stDownloadButton button {{
      background: #218c4d !important;
      background-color: #218c4d !important;
      color: #ffffff !important;
      -webkit-text-fill-color: #ffffff !important;
      border-color: #218c4d !important;
    }}
    [data-testid="stAppViewContainer"] .main .stButton button:disabled,
    [data-testid="stAppViewContainer"] .main .stButton button[disabled] {{
      background: #26372c !important;
      background-color: #26372c !important;
      color: #e4eee7 !important;
      -webkit-text-fill-color: #e4eee7 !important;
      border: 1px solid #405b48 !important;
      opacity: 1 !important;
      cursor: not-allowed !important;
    }}
    [data-testid="stAppViewContainer"] .main .stButton button:disabled *,
    [data-testid="stAppViewContainer"] .main .stButton button[disabled] * {{
      color: #e4eee7 !important;
      -webkit-text-fill-color: #e4eee7 !important;
      opacity: 1 !important;
    }}
    [data-testid="stAppViewContainer"] .main .stButton button:hover,
    [data-testid="stAppViewContainer"] .main .stDownloadButton button:hover {{
      border-color: #55d982 !important;
      filter: brightness(1.08);
    }}

    /* File uploader: dark panel and readable helper text. */
    [data-testid="stFileUploaderDropzone"] {{
      background: #101b14 !important;
      background-color: #101b14 !important;
      border: 1px dashed #4b7658 !important;
      border-radius: 14px !important;
    }}
    [data-testid="stFileUploaderDropzone"] *,
    [data-testid="stFileUploaderDropzoneInstructions"] *,
    [data-testid="stFileUploaderDropzone"] small {{
      color: #eaf4ed !important;
      -webkit-text-fill-color: #eaf4ed !important;
      opacity: 1 !important;
    }}
    [data-testid="stFileUploaderDropzone"] button {{
      background: #f4f8f5 !important;
      background-color: #f4f8f5 !important;
      color: #173522 !important;
      -webkit-text-fill-color: #173522 !important;
      border: 1px solid #b8d0bf !important;
    }}
    [data-testid="stFileUploaderDropzone"] button * {{
      color: #173522 !important;
      -webkit-text-fill-color: #173522 !important;
    }}

    /* Student-focused workspace layout */
    .doc-hero-wide {{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(280px,.8fr);gap:26px;align-items:center;min-height:245px;}}
    .doc-hero-copy {{position:relative;z-index:1;}}
    .doc-dot {{color:#55d982!important;}}
    .doc-hero-highlights {{display:flex;flex-direction:column;gap:10px;max-width:360px;justify-self:end;width:100%;}}
    .doc-highlight {{display:flex;align-items:center;gap:13px;padding:13px 16px;border-radius:16px;border:1px solid var(--doc-border);background:rgba(12,35,24,.78);}}
    .doc-highlight>span {{font-size:27px;}}
    .doc-highlight strong {{display:block;color:#f4f8f5!important;font-size:15px;}}
    .doc-highlight small {{display:block;color:#c0d2c6!important;font-size:12px;margin-top:3px;}}
    .doc-highlight.green {{border-color:#176d47;background:rgba(15,100,61,.22);}}
    .doc-highlight.blue {{border-color:#155c91;background:rgba(18,93,151,.19);}}
    .doc-highlight.gold {{border-color:#79611b;background:rgba(121,97,27,.17);}}
    .doc-chat-title {{display:flex;align-items:center;gap:14px;margin:6px 0 18px;}}
    .doc-chat-title .doc-section-heading {{font-size:25px;margin:0 0 4px;}}
    .doc-chat-title .doc-section-sub {{margin:0;}}
    .doc-chat-icon {{display:flex;align-items:center;justify-content:center;width:58px;height:58px;border-radius:15px;background:linear-gradient(135deg,#22d879,#0f9d58);font-size:28px;flex-shrink:0;}}
    .doc-upload-heading {{min-height:180px;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;border:1px dashed #32875a;border-radius:15px;background:linear-gradient(135deg,rgba(15,91,54,.18),rgba(10,30,20,.55));padding:18px 12px 4px;}}
    .doc-upload-symbol {{font-size:44px;color:#6ee7a0!important;line-height:1.2;}}
    .doc-upload-heading h3 {{color:#f4f8f5!important;font-size:20px;margin:8px 0 4px;}}
    .doc-upload-heading p {{color:#c8d8ce!important;font-size:14px;margin:0 0 12px;}}
    .doc-examples-heading {{color:#f4f8f5!important;font-weight:800;font-size:18px;padding:14px 14px 8px;border:1px solid var(--doc-border);border-bottom:0;border-radius:15px 15px 0 0;background:var(--doc-panel);}}
    [data-testid="stAppViewContainer"] .main [data-testid="stVerticalBlock"] .stButton button {{text-align:left!important;}}
    .doc-first-use {{margin-top:18px;}}
    .doc-benefit-grid {{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-top:22px;}}
    .doc-benefit {{display:flex;gap:11px;align-items:flex-start;padding:16px 14px;border:1px solid var(--doc-border);border-radius:15px;background:var(--doc-panel);min-height:105px;}}
    .doc-benefit strong {{display:block;color:var(--doc-text)!important;font-size:14px;margin:1px 0 5px;}}
    .doc-benefit p {{color:var(--doc-muted)!important;font-size:12px;line-height:1.5;margin:0;}}
    .benefit-icon {{display:flex;align-items:center;justify-content:center;width:42px;height:42px;border-radius:11px;font-size:22px;flex-shrink:0;color:#fff!important;}}
    .benefit-icon.purple {{background:#8b5cf6;}} .benefit-icon.green {{background:#0f9d68;}} .benefit-icon.blue {{background:#0891b2;}} .benefit-icon.pink {{background:#db477e;}}
    .doc-footer {{color:#b8c9be!important;border-top:1px solid var(--doc-border);padding-top:15px;margin-top:25px;font-size:12px;}}
    @media(max-width:850px) {{.doc-hero-wide{{grid-template-columns:1fr;}}.doc-hero-highlights{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));max-width:none;}}.doc-benefit-grid{{grid-template-columns:repeat(2,minmax(0,1fr));}}}}
    @media(max-width:560px) {{.doc-hero-highlights{{grid-template-columns:1fr;}}.doc-benefit-grid{{grid-template-columns:1fr;}}.doc-chat-title{{align-items:flex-start;}}}}
    </style>
    """, unsafe_allow_html=True)

    # Quick prompts use Streamlit primary buttons (not disabled secondary
    # buttons), so the green surface and white text remain visible in all themes.
    st.markdown(
        """
        <style>
        [data-testid="stAppViewContainer"] .main .st-key-doc_examples_container button[kind="primary"],
        [data-testid="stAppViewContainer"] .main .st-key-doc_examples_container [data-testid="stBaseButton-primary"] {
            background: #159957 !important;
            background-color: #159957 !important;
            color: #ffffff !important;
            -webkit-text-fill-color: #ffffff !important;
            border: 1px solid #37c978 !important;
            border-radius: 12px !important;
            min-height: 48px !important;
            opacity: 1 !important;
            box-shadow: 0 3px 10px rgba(0,0,0,.16) !important;
        }
        [data-testid="stAppViewContainer"] .main .st-key-doc_examples_container button[kind="primary"] *,
        [data-testid="stAppViewContainer"] .main .st-key-doc_examples_container [data-testid="stBaseButton-primary"] * {
            color: #ffffff !important;
            -webkit-text-fill-color: #ffffff !important;
            opacity: 1 !important;
        }
        [data-testid="stAppViewContainer"] .main .st-key-doc_examples_container button[kind="primary"]:hover,
        [data-testid="stAppViewContainer"] .main .st-key-doc_examples_container [data-testid="stBaseButton-primary"]:hover {
            background: #087a43 !important;
            background-color: #087a43 !important;
            border-color: #72efa0 !important;
        }

    /* FINAL DOCUMENT CHAT CONTROL FIX:
       Keep the reset action dark-green with readable white text, and prevent
       the native file-picker button from flashing to a white surface on click. */
    [data-testid="stAppViewContainer"] .main .st-key-reset_document_chat button,
    [data-testid="stAppViewContainer"] .main .st-key-reset_document_chat button:hover,
    [data-testid="stAppViewContainer"] .main .st-key-reset_document_chat button:focus,
    [data-testid="stAppViewContainer"] .main .st-key-reset_document_chat button:active,
    [data-testid="stAppViewContainer"] .main .st-key-reset_document_chat [data-testid^="stBaseButton"] {
        background: linear-gradient(100deg,#20c978,#0e9c5b) !important;
        background-color: #159e5b !important;
        color: #062414 !important;
        -webkit-text-fill-color: #062414 !important;
        border: 1px solid #25c879 !important;
        border-radius: 12px !important;
        opacity: 1 !important;
        box-shadow: none !important;
    }
    [data-testid="stAppViewContainer"] .main .st-key-reset_document_chat button *,
    [data-testid="stAppViewContainer"] .main .st-key-reset_document_chat [data-testid^="stBaseButton"] * {
        color: #062414 !important;
        -webkit-text-fill-color: #062414 !important;
        opacity: 1 !important;
    }
    [data-testid="stAppViewContainer"] .main [data-testid="stFileUploaderDropzone"] button,
    [data-testid="stAppViewContainer"] .main [data-testid="stFileUploaderDropzone"] button:hover,
    [data-testid="stAppViewContainer"] .main [data-testid="stFileUploaderDropzone"] button:focus,
    [data-testid="stAppViewContainer"] .main [data-testid="stFileUploaderDropzone"] button:active,
    [data-testid="stAppViewContainer"] .main [data-testid="stFileUploaderDropzone"] button:focus-visible {
        background: #176b3c !important;
        background-color: #176b3c !important;
        color: #ffffff !important;
        -webkit-text-fill-color: #ffffff !important;
        border: 1px solid #35c978 !important;
        box-shadow: 0 0 0 2px rgba(53,201,120,.18) !important;
        opacity: 1 !important;
        outline: none !important;
    }
    [data-testid="stAppViewContainer"] .main [data-testid="stFileUploaderDropzone"] button *,
    [data-testid="stAppViewContainer"] .main [data-testid="stFileUploaderDropzone"] button:hover *,
    [data-testid="stAppViewContainer"] .main [data-testid="stFileUploaderDropzone"] button:focus *,
    [data-testid="stAppViewContainer"] .main [data-testid="stFileUploaderDropzone"] button:active * {
        color: #ffffff !important;
        -webkit-text-fill-color: #ffffff !important;
        opacity: 1 !important;
    }

        </style>
        """,
        unsafe_allow_html=True,
    )

    # Keep this as a plain string (not an f-string): CSS braces must not be
    # interpreted by Python. Target each quick-question button explicitly so
    # Streamlit's default white secondary-button style cannot override it.
    st.markdown(
        """
        <style>
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_0 button,
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_1 button,
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_2 button,
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_3 button,
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_4 button {
          background: #142c20 !important;
          background-color: #142c20 !important;
          color: #f4f8f5 !important;
          -webkit-text-fill-color: #f4f8f5 !important;
          border: 1px solid #2d6041 !important;
          border-radius: 12px !important;
          min-height: 48px !important;
          text-align: left !important;
          box-shadow: 0 2px 8px rgba(0,0,0,.18) !important;
        }
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_0 button *,
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_1 button *,
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_2 button *,
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_3 button *,
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_4 button * {
          color: #f4f8f5 !important;
          -webkit-text-fill-color: #f4f8f5 !important;
          opacity: 1 !important;
        }
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_0 button:hover,
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_1 button:hover,
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_2 button:hover,
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_3 button:hover,
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_4 button:hover {
          background: #1b4530 !important;
          background-color: #1b4530 !important;
          border-color: #55d982 !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


    # Final override: Streamlit may render disabled buttons with its own white
    # surface. These selectors deliberately target the actual BaseWeb buttons.
    st.markdown(
        """
        <style>
        /* Example question buttons, including disabled-before-upload state. */
        [data-testid="stAppViewContainer"] .main [class*="st-key-doc_quick_"] button,
        [data-testid="stAppViewContainer"] .main [class*="st-key-doc_quick_"] button:disabled,
        [data-testid="stAppViewContainer"] .main [class*="st-key-doc_quick_"] [data-testid^="stBaseButton"] {
          background: #143522 !important;
          background-color: #143522 !important;
          color: #ffffff !important;
          -webkit-text-fill-color: #ffffff !important;
          border: 1px solid #34794d !important;
          border-radius: 12px !important;
          opacity: 1 !important;
          min-height: 48px !important;
          box-shadow: none !important;
        }
        [data-testid="stAppViewContainer"] .main [class*="st-key-doc_quick_"] button *,
        [data-testid="stAppViewContainer"] .main [class*="st-key-doc_quick_"] button:disabled * {
          color: #ffffff !important;
          -webkit-text-fill-color: #ffffff !important;
          opacity: 1 !important;
        }
        [data-testid="stAppViewContainer"] .main [class*="st-key-doc_quick_"] button:hover:not(:disabled) {
          background: #1d5734 !important;
          background-color: #1d5734 !important;
          border-color: #6ee79a !important;
        }
        /* Primary actions stay readable when enabled or disabled. */
        [data-testid="stAppViewContainer"] .main button[kind="primary"],
        [data-testid="stAppViewContainer"] .main button[kind="primary"]:disabled,
        [data-testid="stAppViewContainer"] .main [data-testid="stBaseButton-primary"],
        [data-testid="stAppViewContainer"] .main [data-testid="stBaseButton-primary"]:disabled {
          background: #168447 !important;
          background-color: #168447 !important;
          color: #ffffff !important;
          -webkit-text-fill-color: #ffffff !important;
          border: 1px solid #168447 !important;
          opacity: 1 !important;
        }
        [data-testid="stAppViewContainer"] .main button[kind="primary"] *,
        [data-testid="stAppViewContainer"] .main [data-testid="stBaseButton-primary"] * {
          color: #ffffff !important;
          -webkit-text-fill-color: #ffffff !important;
          opacity: 1 !important;
        }
        /* Select controls are white, so their text and arrows must be dark. */
        [data-testid="stAppViewContainer"] .main [data-baseweb="select"] > div {
          background: #ffffff !important;
          background-color: #ffffff !important;
          border-color: #b9cbbf !important;
        }
        [data-testid="stAppViewContainer"] .main [data-baseweb="select"] input,
        [data-testid="stAppViewContainer"] .main [data-baseweb="select"] span,
        [data-testid="stAppViewContainer"] .main [data-baseweb="select"] svg {
          color: #183523 !important;
          fill: #183523 !important;
          -webkit-text-fill-color: #183523 !important;
          opacity: 1 !important;
        }
        [data-baseweb="popover"] [role="listbox"],
        [data-baseweb="popover"] [role="option"],
        [data-baseweb="popover"] [role="option"] * {
          background-color: #ffffff !important;
          color: #183523 !important;
          -webkit-text-fill-color: #183523 !important;
          opacity: 1 !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


    # Design 1 finishing layer: polished card surfaces and high-contrast controls.
    # This is a plain CSS string (not an f-string), so CSS braces stay literal.
    st.markdown(
        """
        <style>
        /* Give the document workspace a consistent, premium forest-green look. */
        [data-testid="stAppViewContainer"] .main .doc-hero {
            padding: 30px 32px !important;
            border: 1px solid #24583a !important;
            border-radius: 22px !important;
            background: radial-gradient(circle at 85% 15%, rgba(27,180,100,.17), transparent 34%),
                        linear-gradient(135deg, #0d1b13 0%, #101d16 55%, #09130e 100%) !important;
            box-shadow: 0 14px 36px rgba(0,0,0,.18) !important;
        }
        [data-testid="stAppViewContainer"] .main .doc-section-heading,
        [data-testid="stAppViewContainer"] .main .doc-examples-heading {
            color: #f7fbf8 !important;
            -webkit-text-fill-color: #f7fbf8 !important;
        }
        [data-testid="stAppViewContainer"] .main .doc-section-sub,
        [data-testid="stAppViewContainer"] .main .doc-hero p {
            color: #c9d9ce !important;
            -webkit-text-fill-color: #c9d9ce !important;
        }
        /* Native tabs become three clear navigation cards. */
        [data-testid="stAppViewContainer"] .main [data-testid="stTabs"] [role="tablist"] {
            gap: 8px !important;
            border-bottom: 1px solid #244b34 !important;
            padding: 5px 0 9px !important;
        }
        [data-testid="stAppViewContainer"] .main [data-testid="stTabs"] button[role="tab"] {
            background: #101e16 !important;
            border: 1px solid #294b36 !important;
            border-radius: 12px !important;
            padding: 11px 16px !important;
            min-height: 48px !important;
        }
        [data-testid="stAppViewContainer"] .main [data-testid="stTabs"] button[role="tab"] *,
        [data-testid="stAppViewContainer"] .main [data-testid="stTabs"] button[role="tab"] {
            color: #eaf4ed !important;
            -webkit-text-fill-color: #eaf4ed !important;
            opacity: 1 !important;
            font-weight: 700 !important;
        }
        [data-testid="stAppViewContainer"] .main [data-testid="stTabs"] button[aria-selected="true"] {
            background: linear-gradient(135deg,#20c978,#11965a) !important;
            border-color: #35db8b !important;
            box-shadow: 0 5px 16px rgba(24,190,111,.2) !important;
        }
        [data-testid="stAppViewContainer"] .main [data-testid="stTabs"] button[aria-selected="true"],
        [data-testid="stAppViewContainer"] .main [data-testid="stTabs"] button[aria-selected="true"] * {
            color: #062414 !important;
            -webkit-text-fill-color: #062414 !important;
        }
        /* Upload zone: dark green card; native browse button stays light and readable. */
        [data-testid="stAppViewContainer"] .main [data-testid="stFileUploaderDropzone"] {
            background: linear-gradient(145deg,#10271a,#0d1c13) !important;
            border: 1px dashed #3e9a62 !important;
            border-radius: 16px !important;
            min-height: 118px !important;
        }
        [data-testid="stAppViewContainer"] .main [data-testid="stFileUploaderDropzoneInstructions"],
        [data-testid="stAppViewContainer"] .main [data-testid="stFileUploaderDropzoneInstructions"] * {
            color: #eaf5ee !important;
            -webkit-text-fill-color: #eaf5ee !important;
            opacity: 1 !important;
        }
        [data-testid="stAppViewContainer"] .main [data-testid="stFileUploaderDropzone"] button {
            background: #eaf8ef !important;
            border: 1px solid #b8dfc5 !important;
            border-radius: 10px !important;
        }
        [data-testid="stAppViewContainer"] .main [data-testid="stFileUploaderDropzone"] button,
        [data-testid="stAppViewContainer"] .main [data-testid="stFileUploaderDropzone"] button * {
            color: #123b24 !important;
            -webkit-text-fill-color: #123b24 !important;
            opacity: 1 !important;
        }
        /* Left upload card and right question card, matching Design 1. */
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel,
        [data-testid="stAppViewContainer"] .main .st-key-doc_examples_container {
            background: linear-gradient(145deg,rgba(13,39,25,.92),rgba(10,25,17,.96)) !important;
            border: 1px solid #245b3a !important;
            border-radius: 16px !important;
            padding: 16px !important;
            box-shadow: 0 8px 22px rgba(0,0,0,.13) !important;
        }
        [data-testid="stAppViewContainer"] .main .st-key-doc_examples_container {
            padding-top: 8px !important;
        }
        /* Quick question cards: explicitly cover Streamlit secondary + disabled states. */
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_0 button,
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_1 button,
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_2 button,
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_3 button,
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_4 button,
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_0 [data-testid^="stBaseButton"],
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_1 [data-testid^="stBaseButton"],
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_2 [data-testid^="stBaseButton"],
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_3 [data-testid^="stBaseButton"],
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_4 [data-testid^="stBaseButton"] {
            background: linear-gradient(110deg,#102b1d,#142f22) !important;
            background-color: #123021 !important;
            color: #f5fff8 !important;
            -webkit-text-fill-color: #f5fff8 !important;
            border: 1px solid #2d7048 !important;
            border-radius: 13px !important;
            min-height: 54px !important;
            opacity: 1 !important;
            box-shadow: 0 4px 12px rgba(0,0,0,.14) !important;
        }
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_0 button *,
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_1 button *,
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_2 button *,
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_3 button *,
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_4 button * {
            color: #f5fff8 !important;
            -webkit-text-fill-color: #f5fff8 !important;
            opacity: 1 !important;
        }
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_0 button:hover,
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_1 button:hover,
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_2 button:hover,
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_3 button:hover,
        [data-testid="stAppViewContainer"] .main .st-key-doc_quick_4 button:hover {
            background: #1a5032 !important;
            border-color: #65e79a !important;
            transform: translateY(-1px);
        }
        /* Language selectors: white surface means dark text and dark arrow. */
        [data-testid="stAppViewContainer"] .main [data-baseweb="select"] > div {
            background: #f8fcf9 !important;
            border: 1px solid #b8d4c1 !important;
            border-radius: 11px !important;
            min-height: 46px !important;
        }
        [data-testid="stAppViewContainer"] .main [data-baseweb="select"] input,
        [data-testid="stAppViewContainer"] .main [data-baseweb="select"] span,
        [data-testid="stAppViewContainer"] .main [data-baseweb="select"] svg {
            color: #173b25 !important;
            fill: #173b25 !important;
            -webkit-text-fill-color: #173b25 !important;
            opacity: 1 !important;
        }
        /* Translate/upload primary action, including disabled state. */
        [data-testid="stAppViewContainer"] .main button[kind="primary"],
        [data-testid="stAppViewContainer"] .main button[kind="primary"]:disabled,
        [data-testid="stAppViewContainer"] .main [data-testid="stBaseButton-primary"] {
            background: linear-gradient(100deg,#20c978,#0e9c5b) !important;
            border: 1px solid #25c879 !important;
            border-radius: 12px !important;
            color: #062414 !important;
            -webkit-text-fill-color: #062414 !important;
            opacity: 1 !important;
            min-height: 50px !important;
            font-weight: 800 !important;
        }
        [data-testid="stAppViewContainer"] .main button[kind="primary"] *,
        [data-testid="stAppViewContainer"] .main [data-testid="stBaseButton-primary"] * {
            color: #062414 !important;
            -webkit-text-fill-color: #062414 !important;
            opacity: 1 !important;
        }
        .doc-benefit-grid { margin-top: 22px !important; }
        @media(max-width:760px) {
            [data-testid="stAppViewContainer"] .main .doc-hero {padding:22px 18px !important;}
            [data-testid="stAppViewContainer"] .main [data-testid="stTabs"] [role="tablist"] {flex-wrap:wrap !important;}
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


    # FINAL HIGH-CONTRAST PATCH. Older theme rules above forced pale/white text
    # onto light panels. These page-scoped rules intentionally override them.
    st.markdown("""
    <style>
    [data-testid="stAppViewContainer"]:has(.doc-page) {
        background: #f7fbf8 !important;
        background-color: #f7fbf8 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .main,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stMain"],
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stMainBlockContainer"] {
        background: transparent !important;
        color: #173b26 !important;
    }
    /* All ordinary page copy: deep green, never pale green or white. */
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-page h1,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-page h2,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-page h3,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-page h4,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-page p,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-page li,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-page label,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-page small,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-page strong,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-page span,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-page [data-testid="stMarkdownContainer"],
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-page [data-testid="stMarkdownContainer"] * {
        color: #173b26 !important;
        -webkit-text-fill-color: #173b26 !important;
        opacity: 1 !important;
        text-shadow: none !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-page .doc-muted,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-page .doc-section-sub,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-page .doc-file-size,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-page .doc-footer {
        color: #52685a !important;
        -webkit-text-fill-color: #52685a !important;
    }
    /* White cards and pale-mint upload surfaces. */
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_upload_panel,
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_translation_panel,
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_knowledge_panel,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-panel {
        background: #ffffff !important;
        background-color: #ffffff !important;
        color: #173b26 !important;
        border-color: #d5e8da !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploader"],
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzone"] {
        background: #f2faf4 !important;
        background-color: #f2faf4 !important;
        color: #244b32 !important;
        border: 1.5px dashed #63ad7c !important;
        border-radius: 14px !important;
        opacity: 1 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploader"] *,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzoneInstructions"],
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzoneInstructions"] *,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploader"] small {
        color: #244b32 !important;
        -webkit-text-fill-color: #244b32 !important;
        opacity: 1 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzone"] button,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzone"] button * {
        background: #168447 !important;
        color: #ffffff !important;
        -webkit-text-fill-color: #ffffff !important;
        border-color: #168447 !important;
        opacity: 1 !important;
    }
    /* Tabs and language dropdowns. */
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stTabs"] button[role="tab"],
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stTabs"] button[role="tab"] * {
        color: #234b32 !important;
        -webkit-text-fill-color: #234b32 !important;
        opacity: 1 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-baseweb="select"] > div,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-baseweb="input"] > div {
        background: #ffffff !important;
        color: #173b26 !important;
        border-color: #bfd8c6 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-baseweb="select"] input,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-baseweb="select"] span,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-baseweb="select"] svg {
        color: #173b26 !important;
        fill: #173b26 !important;
        -webkit-text-fill-color: #173b26 !important;
        opacity: 1 !important;
    }
    /* Main action buttons keep white labels on green backgrounds. */
    [data-testid="stAppViewContainer"]:has(.doc-page) .stButton button[kind="primary"],
    [data-testid="stAppViewContainer"]:has(.doc-page) .stButton button[kind="primary"] *,
    [data-testid="stAppViewContainer"]:has(.doc-page) .stDownloadButton button,
    [data-testid="stAppViewContainer"]:has(.doc-page) .stDownloadButton button * {
        background: #168447 !important;
        color: #ffffff !important;
        -webkit-text-fill-color: #ffffff !important;
        border-color: #168447 !important;
        opacity: 1 !important;
    }
    </style>
    """, unsafe_allow_html=True)


def _render_upload_success(response) -> None:
    _html(
        """
        <div class="doc-callout">
          <strong style="color:#75e49a;">✓ Upload completed</strong><br>
          Your document was sent to the selected language knowledge base.
        </div>
        """
    )
    if isinstance(response, dict):
        with st.expander("View upload details"):
            st.json(response)


def _render_translation() -> None:
    """Student-friendly translation workspace; keeps the existing translation API."""
    st.markdown(
        """
        <div class="doc-translate-heading">
          <div class="doc-translate-icon">🌐</div>
          <div>
            <div class="doc-section-heading">Translate your document</div>
            <div class="doc-section-sub">
              Convert lecture notes, assignments and study material into your preferred language.
            </div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Translation-only styling. This block is intentionally loaded immediately
    # before the widgets and uses stronger selectors than the legacy page CSS.
    st.markdown("""
    <style>
    html body [data-testid="stAppViewContainer"] .main .st-key-doc_translation_panel {
        background: #ffffff !important;
        background-color: #ffffff !important;
        border: 1px solid #d7e6db !important;
        border-radius: 18px !important;
        padding: 24px !important;
        box-shadow: 0 10px 28px rgba(24, 74, 43, .07) !important;
    }
    html body [data-testid="stAppViewContainer"] .main .st-key-doc_translation_panel .doc-translate-panel-title,
    html body [data-testid="stAppViewContainer"] .main .st-key-doc_translation_panel [data-testid="stWidgetLabel"],
    html body [data-testid="stAppViewContainer"] .main .st-key-doc_translation_panel [data-testid="stWidgetLabel"] *,
    html body [data-testid="stAppViewContainer"] .main .st-key-doc_translation_panel label,
    html body [data-testid="stAppViewContainer"] .main .st-key-doc_translation_panel label *,
    html body [data-testid="stAppViewContainer"] .main .st-key-doc_translation_panel label p {
        color: #173b26 !important;
        -webkit-text-fill-color: #173b26 !important;
        opacity: 1 !important;
        font-weight: 700 !important;
        text-shadow: none !important;
    }
    html body [data-testid="stAppViewContainer"] .main .st-key-doc_translation_panel .doc-translate-help {
        color: #52685a !important;
        -webkit-text-fill-color: #52685a !important;
        opacity: 1 !important;
        font-size: 13px !important;
    }
    html body [data-testid="stAppViewContainer"] .main .st-key-doc_translation_panel [data-testid="stFileUploader"],
    html body [data-testid="stAppViewContainer"] .main .st-key-doc_translation_panel [data-testid="stFileUploaderDropzone"] {
        background: #f2faf4 !important;
        background-color: #f2faf4 !important;
        border: 1.5px dashed #70b987 !important;
        border-radius: 14px !important;
        color: #244b32 !important;
        opacity: 1 !important;
    }
    html body [data-testid="stAppViewContainer"] .main .st-key-doc_translation_panel [data-testid="stFileUploader"] *,
    html body [data-testid="stAppViewContainer"] .main .st-key-doc_translation_panel [data-testid="stFileUploaderDropzoneInstructions"],
    html body [data-testid="stAppViewContainer"] .main .st-key-doc_translation_panel [data-testid="stFileUploaderDropzoneInstructions"] *,
    html body [data-testid="stAppViewContainer"] .main .st-key-doc_translation_panel [data-testid="stFileUploader"] small {
        color: #244b32 !important;
        -webkit-text-fill-color: #244b32 !important;
        opacity: 1 !important;
        text-shadow: none !important;
    }
    html body [data-testid="stAppViewContainer"] .main .st-key-doc_translation_panel [data-testid="stFileUploaderDropzone"] button,
    html body [data-testid="stAppViewContainer"] .main .st-key-doc_translation_panel [data-testid="stFileUploaderDropzone"] button * {
        background: #168447 !important;
        color: #ffffff !important;
        -webkit-text-fill-color: #ffffff !important;
        border: 1px solid #168447 !important;
        opacity: 1 !important;
    }
    html body [data-testid="stAppViewContainer"] .main .st-key-doc_translation_panel [data-baseweb="select"] > div {
        background: #ffffff !important;
        border: 1px solid #bfd8c6 !important;
        border-radius: 10px !important;
        min-height: 46px !important;
    }
    html body [data-testid="stAppViewContainer"] .main .st-key-doc_translation_panel [data-baseweb="select"] input,
    html body [data-testid="stAppViewContainer"] .main .st-key-doc_translation_panel [data-baseweb="select"] span,
    html body [data-testid="stAppViewContainer"] .main .st-key-doc_translation_panel [data-baseweb="select"] svg {
        color: #173b26 !important;
        fill: #173b26 !important;
        -webkit-text-fill-color: #173b26 !important;
        opacity: 1 !important;
    }
    html body [data-testid="stAppViewContainer"] .main .st-key-doc_translation_panel .st-key-translate_complete_document button,
    html body [data-testid="stAppViewContainer"] .main .st-key-doc_translation_panel .st-key-translate_complete_document button *,
    html body [data-testid="stAppViewContainer"] .main .st-key-doc_translation_panel button[kind="primary"],
    html body [data-testid="stAppViewContainer"] .main .st-key-doc_translation_panel button[kind="primary"] * {
        background: #168447 !important;
        color: #ffffff !important;
        -webkit-text-fill-color: #ffffff !important;
        border-color: #168447 !important;
        opacity: 1 !important;
        font-weight: 800 !important;
    }
    </style>
    """, unsafe_allow_html=True)

    with st.container(key="doc_translation_panel"):
        _html(
            '<div class="doc-translate-panel-title">📄 1. Choose your document</div>'
            '<div class="doc-translate-help">PDF, DOCX, TXT, XLSX, PPTX or image files · Upload once, then choose the languages.</div>'
        )
        translation_file = st.file_uploader(
            "Choose a document to translate",
            type=["pdf", "docx", "txt", "xlsx", "pptx", "png", "jpg", "jpeg", "tif", "tiff", "bmp", "webp"],
            key="document_translation_uploader",
            help="Supported formats: PDF, DOCX, TXT, XLSX, PPTX, PNG, JPG, TIFF, BMP, and WEBP.",
        )

        if translation_file:
            st.markdown(
                f"""
                <div class="doc-file-card">
                  <div class="doc-file-icon">📄</div>
                  <div>
                    <div class="doc-file-name">{html.escape(translation_file.name)}</div>
                    <div class="doc-file-size">{translation_file.size / 1024:.1f} KB · Ready to translate</div>
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.markdown(
            '<div class="doc-translate-panel-title" style="margin-top:20px;">🌍 2. Select languages</div>'
            '<div class="doc-translate-help">Choose the language of your original file and the language you want.</div>',
            unsafe_allow_html=True,
        )
        source_col, target_col = st.columns(2, gap="medium")
        with source_col:
            source_label = st.selectbox(
                "Original language",
                list(LANGUAGE_OPTIONS.keys()),
                key="document_translation_source",
            )
        with target_col:
            target_label = st.selectbox(
                "Translate into",
                list(LANGUAGE_OPTIONS.keys()),
                index=1,
                key="document_translation_target",
            )

        if source_label == target_label:
            st.info("Choose different source and target languages to translate the document.")

        translate_clicked = st.button(
            "🌐  Translate my document",
            type="primary",
            use_container_width=True,
            key="translate_complete_document",
        )

        if translate_clicked:
            if translation_file is None:
                st.warning("Please upload a PDF, DOCX, or TXT file first.")
            elif source_label == target_label:
                st.warning("Please choose two different languages.")
            else:
                try:
                    with st.spinner("Translating your document. This may take a little time..."):
                        result = APIClient.translate_document(
                            uploaded_file=translation_file,
                            source_language=LANGUAGE_OPTIONS[source_label],
                            target_language=LANGUAGE_OPTIONS[target_label],
                        )

                    translated_text = result.get("translated_text", "")
                    if result.get("file_bytes"):
                        st.session_state["translated_document_file_bytes"] = result["file_bytes"]
                        st.session_state["translated_document_file_name"] = result["filename"]
                        st.session_state["translated_document_file_type"] = result["content_type"]
                        st.session_state["translated_document_text"] = ""
                        st.session_state.pop("translated_document_name", None)
                        st.success("Translated document is ready to download.")
                    elif not result.get("success") or not translated_text.strip():
                        st.error("Translation failed or returned empty text.")
                    else:
                        st.session_state["translated_document_text"] = translated_text
                        st.session_state["translated_document_name"] = translation_file.name
                        st.session_state["translated_document_language"] = LANGUAGE_OPTIONS[target_label]
                        st.session_state.pop("translated_document_file_bytes", None)
                        st.success("Document translation completed.")
                except Exception as exc:
                    st.error(f"Document translation failed: {exc}")

    if st.session_state.get("translated_document_file_bytes"):
        st.markdown("#### Your translated file")
        st.download_button(
            "⬇  Download translated document",
            data=st.session_state["translated_document_file_bytes"],
            file_name=st.session_state["translated_document_file_name"],
            mime=st.session_state["translated_document_file_type"],
            use_container_width=True,
            key="download_translated_document_file",
        )

    if st.session_state.get("translated_document_text"):
        st.markdown("#### Translation preview")
        st.text_area(
            "Translated text",
            value=st.session_state["translated_document_text"],
            height=320,
            key="translated_document_preview",
        )
        st.download_button(
            "⬇  Download translated text",
            data=st.session_state["translated_document_text"],
            file_name="translated_document.txt",
            mime="text/plain",
            use_container_width=True,
            key="download_translated_document_text",
        )



def _render_matching_document_uploader_style() -> None:
    """Use one clean mint upload surface for document chat and knowledge base."""
    st.markdown(
        """
        <style>
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel [data-testid="stFileUploader"],
        [data-testid="stAppViewContainer"] .main .st-key-doc_knowledge_panel [data-testid="stFileUploader"] {
            background: transparent !important;
            background-color: transparent !important;
            border: 0 !important;
            box-shadow: none !important;
            padding: 0 !important;
            margin: 8px 0 2px !important;
        }
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"],
        [data-testid="stAppViewContainer"] .main .st-key-doc_knowledge_panel [data-testid="stFileUploaderDropzone"] {
            box-sizing: border-box !important;
            display: flex !important;
            align-items: center !important;
            justify-content: flex-start !important;
            min-height: 116px !important;
            padding: 20px 22px !important;
            background: linear-gradient(135deg, #f9fdf9 0%, #edf8f0 100%) !important;
            background-color: #f4fbf6 !important;
            border: 1.5px dashed #79bd91 !important;
            border-radius: 16px !important;
            box-shadow: inset 0 1px 3px rgba(28, 95, 52, .035) !important;
        }
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] > div,
        [data-testid="stAppViewContainer"] .main .st-key-doc_knowledge_panel [data-testid="stFileUploaderDropzone"] > div,
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel [data-testid="stFileUploaderDropzoneInstructions"],
        [data-testid="stAppViewContainer"] .main .st-key-doc_knowledge_panel [data-testid="stFileUploaderDropzoneInstructions"],
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel [data-testid="stFileUploaderDropzoneInstructions"] *,
        [data-testid="stAppViewContainer"] .main .st-key-doc_knowledge_panel [data-testid="stFileUploaderDropzoneInstructions"] *,
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] small,
        [data-testid="stAppViewContainer"] .main .st-key-doc_knowledge_panel [data-testid="stFileUploaderDropzone"] small {
            background: transparent !important;
            background-color: transparent !important;
            color: #365c43 !important;
            -webkit-text-fill-color: #365c43 !important;
            opacity: 1 !important;
            text-shadow: none !important;
            font-size: 13px !important;
        }
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] button,
        [data-testid="stAppViewContainer"] .main .st-key-doc_knowledge_panel [data-testid="stFileUploaderDropzone"] button {
            background: #176b3c !important;
            background-color: #176b3c !important;
            color: #ffffff !important;
            -webkit-text-fill-color: #ffffff !important;
            border: 1px solid #176b3c !important;
            border-radius: 10px !important;
            min-height: 42px !important;
            padding: 0 17px !important;
            box-shadow: 0 3px 9px rgba(23, 107, 60, .15) !important;
            opacity: 1 !important;
        }
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] button *,
        [data-testid="stAppViewContainer"] .main .st-key-doc_knowledge_panel [data-testid="stFileUploaderDropzone"] button * {
            background: transparent !important;
            color: #ffffff !important;
            -webkit-text-fill-color: #ffffff !important;
            opacity: 1 !important;
            font-weight: 650 !important;
        }
        @media (max-width: 700px) {
            [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"],
            [data-testid="stAppViewContainer"] .main .st-key-doc_knowledge_panel [data-testid="stFileUploaderDropzone"] {
                min-height: 100px !important;
                padding: 14px !important;
                flex-wrap: wrap !important;
            }
        }

        /* Remove inherited dark backgrounds from every uploader child. */
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] *,
        [data-testid="stAppViewContainer"] .main .st-key-doc_knowledge_panel [data-testid="stFileUploaderDropzone"] * {
            background-color: transparent !important;
            background-image: none !important;
            box-shadow: none !important;
            text-shadow: none !important;
        }
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] button,
        [data-testid="stAppViewContainer"] .main .st-key-doc_knowledge_panel [data-testid="stFileUploaderDropzone"] button {
            background: #17834b !important;
            background-color: #17834b !important;
            border: 1px solid #17834b !important;
            color: #ffffff !important;
            -webkit-text-fill-color: #ffffff !important;
            box-shadow: 0 3px 10px rgba(23, 131, 75, .16) !important;
        }
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] button *,
        [data-testid="stAppViewContainer"] .main .st-key-doc_knowledge_panel [data-testid="stFileUploaderDropzone"] button * {
            background: transparent !important;
            background-color: transparent !important;
            color: #ffffff !important;
            -webkit-text-fill-color: #ffffff !important;
        }
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] small,
        [data-testid="stAppViewContainer"] .main .st-key-doc_knowledge_panel [data-testid="stFileUploaderDropzone"] small,
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] small *,
        [data-testid="stAppViewContainer"] .main .st-key-doc_knowledge_panel [data-testid="stFileUploaderDropzone"] small * {
            background: transparent !important;
            background-color: transparent !important;
            color: #365c43 !important;
            -webkit-text-fill-color: #365c43 !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    # High-contrast status card and reset button for Document Chat.
    st.markdown(
        """
        <style>
        .doc-ready-status {
            display: flex !important;
            align-items: center !important;
            gap: 15px !important;
            background: linear-gradient(120deg, #e9f8ee, #d8f2e1) !important;
            border: 1px solid #a5d6b3 !important;
            border-left: 5px solid #159957 !important;
            border-radius: 14px !important;
            padding: 17px 20px !important;
            margin: 14px 0 18px !important;
            box-shadow: 0 4px 14px rgba(0,0,0,.08) !important;
        }
        .doc-ready-icon {
            width: 42px !important;
            height: 42px !important;
            min-width: 42px !important;
            display: flex !important;
            align-items: center !important;
            justify-content: center !important;
            border-radius: 50% !important;
            background: #159957 !important;
            color: #ffffff !important;
            font-size: 23px !important;
            font-weight: 800 !important;
        }
        .doc-ready-content { flex: 1 !important; min-width: 0 !important; }
        .doc-ready-title {
            color: #14532d !important;
            -webkit-text-fill-color: #14532d !important;
            font-size: 16px !important;
            font-weight: 800 !important;
            margin-bottom: 5px !important;
        }
        .doc-ready-filename {
            color: #166534 !important;
            -webkit-text-fill-color: #166534 !important;
            font-size: 13px !important;
            font-weight: 700 !important;
            overflow-wrap: anywhere !important;
            margin-bottom: 4px !important;
        }
        .doc-ready-description {
            color: #42634d !important;
            -webkit-text-fill-color: #42634d !important;
            font-size: 12px !important;
            line-height: 1.5 !important;
        }
        .doc-ready-badge {
            background: #c3ead0 !important;
            color: #14532d !important;
            -webkit-text-fill-color: #14532d !important;
            border: 1px solid #8acba1 !important;
            padding: 6px 11px !important;
            border-radius: 20px !important;
            font-size: 10px !important;
            font-weight: 850 !important;
            white-space: nowrap !important;
        }
        .st-key-reset_document_chat button {
            background: #ffffff !important;
            background-color: #ffffff !important;
            color: #b42318 !important;
            -webkit-text-fill-color: #b42318 !important;
            border: 1px solid #e4b4b4 !important;
            border-radius: 11px !important;
            min-height: 44px !important;
            font-weight: 700 !important;
            box-shadow: none !important;
            opacity: 1 !important;
        }
        .st-key-reset_document_chat button * {
            color: #b42318 !important;
            -webkit-text-fill-color: #b42318 !important;
        }
        .st-key-reset_document_chat button:hover {
            background: #fff1f0 !important;
            border-color: #d97777 !important;
        }
        @media(max-width: 600px) {
            .doc-ready-status { flex-wrap: wrap !important; padding: 14px !important; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _render_knowledge_upload(language: str, language_name: str) -> None:
    st.markdown(
        """
        <div class="doc-translate-heading">
          <div class="doc-translate-icon">📚</div>
          <div>
            <div class="doc-section-heading">Add to the knowledge base</div>
            <div class="doc-section-sub">
              Share trusted material with Tribal AI so it can retrieve relevant information when answering questions.
            </div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.container(key="doc_knowledge_panel"):
        st.markdown(
            '<div class="doc-workspace-step">📚 1. Choose a knowledge document</div>'
            '<div class="doc-workspace-help">PDF, DOCX, TXT, XLSX, PPTX or image files · Select material you are allowed to share. '
            f'The selected knowledge language is <strong>{html.escape(language_name)}</strong>.</div>',
            unsafe_allow_html=True,
        )

        uploaded_file = st.file_uploader(
            "Choose a knowledge document",
            type=["pdf", "docx", "txt", "xlsx", "pptx", "png", "jpg", "jpeg", "tif", "tiff", "bmp", "webp"],
            key="knowledge_document_uploader",
            help="Supported formats: PDF, DOCX, TXT, XLSX, PPTX, PNG, JPG, TIFF, BMP, and WEBP.",
        )

        _render_matching_document_uploader_style()

        if uploaded_file:
            st.markdown(
                f"""
                <div class="doc-file-card">
                  <div class="doc-file-icon">📚</div>
                  <div>
                    <div class="doc-file-name">{html.escape(uploaded_file.name)}</div>
                    <div class="doc-file-size">{uploaded_file.size / 1024:.1f} KB · Knowledge base: {html.escape(language_name)}</div>
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.markdown(
            '<div class="doc-workspace-step" style="margin-top:20px;">🌍 2. Confirm destination</div>'
            '<div class="doc-workspace-help">This document will be added to the selected language knowledge base.</div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            f'<div class="doc-callout"><strong>Destination:</strong> {html.escape(language_name)} knowledge base</div>',
            unsafe_allow_html=True,
        )

        if st.button(
            "⬆  Upload to knowledge base",
            type="primary",
            use_container_width=True,
            key="upload_knowledge_document",
            disabled=uploaded_file is None,
        ):
            try:
                with st.spinner(f"Adding document to the {language_name} knowledge base..."):
                    response = APIClient.upload(
                        UPLOAD_ENDPOINT,
                        uploaded_file,
                        st.session_state.session_id,
                        language,
                    )
                _render_upload_success(response)
            except Exception as error:
                st.error(f"Upload failed: {error}")


def _render_document_chat() -> None:
    """Upload one document and chat with it using its saved document ID."""

    st.markdown("""
    <style>
    .st-key-doc_upload_panel,
    .st-key-doc_knowledge_panel {
        background: linear-gradient(145deg, #0d2117 0%, #10291c 100%) !important;
        border: 1px solid #28583a !important;
        border-radius: 18px !important;
        padding: 22px !important;
        margin: 12px 0 20px !important;
        box-shadow: 0 8px 24px rgba(20, 75, 43, .08) !important;
    }
    .st-key-doc_upload_panel [data-testid="stWidgetLabel"] *,
    .st-key-doc_upload_panel label,
    .st-key-doc_upload_panel label *,
    .st-key-doc_knowledge_panel [data-testid="stWidgetLabel"] *,
    .st-key-doc_knowledge_panel label,
    .st-key-doc_knowledge_panel label * {
        color: #f4fff7 !important;
        -webkit-text-fill-color: #f4fff7 !important;
        opacity: 1 !important;
        font-weight: 650 !important;
    }
    .st-key-doc_upload_panel [data-testid="stFileUploader"],
    .st-key-doc_knowledge_panel [data-testid="stFileUploader"] {
        background: transparent !important;
        border: 0 !important;
        padding: 0 !important;
        box-shadow: none !important;
    }
    .st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"],
    .st-key-doc_knowledge_panel [data-testid="stFileUploaderDropzone"] {
        background: linear-gradient(135deg, #142d1e, #10251a) !important;
        border: 1px dashed #55a875 !important;
        border-radius: 14px !important;
        min-height: 116px !important;
        padding: 18px 20px !important;
    }
    .st-key-doc_upload_panel [data-testid="stFileUploaderDropzoneInstructions"],
    .st-key-doc_upload_panel [data-testid="stFileUploaderDropzoneInstructions"] *,
    .st-key-doc_knowledge_panel [data-testid="stFileUploaderDropzoneInstructions"],
    .st-key-doc_knowledge_panel [data-testid="stFileUploaderDropzoneInstructions"] * {
        color: #e5f5e9 !important;
        -webkit-text-fill-color: #e5f5e9 !important;
        opacity: 1 !important;
    }
    .st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] button,
    .st-key-doc_knowledge_panel [data-testid="stFileUploaderDropzone"] button {
        background: #176b3c !important;
        color: #ffffff !important;
        -webkit-text-fill-color: #ffffff !important;
        border: 1px solid #45d889 !important;
        border-radius: 10px !important;
        min-height: 42px !important;
    }
    .st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] button *,
    .st-key-doc_knowledge_panel [data-testid="stFileUploaderDropzone"] button * {
        color: #ffffff !important;
        -webkit-text-fill-color: #ffffff !important;
    }
    .st-key-doc_upload_panel .doc-section-heading,
    .st-key-doc_knowledge_panel .doc-section-heading,
    .st-key-doc_upload_panel .doc-translate-panel-title,
    .st-key-doc_knowledge_panel .doc-translate-panel-title {
        color: #f4fff7 !important;
        -webkit-text-fill-color: #f4fff7 !important;
    }
    .st-key-doc_upload_panel .doc-section-sub,
    .st-key-doc_knowledge_panel .doc-section-sub,
    .st-key-doc_upload_panel .doc-translate-help,
    .st-key-doc_knowledge_panel .doc-translate-help {
        color: #c4ddcc !important;
        -webkit-text-fill-color: #c4ddcc !important;
    }
    .st-key-doc_upload_panel .doc-file-card,
    .st-key-doc_knowledge_panel .doc-file-card {
        background: #173b29 !important;
        border: 1px solid #356c49 !important;
        border-radius: 13px !important;
    }
    .st-key-doc_upload_panel .doc-file-name,
    .st-key-doc_knowledge_panel .doc-file-name {
        color: #ffffff !important;
        -webkit-text-fill-color: #ffffff !important;
    }
    .st-key-doc_upload_panel .doc-file-size,
    .st-key-doc_knowledge_panel .doc-file-size {
        color: #c5ddcd !important;
        -webkit-text-fill-color: #c5ddcd !important;
    }
    .st-key-doc_upload_panel .st-key-doc_prepare_action button,
    .st-key-doc_upload_panel .st-key-doc_prepare_action button *,
    .st-key-doc_knowledge_panel .st-key-upload_knowledge_document button,
    .st-key-doc_knowledge_panel .st-key-upload_knowledge_document button * {
        background: linear-gradient(90deg, #20bd70, #39d98a) !important;
        color: #062515 !important;
        -webkit-text-fill-color: #062515 !important;
        border: 1px solid #39d98a !important;
        border-radius: 11px !important;
        min-height: 48px !important;
        font-weight: 750 !important;
        opacity: 1 !important;
    }
    .st-key-doc_upload_panel .st-key-doc_prepare_action button:hover,
    .st-key-doc_knowledge_panel .st-key-upload_knowledge_document button:hover {
        filter: brightness(1.06) !important;
        transform: translateY(-1px);
    }
    .doc-workspace-step {
        color: #f4fff7 !important;
        font-size: 16px;
        font-weight: 800;
        margin: 2px 0 5px;
    }
    .doc-workspace-help {
        color: #c4ddcc !important;
        font-size: 13px;
        line-height: 1.6;
        margin: 0 0 14px;
    }
    @media(max-width:700px) {
        .st-key-doc_upload_panel,
        .st-key-doc_knowledge_panel {padding:16px !important;}
    }
    </style>
    """, unsafe_allow_html=True)

    # This CSS is deliberately a normal string (not an f-string), so CSS
    # braces cannot be interpreted as Python expressions.
    st.markdown("""
    <style>
    /* Document-chat layout: full-width sections avoid clipped Streamlit columns. */
    .main .st-key-doc_upload_panel {
        background: linear-gradient(145deg,#0d2117,#12291d) !important;
        border: 1px solid #28583a !important;
        border-radius: 18px !important;
        padding: 20px !important;
    }
    .main [data-testid="stFileUploaderDropzone"] {
        background: #10251a !important;
        border: 1px dashed #4a9b69 !important;
        border-radius: 14px !important;
        min-height: 112px !important;
    }
    .main [data-testid="stFileUploaderDropzone"] * {
        color: #f4fff7 !important;
        -webkit-text-fill-color: #f4fff7 !important;
        opacity: 1 !important;
    }
    .main [data-testid="stFileUploaderDropzone"] button,
    .main [data-testid="stFileUploaderDropzone"] button:hover,
    .main [data-testid="stFileUploaderDropzone"] button:focus,
    .main [data-testid="stFileUploaderDropzone"] button:active {
        background: #176b3c !important;
        background-color: #176b3c !important;
        color: #ffffff !important;
        -webkit-text-fill-color: #ffffff !important;
        border: 1px solid #39c978 !important;
        border-radius: 10px !important;
        box-shadow: none !important;
        opacity: 1 !important;
    }
    .main [data-testid="stFileUploaderDropzone"] button * {
        color: #ffffff !important;
        -webkit-text-fill-color: #ffffff !important;
    }
    .main .st-key-doc_prepare_action button,
    .main .st-key-doc_prepare_action button:hover,
    .main .st-key-doc_prepare_action button:focus,
    .main .st-key-doc_prepare_action button:active,
    .main .st-key-reset_document_chat button,
    .main .st-key-reset_document_chat button:hover,
    .main .st-key-reset_document_chat button:focus,
    .main .st-key-reset_document_chat button:active {
        background: #24c875 !important;
        background-color: #24c875 !important;
        color: #062414 !important;
        -webkit-text-fill-color: #062414 !important;
        border: 1px solid #45e092 !important;
        border-radius: 12px !important;
        font-weight: 750 !important;
        opacity: 1 !important;
        box-shadow: none !important;
    }
    .main .st-key-doc_prepare_action button *,
    .main .st-key-reset_document_chat button * {
        color: #062414 !important;
        -webkit-text-fill-color: #062414 !important;
        opacity: 1 !important;
    }

    /* Final high-specificity fix: target the keyed widget, not its parent
       container. Streamlit versions differ in their generated button markup. */
    [data-testid="stAppViewContainer"] .main
    [class*="st-key-prepare_document_chat"] button,
    [data-testid="stAppViewContainer"] .main
    [class*="st-key-prepare_document_chat"] [data-testid^="stBaseButton"],
    [data-testid="stAppViewContainer"] .main
    [class*="st-key-reset_document_chat"] button,
    [data-testid="stAppViewContainer"] .main
    [class*="st-key-reset_document_chat"] [data-testid^="stBaseButton"] {
        background: #20b96b !important;
        background-color: #20b96b !important;
        color: #062414 !important;
        -webkit-text-fill-color: #062414 !important;
        border: 1px solid #55e394 !important;
        border-radius: 12px !important;
        opacity: 1 !important;
        filter: none !important;
        box-shadow: none !important;
        /* Match the typography of the Translate my document button only. */
        font-family: inherit !important;
        font-size: 16px !important;
        font-weight: 400 !important;
        font-style: normal !important;
        line-height: 1.5 !important;
        letter-spacing: normal !important;
        min-height: 48px !important;
    }
    [data-testid="stAppViewContainer"] .main
    [class*="st-key-prepare_document_chat"] button *,
    [data-testid="stAppViewContainer"] .main
    [class*="st-key-prepare_document_chat"] [data-testid^="stBaseButton"] *,
    [data-testid="stAppViewContainer"] .main
    [class*="st-key-reset_document_chat"] button *,
    [data-testid="stAppViewContainer"] .main
    [class*="st-key-reset_document_chat"] [data-testid^="stBaseButton"] * {
        color: #062414 !important;
        -webkit-text-fill-color: #062414 !important;
        opacity: 1 !important;
        visibility: visible !important;
        font-family: inherit !important;
        font-size: 16px !important;
        font-weight: 400 !important;
        font-style: normal !important;
        line-height: 1.5 !important;
        letter-spacing: normal !important;
    }
    [data-testid="stAppViewContainer"] .main
    [class*="st-key-prepare_document_chat"] button:hover,
    [data-testid="stAppViewContainer"] .main
    [class*="st-key-reset_document_chat"] button:hover {
        background: #35d982 !important;
        background-color: #35d982 !important;
        border-color: #8cf0b5 !important;
    }
    [data-testid="stAppViewContainer"] .main
    [class*="st-key-prepare_document_chat"] button:disabled,
    [data-testid="stAppViewContainer"] .main
    [class*="st-key-reset_document_chat"] button:disabled {
        background: #24583b !important;
        background-color: #24583b !important;
        color: #ffffff !important;
        -webkit-text-fill-color: #ffffff !important;
        opacity: 1 !important;
    }
    [data-testid="stAppViewContainer"] .main
    [class*="st-key-prepare_document_chat"] button:disabled *,
    [data-testid="stAppViewContainer"] .main
    [class*="st-key-reset_document_chat"] button:disabled * {
        color: #ffffff !important;
        -webkit-text-fill-color: #ffffff !important;
        opacity: 1 !important;
    }
    /* Stable selector: keyed container wraps Streamlit's real button element. */
    [data-testid="stAppViewContainer"] .main
    .st-key-doc_prepare_action [data-testid="stButton"] button,
    [data-testid="stAppViewContainer"] .main
    .st-key-doc_prepare_action [data-testid="stBaseButton-primary"],
    [data-testid="stAppViewContainer"] .main
    .st-key-doc_prepare_action button[kind="primary"] {
        background: linear-gradient(90deg,#20bd70,#35d98a) !important;
        background-color: #20bd70 !important;
        color: #062414 !important;
        -webkit-text-fill-color: #062414 !important;
        border: 1px solid #55e394 !important;
        border-radius: 12px !important;
        opacity: 1 !important;
        filter: none !important;
        box-shadow: none !important;
        font-family: inherit !important;
        font-size: 16px !important;
        font-weight: 400 !important;
        line-height: 1.5 !important;
        min-height: 48px !important;
    }
    [data-testid="stAppViewContainer"] .main
    .st-key-doc_prepare_action [data-testid="stButton"] button *,
    [data-testid="stAppViewContainer"] .main
    .st-key-doc_prepare_action [data-testid="stBaseButton-primary"] * {
        color: #062414 !important;
        -webkit-text-fill-color: #062414 !important;
        opacity: 1 !important;
        visibility: visible !important;
        font-family: inherit !important;
        font-size: 16px !important;
        font-weight: 400 !important;
    }
    [data-testid="stAppViewContainer"] .main
    .st-key-doc_prepare_action [data-testid="stButton"] button:hover,
    [data-testid="stAppViewContainer"] .main
    .st-key-doc_prepare_action [data-testid="stBaseButton-primary"]:hover {
        background: #42e393 !important;
        background-color: #42e393 !important;
    }
    /* Robust fallback scoped to this document-upload panel. */
    [data-testid="stAppViewContainer"] .main
    .st-key-doc_upload_panel [data-testid="stButton"] button,
    [data-testid="stAppViewContainer"] .main
    .st-key-doc_upload_panel [data-testid="stButton"] button:hover,
    [data-testid="stAppViewContainer"] .main
    .st-key-doc_upload_panel [data-testid="stButton"] button:focus,
    [data-testid="stAppViewContainer"] .main
    .st-key-doc_upload_panel [data-testid="stButton"] button:active,
    [data-testid="stAppViewContainer"] .main
    .st-key-doc_upload_panel button[kind="primary"] {
        background: #24c875 !important;
        background-color: #24c875 !important;
        color: #082416 !important;
        -webkit-text-fill-color: #082416 !important;
        border: 1px solid #55e394 !important;
        border-radius: 12px !important;
        opacity: 1 !important;
        filter: none !important;
        box-shadow: none !important;
        font-family: inherit !important;
        font-size: 16px !important;
        font-weight: 400 !important;
        font-style: normal !important;
        line-height: 1.5 !important;
        letter-spacing: normal !important;
        min-height: 48px !important;
    }
    [data-testid="stAppViewContainer"] .main
    .st-key-doc_upload_panel [data-testid="stButton"] button *,
    [data-testid="stAppViewContainer"] .main
    .st-key-doc_upload_panel button[kind="primary"] * {
        color: #082416 !important;
        -webkit-text-fill-color: #082416 !important;
        opacity: 1 !important;
        visibility: visible !important;
        font-family: inherit !important;
        font-size: 16px !important;
        font-weight: 400 !important;
    }
    [data-testid="stAppViewContainer"] .main
    .st-key-doc_upload_panel [data-testid="stButton"] button:disabled,
    [data-testid="stAppViewContainer"] .main
    .st-key-doc_upload_panel button[kind="primary"]:disabled {
        background: #24c875 !important;
        background-color: #24c875 !important;
        color: #082416 !important;
        -webkit-text-fill-color: #082416 !important;
        opacity: 1 !important;
    }
    .doc-prompt-panel {
        width:100%;box-sizing:border-box;
        background:linear-gradient(145deg,#0d2117,#10291c);
        border:1px solid #28583a;border-radius:18px;padding:20px;
        overflow:hidden;
    }
    .doc-prompt-panel h3 {
        color:#f4fff7!important;font-size:20px;margin:0 0 6px;font-weight:750;
    }
    .doc-prompt-panel .doc-prompt-intro {
        color:#c5ddcd!important;font-size:14px;margin:0 0 16px;line-height:1.5;
    }
    .doc-prompt-grid {
        display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;
    }
    .doc-prompt-card {
        display:flex;align-items:center;gap:12px;min-width:0;
        background:#173b29;border:1px solid #356c49;border-radius:12px;
        padding:14px;box-sizing:border-box;
    }
    .doc-prompt-number {
        display:flex;align-items:center;justify-content:center;flex:0 0 38px;
        width:38px;height:38px;border-radius:10px;background:#205a38;
        color:#b5f5c8!important;font-size:13px;font-weight:800;
    }
    .doc-prompt-copy {min-width:0;overflow-wrap:anywhere;}
    .doc-prompt-copy strong {
        display:block;color:#ffffff!important;font-size:14px;line-height:1.4;
    }
    .doc-prompt-copy small {
        display:block;color:#c5ddcd!important;font-size:12px;line-height:1.4;margin-top:4px;
    }
    .doc-file-card {
        display:flex;align-items:center;gap:12px;background:#173b29;
        border:1px solid #356c49;border-radius:12px;padding:12px 14px;margin-top:12px;
    }
    .doc-file-icon {font-size:24px;}
    .doc-file-name {color:#ffffff!important;font-weight:700;overflow-wrap:anywhere;}
    .doc-file-size {color:#c5ddcd!important;font-size:12px;margin-top:3px;}
    @media(max-width:760px) {
        .doc-prompt-grid {grid-template-columns:minmax(0,1fr);}
    }

    /* FINAL FIX — chat upload dropzone only. */
    div.st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] {
        background: #10251a !important;
        background-color: #10251a !important;
        border: 1px dashed #55a875 !important;
        border-radius: 14px !important;
        min-height: 118px !important;
        color: #f4fff7 !important;
    }
    div.st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] > div,
    div.st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] section,
    div.st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] p,
    div.st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] span,
    div.st-key-doc_upload_panel [data-testid="stFileUploaderDropzoneInstructions"],
    div.st-key-doc_upload_panel [data-testid="stFileUploaderDropzoneInstructions"] * {
        background: transparent !important;
        color: #f4fff7 !important;
        -webkit-text-fill-color: #f4fff7 !important;
        opacity: 1 !important;
    }
    div.st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] button,
    div.st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] button:hover,
    div.st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] button:focus {
        background: #176b3c !important;
        background-color: #176b3c !important;
        color: #ffffff !important;
        -webkit-text-fill-color: #ffffff !important;
        border: 1px solid #45d889 !important;
        border-radius: 10px !important;
        opacity: 1 !important;
    }
    div.st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] button * {
        color: #ffffff !important;
        -webkit-text-fill-color: #ffffff !important;
    }
    </style>
    """, unsafe_allow_html=True)

    # Final upload-zone refinement: one compact drop area, no nested dashed boxes.
    st.markdown(
        """
        <style>
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel
        [data-testid="stFileUploader"] {
            background: transparent !important;
            border: 0 !important;
            box-shadow: none !important;
            padding: 0 !important;
            margin: 10px 0 4px !important;
        }
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel
        [data-testid="stFileUploaderDropzone"] {
            box-sizing: border-box !important;
            min-height: 112px !important;
            height: auto !important;
            padding: 20px 22px !important;
            display: flex !important;
            align-items: center !important;
            justify-content: flex-start !important;
            gap: 18px !important;
            background: linear-gradient(135deg, #f9fdf9 0%, #edf8f0 100%) !important;
            background-color: #f4fbf6 !important;
            border: 1.5px dashed #79bd91 !important;
            border-radius: 16px !important;
            box-shadow: inset 0 1px 3px rgba(28, 95, 52, .035) !important;
        }
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel
        [data-testid="stFileUploaderDropzone"] > div {
            background: transparent !important;
        }
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel
        [data-testid="stFileUploaderDropzoneInstructions"],
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel
        [data-testid="stFileUploaderDropzoneInstructions"] *,
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel
        [data-testid="stFileUploaderDropzone"] small {
            color: #365c43 !important;
            -webkit-text-fill-color: #365c43 !important;
            opacity: 1 !important;
            font-size: 13px !important;
        }
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel
        [data-testid="stFileUploaderDropzone"] button,
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel
        [data-testid="stFileUploaderDropzone"] button:hover,
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel
        [data-testid="stFileUploaderDropzone"] button:focus {
            background: #176b3c !important;
            background-color: #176b3c !important;
            color: #ffffff !important;
            -webkit-text-fill-color: #ffffff !important;
            border: 1px solid #176b3c !important;
            border-radius: 10px !important;
            min-height: 42px !important;
            padding: 0 17px !important;
            box-shadow: 0 3px 9px rgba(23, 107, 60, .15) !important;
            opacity: 1 !important;
        }
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel
        [data-testid="stFileUploaderDropzone"] button *,
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel
        [data-testid="stFileUploaderDropzone"] button p,
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel
        [data-testid="stFileUploaderDropzone"] button span {
            background: transparent !important;
            color: #ffffff !important;
            -webkit-text-fill-color: #ffffff !important;
            opacity: 1 !important;
            font-weight: 650 !important;
        }
        [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel
        [data-testid="stWidgetLabel"] p {
            color: #244b32 !important;
            -webkit-text-fill-color: #244b32 !important;
            font-weight: 650 !important;
            font-size: 13px !important;
        }
        @media (max-width: 700px) {
            [data-testid="stAppViewContainer"] .main .st-key-doc_upload_panel
            [data-testid="stFileUploaderDropzone"] {
                min-height: 100px !important;
                padding: 14px !important;
                flex-wrap: wrap !important;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    st.markdown(
        '<div class="doc-chat-title"><span class="doc-chat-icon">💬</span>'
        '<div><div class="doc-section-heading">Upload Your Document</div>'
        '<div class="doc-section-sub">Upload, process and translate your documents in multiple languages.</div></div></div>',
        unsafe_allow_html=True,
    )

    with st.container(key="doc_upload_panel"):
        st.markdown('<div class="doc-workspace-step">📄 1. Choose your document</div>', unsafe_allow_html=True)
        st.markdown('<div class="doc-workspace-help">PDF, DOCX, TXT, XLSX, PPTX or image files · Upload once, then ask questions about its content.</div>', unsafe_allow_html=True)
        uploaded = st.file_uploader(
            "Choose a file",
            type=["pdf", "docx", "txt", "xlsx", "pptx", "png", "jpg", "jpeg", "tif", "tiff", "bmp", "webp"],
            key="document_chat_uploader",
            help="Supported formats: PDF, DOCX, TXT, XLSX, PPTX, PNG, JPG, TIFF, BMP, and WEBP.",
        )

        _render_matching_document_uploader_style()

        signature = f"{uploaded.name}:{uploaded.size}" if uploaded else None
        if signature != st.session_state.get("document_chat_file_signature"):
            st.session_state["document_chat_file_signature"] = signature
            st.session_state.pop("document_chat_id", None)
            st.session_state.pop("document_chat_filename", None)
            st.session_state["document_chat_messages"] = []
            st.session_state.pop("document_chat_pending_question", None)

        if uploaded:
            st.markdown(
                f'<div class="doc-file-card"><div class="doc-file-icon">📄</div>'
                f'<div><div class="doc-file-name">{html.escape(uploaded.name)}</div>'
                f'<div class="doc-file-size">{uploaded.size / 1024:.1f} KB</div></div></div>',
                unsafe_allow_html=True,
            )

        st.markdown(
            '<div class="doc-workspace-step" style="margin-top:20px;">⚙️ 2. Prepare your document</div>'
            '<div class="doc-workspace-help">Upload and prepare your file to enable document-grounded questions.</div>',
            unsafe_allow_html=True,
        )

        session_id = st.session_state.get("session_id")
        if not session_id:
            st.error("Your chat session is not ready. Refresh the page and try again.")
            return

        document_id = st.session_state.get("document_chat_id")
        if uploaded and not document_id:
            with st.container(key="doc_prepare_action"):
                prepare_clicked = st.button(
                    "⬆  Upload and prepare document",
                    type="primary",
                    use_container_width=True,
                    key="prepare_document_chat",
                )
            if prepare_clicked:
                try:
                    uploaded.seek(0)
                    with st.spinner("Uploading and indexing your document..."):
                        response = APIClient.upload(
                            UPLOAD_ENDPOINT,
                            uploaded,
                            session_id,
                            st.session_state.get("language", "english"),
                        )
                    if not isinstance(response, dict):
                        raise RuntimeError("The upload API returned an invalid response.")

                    payload = response.get("data", response)
                    if isinstance(payload, dict) and isinstance(payload.get("data"), dict):
                        payload = payload["data"]
                    document_id = payload.get("document_id") if isinstance(payload, dict) else None

                    if response.get("success") is False or not document_id:
                        error = response.get("error") or response.get("detail")
                        if not error and isinstance(payload, dict):
                            error = payload.get("message")
                        st.error(f"Document upload failed: {error or 'The server did not return a document ID.'}")
                    else:
                        st.session_state["document_chat_id"] = str(document_id)
                        st.session_state["document_chat_filename"] = uploaded.name
                        st.session_state["document_chat_messages"] = []
                        st.success("Document uploaded and ready. You can now ask questions.")
                        st.rerun()
                except Exception as exc:
                    st.error(f"Document upload failed: {exc}")
        elif document_id:
            ready_filename = st.session_state.get(
                "document_chat_filename",
                uploaded.name if uploaded else "Document",
            )

            st.markdown(
                f"""
                <div style="
                    display:flex !important;
                    align-items:center !important;
                    gap:15px !important;
                    background:#e9f8ee !important;
                    border:1px solid #a5d6b3 !important;
                    border-left:5px solid #159957 !important;
                    border-radius:14px !important;
                    padding:17px 20px !important;
                    margin:14px 0 18px !important;
                    color:#14532d !important;
                    -webkit-text-fill-color:#14532d !important;
                ">
                    <div style="
                        width:42px !important;
                        height:42px !important;
                        min-width:42px !important;
                        display:flex !important;
                        align-items:center !important;
                        justify-content:center !important;
                        border-radius:50% !important;
                        background:#159957 !important;
                        color:#ffffff !important;
                        -webkit-text-fill-color:#ffffff !important;
                        font-size:23px !important;
                        font-weight:800 !important;
                    ">✓</div>
                    <div style="flex:1 !important; min-width:0 !important;">
                        <div style="
                            color:#14532d !important;
                            -webkit-text-fill-color:#14532d !important;
                            font-size:16px !important;
                            font-weight:800 !important;
                            margin-bottom:5px !important;
                        ">Document ready for chat</div>
                        <div style="
                            color:#166534 !important;
                            -webkit-text-fill-color:#166534 !important;
                            font-size:13px !important;
                            font-weight:700 !important;
                            overflow-wrap:anywhere !important;
                            margin-bottom:4px !important;
                        ">{html.escape(ready_filename)}</div>
                        <div style="
                            color:#42634d !important;
                            -webkit-text-fill-color:#42634d !important;
                            font-size:12px !important;
                            line-height:1.5 !important;
                        ">
                            Your document has been uploaded successfully.
                            You can now ask questions about its content.
                        </div>
                    </div>
                    <div style="
                        background:#c3ead0 !important;
                        color:#14532d !important;
                        -webkit-text-fill-color:#14532d !important;
                        border:1px solid #8acba1 !important;
                        padding:6px 11px !important;
                        border-radius:20px !important;
                        font-size:10px !important;
                        font-weight:850 !important;
                        white-space:nowrap !important;
                    ">READY</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            if st.button(
                "🗑️ Remove document and upload another",
                key="reset_document_chat",
                use_container_width=True,
            ):
                st.session_state.pop("document_chat_id", None)
                st.session_state.pop("document_chat_filename", None)
                st.session_state["document_chat_messages"] = []
                st.session_state["document_chat_file_signature"] = None
                st.rerun()

    quick_questions = [
        ("01", "Give me a summary of this document", "Get the main idea in a few clear points."),
        ("02", "What are the key points discussed?", "Find the most important ideas and takeaways."),
        ("03", "Explain this topic in simple words", "Make difficult concepts easier to understand."),
        ("04", "List important definitions from this document", "Collect useful terms and their meanings."),
        ("05", "Create practice questions from this content", "Turn your study material into revision practice."),
    ]
    cards_html = "\n".join(
        f'<div class="doc-prompt-card"><span class="doc-prompt-number">{number}</span>'
        f'<div class="doc-prompt-copy"><strong>{html.escape(title)}</strong>'
        f'<small>{html.escape(description)}</small></div></div>'
        for number, title, description in quick_questions
    )
    st.markdown(
        '<section class="doc-prompt-panel"><h3>💡 Try these example questions</h3>'
        '<p class="doc-prompt-intro">Upload your file, then use one of these ideas as your question.</p>'
        '<div class="doc-prompt-grid">' + cards_html + '</div></section>',
        unsafe_allow_html=True,
    )

    document_id = st.session_state.get("document_chat_id")
    if not document_id:
        _html(
            '<div class="doc-callout doc-first-use"><strong>🎓 Made for students</strong><br>'
            'Upload your lecture notes, textbook chapters or assignments above. '
            'Once processing finishes, you can ask questions and get document-grounded answers.</div>'
        )
        return

    if "document_chat_messages" not in st.session_state:
        st.session_state["document_chat_messages"] = []
    for message in st.session_state["document_chat_messages"]:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            if message.get("role") == "assistant":
                _render_document_sources(message.get("sources", []))

    question = st.chat_input("Ask a question about your document…", key="document_chat_input")
    pending = st.session_state.pop("document_chat_pending_question", None)
    question = question or pending
    if question:
        st.session_state["document_chat_messages"].append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)
        with st.chat_message("assistant"):
            with st.spinner("Searching your document and preparing an answer..."):
                try:
                    result = APIClient.chat_with_document(
                        document_id=document_id,
                        question=question,
                        session_id=st.session_state.get("session_id"),
                        language=st.session_state.get("language", "english"),
                    )
                    if not isinstance(result, dict):
                        raise RuntimeError("The chat API returned an invalid response.")
                    payload = result.get("data", result)
                    if isinstance(payload, dict) and isinstance(payload.get("data"), dict):
                        payload = payload["data"]
                    answer = (
                        (payload.get("answer") or payload.get("response"))
                        if isinstance(payload, dict) else None
                    ) or result.get("detail") or "I couldn't generate an answer from this document."
                    failed = result.get("success") is False or (
                        isinstance(payload, dict) and payload.get("success") is False
                    )
                    sources = payload.get("sources", []) if isinstance(payload, dict) else []
                    if not isinstance(sources, list):
                        sources = []
                    if failed:
                        st.error(str(result.get("error") or answer))
                    else:
                        st.markdown(str(answer))
                        _render_document_sources(sources)
                    st.session_state["document_chat_messages"].append(
                        {"role": "assistant", "content": str(answer), "sources": sources}
                    )
                except Exception as exc:
                    error_message = f"Document chat failed: {exc}"
                    st.error(error_message)
                    st.session_state["document_chat_messages"].append(
                        {"role": "assistant", "content": error_message}
                    )

def show_upload() -> None:
    'Student-friendly document workspace; translation and knowledge upload stay separate.'
    _render_document_styles()
    language = st.session_state.get("language", "english")
    language_name = str(language).replace("_", " ").title()
    st.markdown(f'''<div class="doc-page">
      <section class="doc-hero doc-hero-wide doc-hero-redesign docs-reference-hero">
        <div class="doc-hero-copy">
          <div class="docs-reference-eyebrow">▣ &nbsp; DOCUMENTS STUDIO</div>
          <h1>Document Intelligence <span class="doc-hero-accent">Studio</span></h1>
          <p>Upload, read, translate and learn from your documents in multiple languages.</p>
          <div class="doc-pills docs-reference-pills">
            <span class="doc-pill">▰ &nbsp; Multi-format Support</span>
            <span class="doc-pill">文 &nbsp; Translation</span>
            <span class="doc-pill">☏ &nbsp; RAG Q&amp;A</span>
            <span class="doc-pill">↓ &nbsp; Download</span>
          </div>
        </div>
        <div class="docs-reference-art" aria-hidden="true">
          <div class="docs-art-orbit docs-art-orbit-a"></div>
          <div class="docs-art-orbit docs-art-orbit-b"></div>
          <div class="docs-art-platform"></div>
          <div class="docs-art-folder">文</div>
          <div class="docs-art-paper"><i></i><i></i><i></i></div>
          <span class="docs-art-file docs-art-pdf">PDF</span>
          <span class="docs-art-file docs-art-doc">DOC</span>
          <span class="docs-art-spark">✦</span>
        </div>
      </section>
    </div>''', unsafe_allow_html=True)



    # New visual design, scoped to this page only.
    st.markdown("""
    <style>
    [data-testid="stAppViewContainer"]:has(.doc-page) {
      background:
        radial-gradient(ellipse at 8% 0%, rgba(16,185,129,.13), transparent 34%),
        linear-gradient(145deg,#f3f8f4 0%,#edf5ef 55%,#f7faf7 100%) !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .main,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stMain"] {
      background:transparent !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stMainBlockContainer"] {
      max-width:1440px !important; padding-top:2rem !important; padding-bottom:3rem !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-hero-redesign {
      background:linear-gradient(115deg,#ffffff 0%,#f0faf3 58%,#e2f6e9 100%) !important;
      border:1px solid #cce5d3 !important; border-radius:26px !important;
      box-shadow:0 18px 45px rgba(24,74,43,.09) !important;
      padding:38px !important; margin-bottom:26px !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-hero-redesign h1,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-hero-redesign strong {
      color:#142b1d !important; -webkit-text-fill-color:#142b1d !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-hero-redesign p {
      color:#52665a !important; -webkit-text-fill-color:#52665a !important;
      max-width:680px !important; font-size:16px !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-hero-accent,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-eyebrow {
      color:#16834b !important; -webkit-text-fill-color:#16834b !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-pill {
      color:#245239 !important; -webkit-text-fill-color:#245239 !important;
      background:#e7f5eb !important; border:1px solid #cce5d3 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-highlight {
      background:#ffffff !important; border:1px solid #d5e8da !important;
      box-shadow:0 5px 16px rgba(24,74,43,.05) !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-highlight strong {
      color:#173b26 !important; -webkit-text-fill-color:#173b26 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-highlight small {
      color:#63776a !important; -webkit-text-fill-color:#63776a !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stTabs"] button[role="tab"] {
      background:#ffffff !important; border:1px solid #d7e8dc !important;
      border-radius:13px 13px 0 0 !important; padding:12px 18px !important; min-height:48px !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stTabs"] button[role="tab"],
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stTabs"] button[role="tab"] * {
      color:#254a33 !important; -webkit-text-fill-color:#254a33 !important;
      opacity:1 !important; font-weight:700 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stTabs"] button[aria-selected="true"] {
      background:#e3f5e9 !important; border-color:#9ed5b0 !important;
      box-shadow:inset 0 -3px 0 #159957 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploader"] {
      background:#f5fbf6 !important; border:1.5px dashed #82bd95 !important;
      border-radius:17px !important; padding:14px !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploader"] section,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploader"] section > div {
      background:transparent !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploader"] *,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploader"] small {
      color:#254a33 !important; -webkit-text-fill-color:#254a33 !important; opacity:1 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploader"] button {
      background:#176b3c !important; color:#ffffff !important;
      -webkit-text-fill-color:#ffffff !important; border:1px solid #176b3c !important;
      border-radius:10px !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploader"] button * {
      color:#ffffff !important; -webkit-text-fill-color:#ffffff !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-baseweb="select"] > div,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-baseweb="input"] > div,
    [data-testid="stAppViewContainer"]:has(.doc-page) input,
    [data-testid="stAppViewContainer"]:has(.doc-page) textarea {
      background:#ffffff !important; color:#173b26 !important;
      -webkit-text-fill-color:#173b26 !important; border-color:#cbded0 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) label,
    [data-testid="stAppViewContainer"]:has(.doc-page) label *,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stWidgetLabel"] *,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stMarkdownContainer"] p {
      color:#203d2a !important; -webkit-text-fill-color:#203d2a !important; opacity:1 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-panel,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-file-card,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-benefit {
      background:#ffffff !important; border-color:#d6e7da !important;
      box-shadow:0 6px 20px rgba(24,74,43,.045) !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-section-heading,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-file-name,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-benefit strong {
      color:#173b26 !important; -webkit-text-fill-color:#173b26 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-section-sub,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-muted,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-file-size,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-benefit p {
      color:#5b7062 !important; -webkit-text-fill-color:#5b7062 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .stButton button[kind="primary"],
    [data-testid="stAppViewContainer"]:has(.doc-page) .stDownloadButton button {
      background:linear-gradient(90deg,#16834b,#20ad65) !important;
      color:#ffffff !important; -webkit-text-fill-color:#ffffff !important;
      border:1px solid #16834b !important; border-radius:12px !important;
      font-weight:750 !important; min-height:46px !important; opacity:1 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .stButton button[kind="primary"] *,
    [data-testid="stAppViewContainer"]:has(.doc-page) .stDownloadButton button * {
      color:#ffffff !important; -webkit-text-fill-color:#ffffff !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-footer {
      color:#617568 !important; border-color:#d4e5d8 !important;
    }
    @media(max-width:850px) {
      [data-testid="stAppViewContainer"]:has(.doc-page) .doc-hero-redesign {padding:24px 20px !important;}
    }
    </style>
    """, unsafe_allow_html=True)

    chat_tab, knowledge_tab = st.tabs([
        "📄  Upload Document", "📚  Knowledge Base"
    ])
    with chat_tab:
        _render_document_chat()
        _html('''
          <div class="doc-benefit-grid">
            <div class="doc-benefit"><span class="benefit-icon purple">▤</span><div><strong>Works with study material</strong><p>Lecture notes, textbooks, assignments and more</p></div></div>
            <div class="doc-benefit"><span class="benefit-icon green">◷</span><div><strong>Ask multiple questions</strong><p>Get detailed answers from your document</p></div></div>
            <div class="doc-benefit"><span class="benefit-icon blue">▥</span><div><strong>Understand better</strong><p>Summaries, explanations and key insights</p></div></div>
            <div class="doc-benefit"><span class="benefit-icon pink">🎓</span><div><strong>Designed for students</strong><p>Turn your notes into a personal study assistant</p></div></div>
          </div>
        ''')
    with knowledge_tab:
        _render_knowledge_upload(language, language_name)
    st.markdown(
        '<div class="doc-footer">🌿 Tribal AI · Preserving knowledge · Connecting cultures · PDF · DOCX · TXT</div>',
        unsafe_allow_html=True,
    )


    # Contrast correction layer: appended last so it overrides legacy CSS.
    # It is scoped to this document workspace and does not alter its background.
    st.markdown("""
    <style>
    /* Chat upload: pale dropzone, strong green action, dark readable helper text. */
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzone"],
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzone"] > div,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzone"] section {
      background:#f4faf6 !important;
      background-color:#f4faf6 !important;
      border-color:#8fbea0 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzoneInstructions"],
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzoneInstructions"] *,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzone"] small,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzone"] p,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzone"] span {
      color:#244b32 !important;
      -webkit-text-fill-color:#244b32 !important;
      opacity:1 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzone"] button,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzone"] button:hover,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzone"] button:focus,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzone"] button:active {
      background:#176b3c !important;
      background-color:#176b3c !important;
      color:#ffffff !important;
      -webkit-text-fill-color:#ffffff !important;
      border:1px solid #176b3c !important;
      opacity:1 !important;
      box-shadow:none !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzone"] button *,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzone"] button p,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzone"] button span {
      color:#ffffff !important;
      -webkit-text-fill-color:#ffffff !important;
      opacity:1 !important;
    }

    /* Example prompts: brighten supporting copy while retaining the dark-green cards. */
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-prompt-intro,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-prompt-card small {
      color:#d6e8dc !important;
      -webkit-text-fill-color:#d6e8dc !important;
      opacity:1 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-prompt-card strong,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-prompt-card .doc-prompt-number {
      color:#ffffff !important;
      -webkit-text-fill-color:#ffffff !important;
      opacity:1 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-first-use,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-first-use *,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-footer {
      color:#244b32 !important;
      -webkit-text-fill-color:#244b32 !important;
      opacity:1 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-first-use {
      background:#e5f4e9 !important;
      border:1px solid #a9d5b6 !important;
    }

    /* Translation panel: keep the existing forest background, but use a
       consistent light upload surface and high-contrast white labels. */
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_translation_panel {
      background:linear-gradient(145deg,#0d2117,#10291c) !important;
      border:1px solid #28583a !important;
      border-radius:18px !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_translation_panel .doc-translate-panel-title,
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_translation_panel .doc-translate-help,
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_translation_panel label,
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_translation_panel label *,
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_translation_panel [data-testid="stWidgetLabel"],
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_translation_panel [data-testid="stWidgetLabel"] * {
      color:#f4fff7 !important;
      -webkit-text-fill-color:#f4fff7 !important;
      opacity:1 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_translation_panel [data-testid="stFileUploader"],
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_translation_panel [data-testid="stFileUploaderDropzone"],
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_translation_panel [data-testid="stFileUploaderDropzone"] > div,
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_translation_panel [data-testid="stFileUploaderDropzone"] section {
      background:#f4faf6 !important;
      background-color:#f4faf6 !important;
      border-color:#8fbea0 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_translation_panel [data-testid="stFileUploaderDropzoneInstructions"],
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_translation_panel [data-testid="stFileUploaderDropzoneInstructions"] *,
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_translation_panel [data-testid="stFileUploaderDropzone"] p,
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_translation_panel [data-testid="stFileUploaderDropzone"] span,
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_translation_panel [data-testid="stFileUploaderDropzone"] small {
      color:#244b32 !important;
      -webkit-text-fill-color:#244b32 !important;
      opacity:1 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_translation_panel [data-testid="stFileUploaderDropzone"] button,
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_translation_panel [data-testid="stFileUploaderDropzone"] button * {
      background:#176b3c !important;
      color:#ffffff !important;
      -webkit-text-fill-color:#ffffff !important;
      opacity:1 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_translation_panel [data-baseweb="select"] > div {
      background:#ffffff !important;
      border:1px solid #b8d4c1 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_translation_panel [data-baseweb="select"] input,
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_translation_panel [data-baseweb="select"] span,
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_translation_panel [data-baseweb="select"] svg {
      color:#173b25 !important;
      fill:#173b25 !important;
      -webkit-text-fill-color:#173b25 !important;
      opacity:1 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_translation_panel .st-key-translate_complete_document button,
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_translation_panel .st-key-translate_complete_document button * {
      background:linear-gradient(90deg,#16834b,#20ad65) !important;
      color:#ffffff !important;
      -webkit-text-fill-color:#ffffff !important;
      border-color:#16834b !important;
      opacity:1 !important;
    }
    /* Make all primary buttons readable in enabled and disabled states. */
    [data-testid="stAppViewContainer"]:has(.doc-page) button[kind="primary"],
    [data-testid="stAppViewContainer"]:has(.doc-page) button[kind="primary"]:disabled,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stBaseButton-primary"],
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stBaseButton-primary"] * {
      color:#ffffff !important;
      -webkit-text-fill-color:#ffffff !important;
      opacity:1 !important;
    }

    /* Document chat: preserve the existing message bubbles and avatars.
       Force readable light text inside every Streamlit chat message because
       the app's global theme was overriding the earlier user-only selector. */
    [data-testid="stAppViewContainer"]:has(.doc-page)
    [data-testid="stChatMessage"] [data-testid="stMarkdownContainer"],
    [data-testid="stAppViewContainer"]:has(.doc-page)
    [data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] *,
    [data-testid="stAppViewContainer"]:has(.doc-page)
    [data-testid="stChatMessage"] [data-testid="stChatMessageContent"],
    [data-testid="stAppViewContainer"]:has(.doc-page)
    [data-testid="stChatMessage"] [data-testid="stChatMessageContent"] * {
      color: #F4FFF7 !important;
      -webkit-text-fill-color: #F4FFF7 !important;
      opacity: 1 !important;
    }

    /* Document page only: improve sidebar text contrast without changing
       sidebar backgrounds, borders, spacing, buttons, or navigation behavior. */
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stSidebar"] p,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stSidebar"] span,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stSidebar"] label,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stSidebar"] a,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stSidebar"] button,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stSidebar"] button *,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stSidebar"] [data-testid="stMarkdownContainer"],
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] *,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stSidebar"] [data-testid="stWidgetLabel"],
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stSidebar"] [data-testid="stWidgetLabel"] * {
      color: #EAF4ED !important;
      -webkit-text-fill-color: #EAF4ED !important;
      opacity: 1 !important;
    }

    /* Final uploader override: match the all-green Upload control in Translate. */
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzone"] button,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzone"] button *,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzone"] button p,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzone"] button span {
      background: #176b3c !important;
      background-color: #176b3c !important;
      color: #ffffff !important;
      -webkit-text-fill-color: #ffffff !important;
      border-color: #176b3c !important;
      opacity: 1 !important;
      text-shadow: none !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzone"] small,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzone"] small *,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzoneInstructions"],
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzoneInstructions"] * {
      background: transparent !important;
      background-color: transparent !important;
      color: #365c43 !important;
      -webkit-text-fill-color: #365c43 !important;
      opacity: 1 !important;
      text-shadow: none !important;
    }
    </style>
    """, unsafe_allow_html=True)

    # Final reference-inspired design layer. All existing upload, chat, translation,
    # knowledge-base, API and download handlers above remain unchanged.
    st.markdown("""
    <style>
    [data-testid="stAppViewContainer"]:has(.doc-page) {
      background:#ffffff !important;
      background-color:#ffffff !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stHeader"],
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stToolbar"],
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stDecoration"] {
      background:#ffffff !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stMainBlockContainer"] {
      max-width:1500px !important;
      padding:1rem 2rem 3rem !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .docs-reference-hero {
      display:grid !important;
      grid-template-columns:minmax(0,1.2fr) minmax(260px,.8fr) !important;
      align-items:center !important;
      min-height:245px !important;
      gap:22px !important;
      overflow:hidden !important;
      padding:25px 34px !important;
      margin:0 0 22px !important;
      border:1px solid #d5eddb !important;
      border-radius:25px !important;
      background:
        radial-gradient(ellipse at 80% 45%,rgba(64,225,112,.17),transparent 28%),
        radial-gradient(ellipse at 98% 0%,rgba(180,245,197,.55),transparent 34%),
        linear-gradient(115deg,#f5fff7 0%,#fff 54%,#effcf3 100%) !important;
      box-shadow:0 6px 0 #e4f3e8,0 18px 38px rgba(18,115,55,.08) !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .docs-reference-eyebrow {
      display:inline-flex;align-items:center;gap:8px;
      padding:8px 15px;border:1px solid #d3edda;border-radius:99px;
      background:linear-gradient(145deg,#fff,#effbf2);
      box-shadow:0 3px 0 #e2f2e6,0 7px 13px #16834a10;
      color:#138342 !important;font-size:11px;font-weight:900;letter-spacing:1.2px;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .docs-reference-hero h1 {
      color:#102f1e !important;font-size:clamp(31px,3vw,45px) !important;
      line-height:1.08 !important;font-weight:900 !important;letter-spacing:-1.2px !important;
      margin:15px 0 10px !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .docs-reference-hero h1 span {
      color:#159447 !important;-webkit-text-fill-color:#159447 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .docs-reference-hero p {
      color:#496653 !important;-webkit-text-fill-color:#496653 !important;
      font-size:15px !important;line-height:1.6 !important;max-width:700px !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .docs-reference-pills {
      display:flex;flex-wrap:wrap;gap:9px;margin-top:17px;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .docs-reference-pills .doc-pill {
      padding:8px 13px !important;border:1px solid #d3edda !important;
      border-radius:99px !important;background:linear-gradient(145deg,#fff,#effbf2) !important;
      box-shadow:0 3px 0 #e2f2e6,0 7px 13px #16834a10 !important;
      color:#1d5833 !important;font-size:11px !important;font-weight:800 !important;
    }
    .docs-reference-art {
      position:relative;display:grid;place-items:center;height:205px;min-width:250px;
      perspective:900px;isolation:isolate;
    }
    .docs-art-platform {
      position:absolute;bottom:12px;width:215px;height:25px;border-radius:50%;
      background:linear-gradient(180deg,#fff,#bfe9cb);border:1px solid #b7e6c4;
      box-shadow:0 8px 0 #e1f3e6,0 13px 20px #15944725;
    }
    .docs-art-folder {
      position:relative;z-index:2;width:150px;height:108px;border-radius:18px 18px 23px 23px;
      display:grid;place-items:center;font-size:57px;color:#eaffef;
      background:linear-gradient(145deg,#70f18c 0%,#1fc65a 45%,#07843c 100%);
      border:2px solid #9af4ae;
      box-shadow:inset 8px 8px 13px #ffffff80,inset -12px -13px 18px #00682c50,
      0 12px 0 #b9e8c6,0 23px 28px #087c3b30;
      transform:rotateY(-13deg) rotateX(7deg);animation:docsRefFloat 4s ease-in-out infinite;
    }
    .docs-art-folder:before {
      content:"";position:absolute;top:-17px;left:13px;width:68px;height:23px;
      border-radius:10px 10px 0 0;background:linear-gradient(180deg,#78ef91,#27c85d);
    }
    .docs-art-paper {
      position:absolute;z-index:3;top:8px;right:20%;width:78px;height:103px;
      border-radius:10px;background:linear-gradient(145deg,#fff,#eaf8ee);
      border:1px solid #cce8d3;box-shadow:0 8px 17px #075b2a25;
      transform:rotate(8deg);animation:docsRefPaper 5s ease-in-out infinite;
    }
    .docs-art-paper i {
      position:absolute;left:15px;right:13px;height:7px;border-radius:8px;background:#a8dcb6;
    }
    .docs-art-paper i:nth-child(1){top:30px}
    .docs-art-paper i:nth-child(2){top:47px}
    .docs-art-paper i:nth-child(3){top:64px}
    .docs-art-orbit {
      position:absolute;width:250px;height:80px;border:2px solid #4ddc8170;
      border-radius:50%;transform:rotate(-17deg);animation:docsRefOrbit 12s linear infinite;
    }
    .docs-art-orbit-b {width:225px;height:95px;transform:rotate(24deg);border-color:#a2e9b580;animation-duration:16s;animation-direction:reverse}
    .docs-art-file {
      position:absolute;z-index:4;padding:5px 8px;border-radius:7px;background:#fff;
      font-size:10px;font-weight:950;box-shadow:0 5px 12px #075b2a20;
    }
    .docs-art-pdf {top:12px;left:12%;color:#e33b3b;border:1px solid #ffd2d2;transform:rotate(12deg)}
    .docs-art-doc {right:7%;bottom:48px;color:#315de0;border:1px solid #d4ddff;transform:rotate(10deg)}
    .docs-art-spark {position:absolute;right:11%;top:15px;color:#22c55e;font-size:26px;text-shadow:0 0 15px #6ef29a}
    @keyframes docsRefFloat {0%,100%{transform:translateY(0) rotateY(-13deg) rotateX(7deg)}50%{transform:translateY(-9px) rotateY(8deg) rotateX(2deg)}}
    @keyframes docsRefPaper {0%,100%{transform:translateY(0) rotate(8deg)}50%{transform:translateY(-8px) rotate(3deg)}}
    @keyframes docsRefOrbit {from{rotate:0deg}to{rotate:360deg}}

    /* Match the reference's pale green uploader while keeping the real uploader widget. */
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_upload_panel,
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_examples_container {
      background:linear-gradient(145deg,#f3fff6,#ffffff) !important;
      border:1px solid #ccebd5 !important;border-radius:20px !important;
      box-shadow:0 7px 0 #e5f3e9,0 14px 25px rgba(20,110,55,.07) !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_upload_panel {
      padding:18px !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_upload_panel [data-testid="stFileUploader"],
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] {
      background:
        radial-gradient(ellipse at 10% 80%,rgba(119,238,151,.18),transparent 28%),
        radial-gradient(ellipse at 94% 12%,rgba(171,246,189,.32),transparent 30%),
        linear-gradient(110deg,#f0fff4,#fff 52%,#effcf2) !important;
      border:1.5px dashed #35c86b !important;border-radius:19px !important;
      min-height:155px !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_upload_panel [data-testid="stFileUploaderDropzoneInstructions"],
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_upload_panel [data-testid="stFileUploaderDropzoneInstructions"] *,
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] small {
      color:#315b40 !important;-webkit-text-fill-color:#315b40 !important;opacity:1 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] button {
      background:linear-gradient(110deg,#18b653,#08763a) !important;
      color:#fff !important;-webkit-text-fill-color:#fff !important;
      border:1px solid #55df7b !important;border-radius:999px !important;
      box-shadow:0 5px 0 #cdebd5,0 10px 20px #15944735 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] button * {
      color:#fff !important;-webkit-text-fill-color:#fff !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-section-heading,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-examples-heading {
      color:#173d28 !important;-webkit-text-fill-color:#173d28 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-section-sub,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-muted {
      color:#607568 !important;-webkit-text-fill-color:#607568 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-benefit {
      background:linear-gradient(145deg,#fff,#f4fcf6) !important;
      border:1px solid #d3ecda !important;border-radius:17px !important;
      box-shadow:0 5px 0 #e3f2e7,0 12px 22px #16834a10 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-benefit strong {color:#173d28 !important}
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-benefit p {color:#607568 !important}
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-footer {
      color:#617568 !important;border-color:#d4e5d8 !important;
    }
    @media(max-width:850px) {
      [data-testid="stAppViewContainer"]:has(.doc-page) .docs-reference-hero {grid-template-columns:1fr !important;padding:23px !important}
      .docs-reference-art {height:155px;min-width:0}
    }
    @media(max-width:600px) {
      [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stMainBlockContainer"] {padding:1rem .8rem 2rem !important}
      [data-testid="stAppViewContainer"]:has(.doc-page) .docs-reference-hero h1 {font-size:30px !important}
    }
    @media(prefers-reduced-motion:reduce) {
      .docs-art-folder,.docs-art-paper,.docs-art-orbit {animation:none !important}
    }
    </style>
    """, unsafe_allow_html=True)



    # Final design override: bright white/mint Documents Studio, matching the
    # supplied reference. All existing Streamlit upload and processing widgets
    # remain native and functional.
    st.markdown("""
    <style>
    [data-testid="stAppViewContainer"]:has(.doc-page),
    [data-testid="stAppViewContainer"]:has(.doc-page) .main,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stMain"],
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stMainBlockContainer"] {
      background:#ffffff !important;
      color:#173b26 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stMainBlockContainer"] {
      max-width:1500px !important;
      padding:1.5rem 2rem 3rem !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-hero-redesign {
      background:linear-gradient(112deg,#ffffff 0%,#f5fff7 58%,#e5f8eb 100%) !important;
      border:1px solid #ccebd5 !important;
      border-radius:24px !important;
      box-shadow:0 12px 30px rgba(22,120,62,.09) !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-hero-redesign h1,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-hero-redesign h1 *,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-section-heading,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-workspace-step {
      color:#123b23 !important;
      -webkit-text-fill-color:#123b23 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-hero-redesign p,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-section-sub,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-workspace-help,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-muted {
      color:#526b5b !important;
      -webkit-text-fill-color:#526b5b !important;
      opacity:1 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_upload_panel,
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_examples_container {
      background:linear-gradient(145deg,#ffffff,#f5fff7) !important;
      border:1px solid #cfe9d6 !important;
      border-radius:20px !important;
      padding:20px !important;
      box-shadow:0 5px 0 #e6f4e9,0 14px 28px rgba(20,110,55,.07) !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_upload_panel [data-testid="stFileUploader"],
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] {
      background:
        radial-gradient(ellipse at 8% 85%,rgba(112,235,146,.18),transparent 30%),
        radial-gradient(ellipse at 95% 10%,rgba(164,245,183,.28),transparent 31%),
        linear-gradient(110deg,#f1fff5,#ffffff 52%,#effcf2) !important;
      border:1.5px dashed #32bf65 !important;
      border-radius:18px !important;
      min-height:160px !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_upload_panel [data-testid="stFileUploaderDropzoneInstructions"],
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_upload_panel [data-testid="stFileUploaderDropzoneInstructions"] *,
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] small {
      color:#315b40 !important;
      -webkit-text-fill-color:#315b40 !important;
      opacity:1 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] button {
      background:linear-gradient(110deg,#18b653,#08763a) !important;
      color:#ffffff !important;
      -webkit-text-fill-color:#ffffff !important;
      border:1px solid #55df7b !important;
      border-radius:999px !important;
      box-shadow:0 4px 0 #cdebd5,0 9px 18px rgba(21,148,71,.2) !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_upload_panel [data-testid="stFileUploaderDropzone"] button * {
      color:#ffffff !important;-webkit-text-fill-color:#ffffff !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stTabs"] [role="tablist"] {
      gap:10px !important;
      border-bottom:1px solid #d7eadc !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stTabs"] button[role="tab"] {
      background:#ffffff !important;
      border:1px solid #d7eadc !important;
      border-radius:13px 13px 0 0 !important;
      min-height:48px !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stTabs"] button[role="tab"],
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stTabs"] button[role="tab"] * {
      color:#234b32 !important;
      -webkit-text-fill-color:#234b32 !important;
      opacity:1 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stTabs"] button[aria-selected="true"] {
      background:#e7f8ec !important;
      border-color:#9bd6ad !important;
      box-shadow:inset 0 -3px 0 #159957 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stTabs"] button[aria-selected="true"],
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stTabs"] button[aria-selected="true"] * {
      color:#123b23 !important;-webkit-text-fill-color:#123b23 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-file-card,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-benefit {
      background:linear-gradient(145deg,#ffffff,#f5fff7) !important;
      border:1px solid #d2ead9 !important;
      box-shadow:0 5px 0 #e7f4ea,0 10px 20px rgba(20,110,55,.06) !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-file-name,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-benefit strong {
      color:#173d28 !important;-webkit-text-fill-color:#173d28 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-file-size,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-benefit p {
      color:#607568 !important;-webkit-text-fill-color:#607568 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .stButton button[kind="primary"],
    [data-testid="stAppViewContainer"]:has(.doc-page) .stDownloadButton button {
      background:linear-gradient(100deg,#18b653,#08763a) !important;
      color:#ffffff !important;-webkit-text-fill-color:#ffffff !important;
      border:1px solid #159957 !important;border-radius:12px !important;
      box-shadow:0 4px 0 #d5efdc,0 8px 16px rgba(21,148,71,.15) !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .stButton button[kind="primary"] *,
    [data-testid="stAppViewContainer"]:has(.doc-page) .stDownloadButton button * {
      color:#ffffff !important;-webkit-text-fill-color:#ffffff !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-baseweb="select"] > div,
    [data-testid="stAppViewContainer"]:has(.doc-page) input,
    [data-testid="stAppViewContainer"]:has(.doc-page) textarea {
      background:#ffffff !important;
      color:#173b26 !important;-webkit-text-fill-color:#173b26 !important;
      border-color:#cbded0 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-footer {
      color:#617568 !important;border-color:#d4e5d8 !important;
    }
    @keyframes docUploadFloat {
      0%,100% { transform:translateY(0); }
      50% { transform:translateY(-5px); }
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .docs-art-folder,
    [data-testid="stAppViewContainer"]:has(.doc-page) .docs-art-paper {
      animation:docUploadFloat 4.5s ease-in-out infinite !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .docs-art-orbit {
      animation:docsRefOrbit 13s linear infinite !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-benefit {
      transition:transform .22s ease,box-shadow .22s ease !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-benefit:hover {
      transform:translateY(-5px) !important;
      box-shadow:0 8px 0 #e2f3e7,0 17px 26px rgba(20,110,55,.12) !important;
    }
    @media(prefers-reduced-motion:reduce) {
      [data-testid="stAppViewContainer"]:has(.doc-page) * {animation:none !important;transition:none !important;}
    }
    </style>
    """, unsafe_allow_html=True)

    # Final, single-source readability layer. This is intentionally emitted
    # after all legacy page styles so old dark-theme rules cannot hide text.
    st.markdown("""
    <style>
    [data-testid="stAppViewContainer"]:has(.doc-page) {
        background: #ffffff !important;
        background-image: radial-gradient(circle at 92% 4%, #eaf8ee 0, transparent 27%) !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stMain"],
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stMainBlockContainer"],
    [data-testid="stAppViewContainer"]:has(.doc-page) .main {
        background: transparent !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stMainBlockContainer"] {
        max-width: 1440px !important;
        padding-top: 1.5rem !important;
        padding-bottom: 3rem !important;
    }

    /* Main headings and body copy */
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-hero,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-hero-redesign {
        background: linear-gradient(120deg, #ffffff 0%, #f1fbf4 100%) !important;
        border: 1px solid #cfe7d5 !important;
        box-shadow: 0 12px 32px rgba(23, 91, 48, .08) !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-hero h1,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-section-heading,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-workspace-step,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-translate-panel-title,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-examples-heading {
        color: #123b24 !important;
        -webkit-text-fill-color: #123b24 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-hero p,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-section-sub,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-muted,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-translate-help,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-workspace-help,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-file-size {
        color: #52685a !important;
        -webkit-text-fill-color: #52685a !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-eyebrow,
    [data-testid="stAppViewContainer"]:has(.doc-page) .docs-reference-eyebrow {
        color: #08783d !important;
        -webkit-text-fill-color: #08783d !important;
    }

    /* All work panels use a clean white surface */
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_upload_panel,
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_knowledge_panel,
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_translation_panel,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-panel,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-examples-heading,
    [data-testid="stAppViewContainer"]:has(.doc-page) .st-key-doc_examples_container {
        background: #ffffff !important;
        background-image: none !important;
        border: 1px solid #d5e8da !important;
        border-radius: 17px !important;
        color: #173b26 !important;
        box-shadow: 0 7px 22px rgba(24, 74, 43, .06) !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-callout,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-first-use {
        background: #effaf2 !important;
        border: 1px solid #c9e7d1 !important;
        color: #244b32 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-callout *,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-first-use * {
        color: #244b32 !important;
        -webkit-text-fill-color: #244b32 !important;
    }

    /* Uploader: pale green surface with readable instructions and button */
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploader"],
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzone"] {
        background: #f4fbf6 !important;
        background-color: #f4fbf6 !important;
        border: 1px dashed #79b88e !important;
        border-radius: 14px !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploader"] *,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzoneInstructions"],
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzoneInstructions"] *,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploader"] small {
        color: #244b32 !important;
        -webkit-text-fill-color: #244b32 !important;
        opacity: 1 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzone"] button,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stFileUploaderDropzone"] button * {
        background: #168447 !important;
        color: #ffffff !important;
        -webkit-text-fill-color: #ffffff !important;
        border-color: #168447 !important;
        opacity: 1 !important;
    }

    /* Tabs */
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stTabs"] [role="tablist"] {
        gap: 9px !important;
        border-bottom: 1px solid #d7e8dc !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stTabs"] button[role="tab"] {
        background: #ffffff !important;
        border: 1px solid #d7e8dc !important;
        border-radius: 12px 12px 0 0 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stTabs"] button[role="tab"],
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stTabs"] button[role="tab"] * {
        color: #234b32 !important;
        -webkit-text-fill-color: #234b32 !important;
        opacity: 1 !important;
        font-weight: 700 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-testid="stTabs"] button[aria-selected="true"] {
        background: #e8f8ed !important;
        border-color: #9bd5ad !important;
        box-shadow: inset 0 -3px 0 #159957 !important;
    }

    /* Select boxes and text inputs: white surface, dark text */
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-baseweb="select"] > div,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-baseweb="input"] > div,
    [data-testid="stAppViewContainer"]:has(.doc-page) input,
    [data-testid="stAppViewContainer"]:has(.doc-page) textarea {
        background: #ffffff !important;
        background-color: #ffffff !important;
        color: #173b26 !important;
        -webkit-text-fill-color: #173b26 !important;
        border-color: #bfd8c6 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-baseweb="select"] span,
    [data-testid="stAppViewContainer"]:has(.doc-page) [data-baseweb="select"] svg {
        color: #173b26 !important;
        fill: #173b26 !important;
        -webkit-text-fill-color: #173b26 !important;
    }
    [data-baseweb="popover"] [role="listbox"],
    [data-baseweb="popover"] [role="option"],
    [data-baseweb="popover"] [role="option"] * {
        background: #ffffff !important;
        color: #173b26 !important;
        -webkit-text-fill-color: #173b26 !important;
    }

    /* Labels, markdown and captions */
    [data-testid="stAppViewContainer"]:has(.doc-page) .main label,
    [data-testid="stAppViewContainer"]:has(.doc-page) .main label *,
    [data-testid="stAppViewContainer"]:has(.doc-page) .main [data-testid="stWidgetLabel"],
    [data-testid="stAppViewContainer"]:has(.doc-page) .main [data-testid="stWidgetLabel"] *,
    [data-testid="stAppViewContainer"]:has(.doc-page) .main [data-testid="stMarkdownContainer"] p,
    [data-testid="stAppViewContainer"]:has(.doc-page) .main [data-testid="stCaptionContainer"] * {
        color: #294b35 !important;
        -webkit-text-fill-color: #294b35 !important;
        opacity: 1 !important;
    }

    /* Buttons */
    [data-testid="stAppViewContainer"]:has(.doc-page) .stButton button,
    [data-testid="stAppViewContainer"]:has(.doc-page) .stDownloadButton button {
        border-radius: 11px !important;
        min-height: 44px !important;
        font-weight: 700 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .stButton button[kind="primary"],
    [data-testid="stAppViewContainer"]:has(.doc-page) .stButton button[kind="primary"] *,
    [data-testid="stAppViewContainer"]:has(.doc-page) .stDownloadButton button,
    [data-testid="stAppViewContainer"]:has(.doc-page) .stDownloadButton button * {
        background: #168447 !important;
        color: #ffffff !important;
        -webkit-text-fill-color: #ffffff !important;
        border-color: #168447 !important;
        opacity: 1 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .stButton button:disabled {
        background: #e5eee8 !important;
        color: #607568 !important;
        -webkit-text-fill-color: #607568 !important;
        border-color: #d0dfd4 !important;
        opacity: 1 !important;
    }

    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-file-card,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-benefit {
        background: #ffffff !important;
        border: 1px solid #d5e8da !important;
        box-shadow: 0 5px 16px rgba(24, 74, 43, .06) !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-file-name,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-benefit strong {
        color: #173b26 !important;
        -webkit-text-fill-color: #173b26 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-file-size,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-benefit p,
    [data-testid="stAppViewContainer"]:has(.doc-page) .doc-footer {
        color: #607568 !important;
        -webkit-text-fill-color: #607568 !important;
    }

    @media (prefers-reduced-motion: reduce) {
        [data-testid="stAppViewContainer"]:has(.doc-page) * {
            animation: none !important;
            transition: none !important;
        }
    }
    </style>
    """, unsafe_allow_html=True)



    # FINAL OVERRIDE: repair faded labels and the native Streamlit upload control.
    # This block intentionally comes last so it wins over legacy theme rules.
    st.markdown("""
    <style>
    [data-testid="stAppViewContainer"]:has(.doc-page) .main .doc-workspace-step,
    [data-testid="stAppViewContainer"]:has(.doc-page) .main .doc-translate-panel-title,
    [data-testid="stAppViewContainer"]:has(.doc-page) .main .doc-section-heading,
    [data-testid="stAppViewContainer"]:has(.doc-page) .main .doc-examples-heading,
    [data-testid="stAppViewContainer"]:has(.doc-page) .main .doc-chat-title,
    [data-testid="stAppViewContainer"]:has(.doc-page) .main .doc-chat-title * {
        color: #123b24 !important;
        -webkit-text-fill-color: #123b24 !important;
        opacity: 1 !important;
        text-shadow: none !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .main .doc-workspace-help,
    [data-testid="stAppViewContainer"]:has(.doc-page) .main .doc-translate-help,
    [data-testid="stAppViewContainer"]:has(.doc-page) .main .doc-section-sub,
    [data-testid="stAppViewContainer"]:has(.doc-page) .main .doc-muted,
    [data-testid="stAppViewContainer"]:has(.doc-page) .main .doc-translate-heading p {
        color: #52685a !important;
        -webkit-text-fill-color: #52685a !important;
        opacity: 1 !important;
        text-shadow: none !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .main .st-key-doc_upload_panel,
    [data-testid="stAppViewContainer"]:has(.doc-page) .main .st-key-doc_knowledge_panel,
    [data-testid="stAppViewContainer"]:has(.doc-page) .main .st-key-doc_translation_panel {
        background: #ffffff !important;
        background-color: #ffffff !important;
        color: #173b26 !important;
        border: 1px solid #d5e8da !important;
        border-radius: 18px !important;
        box-shadow: 0 8px 24px rgba(24,74,43,.07) !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .main [data-testid="stFileUploader"] {
        background: transparent !important;
        background-color: transparent !important;
        border: 0 !important;
        box-shadow: none !important;
        color: #244b32 !important;
        padding: 8px 0 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .main [data-testid="stFileUploaderDropzone"] {
        background: linear-gradient(135deg,#f8fdf9 0%,#edf8f0 100%) !important;
        background-color: #f4faf6 !important;
        border: 1.5px dashed #63ad7c !important;
        border-radius: 15px !important;
        min-height: 116px !important;
        color: #244b32 !important;
        opacity: 1 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .main [data-testid="stFileUploaderDropzone"] *,
    [data-testid="stAppViewContainer"]:has(.doc-page) .main [data-testid="stFileUploaderDropzoneInstructions"],
    [data-testid="stAppViewContainer"]:has(.doc-page) .main [data-testid="stFileUploaderDropzoneInstructions"] * {
        color: #244b32 !important;
        -webkit-text-fill-color: #244b32 !important;
        opacity: 1 !important;
        text-shadow: none !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .main [data-testid="stFileUploaderDropzone"] button,
    [data-testid="stAppViewContainer"]:has(.doc-page) .main [data-testid="stFileUploaderDropzone"] button:hover,
    [data-testid="stAppViewContainer"]:has(.doc-page) .main [data-testid="stFileUploaderDropzone"] button:focus,
    [data-testid="stAppViewContainer"]:has(.doc-page) .main [data-testid="stFileUploaderDropzone"] button:active {
        display: inline-flex !important;
        align-items: center !important;
        justify-content: center !important;
        gap: 8px !important;
        min-height: 42px !important;
        padding: 0 18px !important;
        background: linear-gradient(135deg,#168447,#0e6f3b) !important;
        background-color: #168447 !important;
        color: #ffffff !important;
        -webkit-text-fill-color: #ffffff !important;
        border: 1px solid #168447 !important;
        border-radius: 10px !important;
        box-shadow: 0 3px 9px rgba(23,107,60,.16) !important;
        opacity: 1 !important;
        text-shadow: none !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .main [data-testid="stFileUploaderDropzone"] button *,
    [data-testid="stAppViewContainer"]:has(.doc-page) .main [data-testid="stFileUploaderDropzone"] button svg {
        color: #ffffff !important;
        fill: #ffffff !important;
        -webkit-text-fill-color: #ffffff !important;
        opacity: 1 !important;
        visibility: visible !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .main [data-testid="stWidgetLabel"],
    [data-testid="stAppViewContainer"]:has(.doc-page) .main [data-testid="stWidgetLabel"] *,
    [data-testid="stAppViewContainer"]:has(.doc-page) .main label,
    [data-testid="stAppViewContainer"]:has(.doc-page) .main label * {
        color: #244b32 !important;
        -webkit-text-fill-color: #244b32 !important;
        opacity: 1 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .main [data-baseweb="select"] > div {
        background: #ffffff !important;
        border: 1px solid #bfd8c6 !important;
    }
    [data-testid="stAppViewContainer"]:has(.doc-page) .main [data-baseweb="select"] input,
    [data-testid="stAppViewContainer"]:has(.doc-page) .main [data-baseweb="select"] span,
    [data-testid="stAppViewContainer"]:has(.doc-page) .main [data-baseweb="select"] svg {
        color: #173b26 !important;
        fill: #173b26 !important;
        -webkit-text-fill-color: #173b26 !important;
        opacity: 1 !important;
    }
    </style>
    """, unsafe_allow_html=True)
