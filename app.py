import io
import re
import zipfile
import pdfplumber
import streamlit as st
from gtts import gTTS

st.set_page_config(
    page_title="SesliKitap Asistanı",
    page_icon="🎧",
    layout="centered",
)

st.title("Görme Engelliler İçin Erişilebilir Sesli Kitap Dönüştürücü")
st.markdown(
    "PDF formatındaki kitap veya belgeleri bölümlere ayırarak **ücretsiz** şekilde "
    "Türkçe MP3 ses dosyalarına dönüştürebilir, tarayıcıda dinleyebilir veya "
    "ZIP arşivi olarak indirebilirsiniz."
)


def extract_text_from_pdf(uploaded_file) -> str:
    pages_text = []
    with pdfplumber.open(uploaded_file) as pdf:
        for idx, page in enumerate(pdf.pages, start=1):
            text = page.extract_text() or ""
            cleaned = re.sub(r"[ \t]+", " ", text).strip()
            if cleaned:
                pages_text.append(f"(Sayfa {idx})\n{cleaned}")
    return "\n\n".join(pages_text)


def split_into_chapters(full_text: str) -> list[tuple[str, str]]:
    lines = full_text.splitlines()
    heading_pattern = re.compile(
        r"^\s*(bölüm|chapter|kısım|giriş|sonsöz|önsöz)\s*(\d+|[ivxlcdm]+)?\b.*$",
        re.IGNORECASE,
    )

    chapters = []
    current_title = "1. Bölüm"
    current_lines = []

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if heading_pattern.match(stripped) and len(stripped) < 120:
            if current_lines:
                chapters.append((current_title, "\n".join(current_lines)))
            current_title = stripped
            current_lines = []
        else:
            current_lines.append(stripped)

    if current_lines:
        chapters.append((current_title, "\n".join(current_lines)))

    if len(chapters) <= 1 and len(full_text) > 3500:
        chunks = []
        chunk_size = 3500
        for i in range(0, len(full_text), chunk_size):
            part = full_text[i : i + chunk_size].strip()
            if part:
                chunks.append((f"Bölüm {len(chunks) + 1}", part))
        return chunks

    return chapters if chapters else [("Tam Metin", full_text)]


def text_to_mp3_bytes(text: str, lang: str = "tr") -> bytes:
    mp3_buffer = io.BytesIO()
    max_len = 2500
    for i in range(0, len(text), max_len):
        piece = text[i : i + max_len].strip()
        if not piece:
            continue
        tts = gTTS(text=piece, lang=lang, slow=False)
        tts.write_to_fp(mp3_buffer)
    mp3_buffer.seek(0)
    return mp3_buffer.read()


def safe_filename(name: str, index: int) -> str:
    clean = re.sub(r"[^a-zA-Z0-9ğüşıöçĞÜŞİÖÇ _-]", "", name).strip()
    clean = re.sub(r"\s+", "_", clean)[:40]
    if not clean:
        clean = f"Bolum_{index}"
    return f"{index:02d}_{clean}.mp3"


def build_zip_bytes(audio_items: list[tuple[str, bytes]]) -> bytes:
    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for fname, data in audio_items:
            zf.writestr(fname, data)
    zip_buffer.seek(0)
    return zip_buffer.read()


st.header("1. PDF Dosyasını Yükleyin")
uploaded_pdf = st.file_uploader(
    "Seslendirmek istediğiniz PDF dosyasını seçin",
    type=["pdf"],
    help="Seçilebilir metin içeren bir PDF dosyası yükleyin.",
)

if uploaded_pdf is not None:
    st.header("2. Metni Ayıkla ve Bölümlere Ayır")
    if st.button("PDF'i Analiz Et ve Bölümlere Ayır"):
        with st.spinner("PDF okunuyor ve bölümler belirleniyor..."):
            raw_text = extract_text_from_pdf(uploaded_pdf)
            if not raw_text.strip():
                st.error(
                    "Bu PDF dosyasından okunabilir metin çıkarılamadı. "
                    "Dosya taranmış görüntü (resim) PDF olabilir."
                )
            else:
                st.session_state["chapters"] = split_into_chapters(raw_text)
                st.session_state.pop("audio_files", None)
                st.success(
                    f"Toplam {len(st.session_state['chapters'])} bölüm hazırlandı."
                )

if "chapters" in st.session_state and st.session_state["chapters"]:
    chapters = st.session_state["chapters"]
    st.header("3. Bölümleri Sese Çevir ve Dinle")

    if st.button("Tüm Bölümleri MP3'e Dönüştür"):
        audio_results = []
        progress = st.progress(0)
        total = len(chapters)
        for idx, (title, content) in enumerate(chapters, start=1):
            with st.spinner(f"Seslendiriliyor ({idx}/{total}): {title}"):
                mp3_data = text_to_mp3_bytes(content, lang="tr")
                fname = safe_filename(title, idx)
                audio_results.append((title, fname, mp3_data))
            progress.progress(idx / total)
        st.session_state["audio_files"] = audio_results
        st.success("Tüm bölümler MP3 formatına dönüştürüldü!")

    if "audio_files" in st.session_state and st.session_state["audio_files"]:
        audio_files = st.session_state["audio_files"]

        zip_bytes = build_zip_bytes([(fname, data) for _, fname, data in audio_files])
        st.download_button(
            label="Tüm Bölümleri ZIP Olarak İndir",
            data=zip_bytes,
            file_name="sesli_kitap_bolumler.zip",
            mime="application/zip",
        )

        st.subheader("Bölüm Listesi ve Ses Oynatıcılar")
        for title, fname, data in audio_files:
            st.markdown(f"### {title}")
            st.audio(data, format="audio/mp3")
            st.download_button(
                label=f"İndir: {fname}",
                data=data,
                file_name=fname,
                mime="audio/mp3",
                key=f"dl_{fname}",
            )