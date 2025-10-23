# File: app.py
# Streamlit Story Generator – v1–v5 per spec
# Features
# v1: enter topic → generate title + extended synopsis (editable)
# v2: generate scene list (editable)
# v3: generate story prose based on scenes (editable)
# v4: generate illustrations for scenes (DALL·E 3)
# v5: save & load full project (JSON)

import os
import io
import json
from typing import List, Optional

import streamlit as st
from dotenv import load_dotenv
from pydantic import ValidationError

from openai import OpenAI

# instructor for structured outputs
import instructor
from pydantic import BaseModel, Field

# ----- Local helper modules rolled inline for single-file deploy -----
# (If you prefer multi-file, see README section below; Streamlit Cloud is happy with one file.)

# Models
class Scene(BaseModel):
    id: int = Field(..., description="Scene order index starting from 1")
    title: str = Field(..., description="Short scene title")
    description: str = Field(..., description="What happens in the scene; 2–5 sentences")
    image_prompt: Optional[str] = Field(None, description="Concise visual prompt for illustration of this scene")

class ScenesList(BaseModel):
    scenes: List[Scene]

# Prompt templates
TITLE_SYNOP_PROMPT = """
You are a helpful creative-writing assistant. The user provides a topic for a short story.
Return:
1) A compelling title (max 10 words)
2) An extended synopsis (120–220 words) that outlines tone, genre, main character(s), conflict, and arc.
Make it fresh but general enough to allow multiple scene breakdowns.
User topic: {topic}
""".strip()

SCENES_PROMPT = """
You are a helpful story outliner. Based on the extended synopsis below, propose a clear scene breakdown.
Return 6–10 scenes, each with:
- id (1..N)
- title (<= 8 words)
- description (2–5 sentences, concrete actions & beats)
- image_prompt (one-sentence visual description, avoid proper names and text-in-image)
Write concise, visual descriptions to help later illustration.

SYNOPSIS:
{synopsis}
""".strip()

STORY_PROMPT = """
Write a cohesive short story in Polish, 900–1500 words, using the scene breakdown.
Keep natural flow; do not label scenes in the output. Use literary language, varied rhythm, and strong imagery.
Preserve key beats from each scene. Avoid gore or explicit content.

SCENES:
{scenes_json}
""".strip()

IMAGE_STYLE_SYS = """
You help create short, vivid DALLE prompts. You will receive a scene description and a preferred art style.
Return only a single sentence prompt for image generation. Avoid proper names, words, text, and watermarks.
""".strip()

IMAGE_STYLE_USER = """
Scene description:
{scene_desc}
Preferred style: {style}
Create one-sentence DALLE prompt in Polish.
""".strip()

# ---------- Init ----------
load_dotenv()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY") or st.secrets.get("OPENAI_API_KEY", None)

if not OPENAI_API_KEY:
    st.warning("Brak klucza OPENAI_API_KEY. Ustaw go w pliku .env lub w Streamlit Secrets.")

client = OpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None
iclient = instructor.from_openai(client) if OPENAI_API_KEY else None

st.set_page_config(page_title="Story Generator (Streamlit+OpenAI)", page_icon="📚", layout="wide")
st.title("📚 Story Generator – Python + OpenAI + Streamlit")
st.caption("v1–v5: tytuł, opis, sceny, opowiadanie, ilustracje + zapis/wczytanie")

# ---------- Session State ----------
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
    st.session_state.images: List[Optional[str]] = []  # URLs from DALLE

# ---------- Sidebar: Save / Load ----------
st.sidebar.header("💾 Zapis / Wczytanie")

# Save button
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
    st.sidebar.download_button("⬇️ Pobierz JSON", data=data, file_name="story_project.json", mime="application/json")

# Load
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
        st.sidebar.error(f"Błąd wczytywania: {e}")

# ---------- Main UI ----------
with st.expander("Specyfikacja / Checklist v1–v5", expanded=False):
    st.markdown("""
- **v1**: temat ➜ *tytuł + rozszerzony opis* (edycja)
- **v2**: *opisy scen* (edycja)
- **v3**: *opowiadanie* (edycja)
- **v4**: *ilustracje* (DALL·E 3)
- **v5**: *zapis / wczytanie* (JSON)
""")

# ---- v1: Topic → Title + Synopsis ----
st.subheader("v1 · Tytuł i rozszerzony opis")
st.session_state.topic = st.text_input("Temat / motyw opowiadania", value=st.session_state.topic, placeholder="np. cyberpunkowa Warszawa i zaginiony pamiętnik")

colA, colB = st.columns([1, 1])
with colA:
    if st.button("✨ Wygeneruj tytuł + opis", disabled=(client is None or not st.session_state.topic.strip())):
        with st.spinner("Generuję tytuł i opis..."):
            msg = TITLE_SYNOP_PROMPT.format(topic=st.session_state.topic)
            try:
                resp = client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[{"role": "user", "content": msg}],
                    temperature=0.8,
                )
                text = resp.choices[0].message.content.strip()
                # naive split by newline to extract title + synopsis
                parts = [p for p in text.split("\n") if p.strip()]
                # Try to infer first line as title
                st.session_state.title = parts[0].strip("#:- •*") if parts else "Tytuł"
                st.session_state.synopsis = "\n".join(parts[1:]).strip() if len(parts) > 1 else text
            except Exception as e:
                st.error(f"Błąd generowania: {e}")

with colB:
    st.info("Po wygenerowaniu – edytuj tytuł i opis poniżej.")

st.session_state.title = st.text_input("Tytuł (edytowalny)", value=st.session_state.title)
st.session_state.synopsis = st.text_area("Rozszerzony opis (edytowalny)", value=st.session_state.synopsis, height=200)

st.divider()

# ---- v2: Scenes generation ----
st.subheader("v2 · Sceny (opis kluczowych ujęć)")
col1, col2 = st.columns([1,1])
with col1:
    n_scenes = st.slider("Liczba scen", 6, 10, 8)
with col2:
    scene_style = st.selectbox("Styl ilustracji (wpływa na prompt)", [
        "malarskie, impresjonistyczne światło",
        "komiks noir",
        "akwarela, delikatne barwy",
        "realistyczna fotografia",
        "low-poly 3D, pastelowe odcienie",
    ], index=2)

if st.button("🧩 Wygeneruj sceny", disabled=(iclient is None or not st.session_state.synopsis.strip())):
    with st.spinner("Generuję sceny..."):
        try:
            prompt = SCENES_PROMPT.format(synopsis=st.session_state.synopsis)
            scenes_struct: ScenesList = iclient.chat.completions.create(
                model="gpt-4o-mini",
                response_model=ScenesList,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.7,
            )
            # normalize count
            scenes = scenes_struct.scenes[:n_scenes]
            for i, s in enumerate(scenes, start=1):
                s.id = i
            st.session_state.scenes = scenes
            st.session_state.images = [None] * len(scenes)
            st.success(f"Gotowe: {len(scenes)} scen.")
        except ValidationError as ve:
            st.error(f"Błąd walidacji: {ve}")
        except Exception as e:
            st.error(f"Błąd generowania scen: {e}")

# Editable scenes UI
if st.session_state.scenes:
    for idx, sc in enumerate(st.session_state.scenes, start=1):
        with st.expander(f"Scena {idx}: {sc.title}", expanded=False):
            new_title = st.text_input(f"Tytuł sceny {idx}", value=sc.title, key=f"scene_title_{idx}")
            new_desc = st.text_area(f"Opis sceny {idx}", value=sc.description, key=f"scene_desc_{idx}")
            new_imgp = st.text_area(f"Prompt ilustracji {idx}", value=(sc.image_prompt or ""), key=f"scene_img_{idx}")
            sc.title, sc.description, sc.image_prompt = new_title, new_desc, new_imgp

st.divider()

# ---- v3: Story generation ----
st.subheader("v3 · Opowiadanie (na podstawie scen)")
if st.button("📝 Wygeneruj opowiadanie", disabled=(client is None or not st.session_state.scenes)):
    with st.spinner("Piszę opowiadanie..."):
        try:
            scenes_payload = [s.model_dump() if isinstance(s, Scene) else s for s in st.session_state.scenes]
            msg = STORY_PROMPT.format(scenes_json=json.dumps(scenes_payload, ensure_ascii=False))
            resp = client.chat.completions.create(
                model="gpt-4o",
                messages=[{"role": "user", "content": msg}],
                temperature=0.75,
            )
            st.session_state.story = resp.choices[0].message.content.strip()
        except Exception as e:
            st.error(f"Błąd generowania opowiadania: {e}")

st.session_state.story = st.text_area("Opowiadanie (edytowalne)", value=st.session_state.story, height=400)

st.divider()

# ---- v4: Illustrations ----
st.subheader("v4 · Ilustracje (DALL·E 3)")
img_cols = st.columns(2)

def _compose_img_prompt(scene_desc: str, style: str) -> str:
    # Allow LLM to refine the prompt lightly (optional improvement)
    try:
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": IMAGE_STYLE_SYS},
                {"role": "user", "content": IMAGE_STYLE_USER.format(scene_desc=scene_desc, style=style)},
            ],
            temperature=0.6,
        )
        return resp.choices[0].message.content.strip()
    except Exception:
        return f"{style}. Ilustracja sceny: {scene_desc}. Bez tekstu, bez znaków wodnych, bogate światło i kompozycja."

if st.session_state.scenes and client is not None:
    if st.button("🎨 Generuj ilustracje dla wszystkich scen"):
        with st.spinner("Generuję obrazy..."):
            urls: List[Optional[str]] = [None] * len(st.session_state.scenes)
            for i, sc in enumerate(st.session_state.scenes):
                # Prefer user-edited image_prompt, else compose
                scene_desc = sc.image_prompt or sc.description
                dalle_prompt = _compose_img_prompt(scene_desc, scene_style)
                try:
                    img = client.images.generate(
                        model="dall-e-3",
                        prompt=dalle_prompt,
                        size="1024x1024",
                        n=1,
                    )
                    url = img.data[0].url
                    urls[i] = url
                except Exception as e:
                    st.warning(f"Scena {i+1}: błąd generowania obrazu: {e}")
            st.session_state.images = urls
            st.success("Ilustracje gotowe.")

# Show images
if st.session_state.images:
    for i, url in enumerate(st.session_state.images, start=1):
        if url:
            st.image(url, caption=f"Scena {i} – {st.session_state.scenes[i-1].title}")

st.divider()

# ---- Final view ----
st.header("📖 Podgląd końcowy")
st.subheader(st.session_state.title or "(Brak tytułu)")
st.write(st.session_state.synopsis or "(Brak opisu)")
if st.session_state.story:
    st.markdown("---")
    st.markdown(st.session_state.story)

# Footer note
st.caption("Zależności: streamlit, openai, python-dotenv, instructor, pydantic. Obrazy: DALL·E 3.")

# End of app.py

# -----------------------------
# File: requirements.txt
#
# streamlit>=1.36.0
# openai>=1.40.0
# python-dotenv>=1.0.1
# instructor>=1.3.2
# pydantic>=2.7.0
# Pillow>=10.3.0
# requests>=2.32.0
#
# -----------------------------
# File: .env.example
#
# OPENAI_API_KEY=sk-REPLACE_ME
#
# -----------------------------
# File: .streamlit/secrets.toml (local dev example – in Streamlit Cloud dodaj jako Secrets UI)
#
# OPENAI_API_KEY = "sk-REPLACE_ME"
#
# -----------------------------
# File: README.md (deploy notes)
#
# # Streamlit Story Generator (Python + OpenAI)
# 
# ## Funkcje (zgodnie ze specyfikacją)
# - v1: temat → tytuł + rozszerzony opis (edycja)
# - v2: lista scen (edytowalna, strukturyzowana przez `instructor` + Pydantic)
# - v3: opowiadanie (900–1500 słów)
# - v4: ilustracje (DALL·E 3) – 1 obraz/scenę
# - v5: zapis/wczytywanie całego projektu (JSON)
# 
# ## Uruchomienie lokalnie
# ```bash
# python -m venv .venv && source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
# pip install -r requirements.txt
# cp .env.example .env  # wstaw swój klucz
# streamlit run app.py
# ```
# 
# ## Klucze i sekrety
# - Lokalnie: `.env` z `OPENAI_API_KEY`.
# - Streamlit Cloud: w zakładce **Settings → Secrets** dodaj `OPENAI_API_KEY`.
# 
# ## Deploy na Streamlit Cloud z GitLab
# 1. Wypchnij repo do GitLaba (app.py, requirements.txt, README.md, .env.example).
# 2. Wejdź na **share.streamlit.io** (Streamlit Community Cloud) → "New app" → wybierz GitLab repo i gałąź.
# 3. W **Advanced settings** dodaj Secret `OPENAI_API_KEY`.
# 4. Wskaż plik główny: `app.py`. Zatwierdź.
# 
# ## (Opcjonalnie) .gitlab-ci.yml – lint/test
# ```yaml
# stages: [test]
# lint:
#   image: python:3.11
#   stage: test
#   script:
#     - pip install ruff
#     - ruff check .
# ```
# 
# ## Uwagi dot. kosztów i limitów
# - Modele tekstowe domyślnie: `gpt-4o-mini` (taniej) + `gpt-4o` do finalnej prozy.
# - Obrazy: `dall-e-3` 1024×1024 – możesz zmniejszyć do 512×512 w kodzie.
# 
# ## Rozszerzenia (kolejne wersje)
# - Wybór stylów literackich / długości.
# - Kolekcje projektów w chmurze (np. S3 / Supabase).
# - Równoległe generowanie obrazów (async) z paskiem postępu.
# - Wersje językowe (PL/EN) i tłumaczenia scen.
