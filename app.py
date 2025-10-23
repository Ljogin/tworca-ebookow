# File: app.py
# Streamlit Story Generator – v1–v5 per spec (Polska wersja językowa)
# Wszystkie generacje w języku polskim.

import os
import io
import json
from typing import List, Optional

import streamlit as st
from dotenv import load_dotenv
from pydantic import ValidationError

from openai import OpenAI

import instructor
from pydantic import BaseModel, Field

class Scene(BaseModel):
    id: int = Field(..., description="Numer sceny")
    title: str = Field(..., description="Krótki tytuł sceny")
    description: str = Field(..., description="Opis wydarzeń w scenie, 2–5 zdań")
    image_prompt: Optional[str] = Field(None, description="Krótki opis wizualny sceny do ilustracji")

class ScenesList(BaseModel):
    scenes: List[Scene]

TITLE_SYNOP_PROMPT = """
Jesteś kreatywnym asystentem pisarza. Użytkownik podaje temat opowiadania.
Zwróć:
1) intrygujący tytuł (maks. 10 słów)
2) rozszerzony opis (120–220 słów) streszczający fabułę, nastrój, bohaterów i konflikt.
Wszystko w języku polskim.
Temat: {topic}
""".strip()

SCENES_PROMPT = """
Na podstawie poniższego opisu napisz w języku polskim listę 6–10 scen opowiadania.
Każda scena ma:
- numer id (1..N)
- krótki tytuł (do 8 słów)
- opis (2–5 zdań, co się dzieje w tej scenie)
- image_prompt (jednozdaniowy opis wizualny sceny bez imion, tekstów i znaków wodnych)

Opis:
{synopsis}
""".strip()

STORY_PROMPT = """
Napisz spójne opowiadanie w języku polskim (900–1500 słów) na podstawie poniższego podziału na sceny.
Nie numeruj scen, zachowaj płynny styl literacki.

SCENY:
{scenes_json}
""".strip()

IMAGE_STYLE_SYS = """
Pomagasz tworzyć krótkie polskie prompty do ilustracji DALL·E. Otrzymasz opis sceny i styl.
Zwróć jedno zdanie – opis wizualny po polsku, bez tekstu, znaków wodnych ani nazw własnych.
""".strip()

IMAGE_STYLE_USER = """
Opis sceny:
{scene_desc}
Preferowany styl: {style}
Stwórz jednozdaniowy prompt po polsku.
""".strip()

load_dotenv()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY") or st.secrets.get("OPENAI_API_KEY", None)
client = OpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None
iclient = instructor.from_openai(client) if OPENAI_API_KEY else None

st.set_page_config(page_title="Generator Opowiadań PL", page_icon="📚", layout="wide")
st.title("📚 Generator Opowiadań (PL)")
st.caption("Wersja polska: tytuł, opis, sceny, opowiadanie, ilustracje, zapis/wczytanie")

if "topic" not in st.session_state:
    st.session_state.topic = ""
if "title" not in st.session_state:
    st.session_state.title = ""
if "synopsis" not in st.session_state:
    st.session_state.synopsis = ""
if "scenes" not in st.session_state:
    st.session_state.scenes: List[Scene] = []
if "story" not in st.session_state:
    st.session_state.story = ""
if "images" not in st.session_state:
    st.session_state.images: List[Optional[str]] = []

st.sidebar.header("💾 Zapis / Wczytanie")
if st.sidebar.button("💾 Pobierz projekt (JSON)"):
    payload = {
        "topic": st.session_state.topic,
        "title": st.session_state.title,
        "synopsis": st.session_state.synopsis,
        "scenes": [s.model_dump() if isinstance(s, Scene) else s for s in st.session_state.scenes],
        "story": st.session_state.story,
        "images": st.session_state.images,
    }
    data = json.dumps(payload, ensure_ascii=False, indent=2)
    st.sidebar.download_button("⬇️ Pobierz JSON", data=data, file_name="opowiadanie.json", mime="application/json")

uploaded = st.sidebar.file_uploader("Wczytaj projekt JSON", type=["json"])
if uploaded is not None:
    try:
        loaded = json.loads(uploaded.read().decode("utf-8"))
        st.session_state.topic = loaded.get("topic", "")
        st.session_state.title = loaded.get("title", "")
        st.session_state.synopsis = loaded.get("synopsis", "")
        st.session_state.scenes = [Scene(**s) for s in loaded.get("scenes", [])]
        st.session_state.story = loaded.get("story", "")
        st.session_state.images = loaded.get("images", [])
        st.sidebar.success("Projekt wczytany.")
    except Exception as e:
        st.sidebar.error(f"Błąd: {e}")

st.subheader("v1 · Tytuł i opis")
st.session_state.topic = st.text_input("Temat opowiadania", value=st.session_state.topic)
if st.button("✨ Generuj tytuł i opis", disabled=(client is None or not st.session_state.topic.strip())):
    with st.spinner("Generuję po polsku..."):
        msg = TITLE_SYNOP_PROMPT.format(topic=st.session_state.topic)
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": msg}],
            temperature=0.8,
        )
        text = resp.choices[0].message.content.strip()
        parts = [p for p in text.split("\n") if p.strip()]
        st.session_state.title = parts[0].strip("#:- •*") if parts else "Tytuł"
        st.session_state.synopsis = "\n".join(parts[1:]).strip() if len(parts) > 1 else text

st.session_state.title = st.text_input("Tytuł (PL)", value=st.session_state.title)
st.session_state.synopsis = st.text_area("Opis (PL)", value=st.session_state.synopsis, height=200)

st.subheader("v2 · Sceny")
if st.button("🧩 Generuj sceny", disabled=(iclient is None or not st.session_state.synopsis.strip())):
    with st.spinner("Generuję sceny po polsku..."):
        prompt = SCENES_PROMPT.format(synopsis=st.session_state.synopsis)
        scenes_struct: ScenesList = iclient.chat.completions.create(
            model="gpt-4o-mini",
            response_model=ScenesList,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
        )
        st.session_state.scenes = scenes_struct.scenes
        st.session_state.images = [None] * len(scenes_struct.scenes)

if st.session_state.scenes:
    for i, sc in enumerate(st.session_state.scenes, start=1):
        with st.expander(f"Scena {i}: {sc.title}", expanded=False):
            sc.title = st.text_input(f"Tytuł sceny {i}", value=sc.title, key=f"t{i}")
            sc.description = st.text_area(f"Opis sceny {i}", value=sc.description, key=f"d{i}")
            sc.image_prompt = st.text_area(f"Prompt ilustracji {i}", value=(sc.image_prompt or ""), key=f"img{i}")

st.subheader("v3 · Opowiadanie (PL)")
if st.button("📝 Generuj opowiadanie", disabled=(client is None or not st.session_state.scenes)):
    with st.spinner("Piszę opowiadanie po polsku..."):
        scenes_payload = [s.model_dump() for s in st.session_state.scenes]
        msg = STORY_PROMPT.format(scenes_json=json.dumps(scenes_payload, ensure_ascii=False))
        resp = client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": msg}],
            temperature=0.75,
        )
        st.session_state.story = resp.choices[0].message.content.strip()

st.session_state.story = st.text_area("Opowiadanie (PL)", value=st.session_state.story, height=400)

st.subheader("v4 · Ilustracje (DALL·E 3)")
if st.session_state.scenes and client is not None:
    if st.button("🎨 Generuj ilustracje"):
        with st.spinner("Generuję ilustracje po polsku..."):
            urls: List[Optional[str]] = []
            for sc in st.session_state.scenes:
                dalle_prompt = f"{sc.image_prompt or sc.description}. Styl: realistyczny, malarski, język polski, bez tekstu."
                img = client.images.generate(
                    model="dall-e-3",
                    prompt=dalle_prompt,
                    size="1024x1024",
                    n=1,
                )
                urls.append(img.data[0].url)
            st.session_state.images = urls

if st.session_state.images:
    for i, url in enumerate(st.session_state.images, start=1):
        if url:
            st.image(url, caption=f"Scena {i} – {st.session_state.scenes[i-1].title}")

st.header("📖 Podgląd końcowy")
st.subheader(st.session_state.title)
st.write(st.session_state.synopsis)
st.markdown(st.session_state.story)
st.caption("Wszystkie generacje po polsku. Modele: gpt-4o, gpt-4o-mini, DALL·E 3.")