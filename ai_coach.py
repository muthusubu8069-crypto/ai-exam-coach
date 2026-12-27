import streamlit as st
import sqlite3
import json
import hashlib
import os
import time
import urllib.request
from io import BytesIO
from datetime import datetime
from groq import Groq
from duckduckgo_search import DDGS
from gtts import gTTS
from fpdf import FPDF
from pypdf import PdfReader

# --- பக்கத்தின் அமைப்பு ---
st.set_page_config(page_title="AI Auto-Pilot தேர்வுப் பயிற்சி மையம்", layout="wide")

# --- தமிழ் எழுத்துரு பதிவிறக்கம் (PDF உருவாக்க) ---
FONT_PATH = "NotoSansTamil-Regular.ttf"
if not os.path.exists(FONT_PATH):
    try:
        url = "https://github.com/googlefonts/noto-fonts/raw/main/hinted/ttf/NotoSansTamil/NotoSansTamil-Regular.ttf"
        urllib.request.urlretrieve(url, FONT_PATH)
    except Exception:
        pass

def create_tamil_pdf(title, content_text):
    pdf = FPDF()
    pdf.add_page()
    if os.path.exists(FONT_PATH):
        pdf.add_font("NotoTamil", "", FONT_PATH)
        pdf.set_font("NotoTamil", size=14)
        pdf.cell(0, 10, title, new_x="LMARGIN", new_y="NEXT", align="C")
        pdf.ln(5)
        pdf.set_font("NotoTamil", size=11)
    else:
        pdf.set_font("Arial", size=12)
    
    clean_text = content_text.replace("**", "").replace("###", "").replace("##", "").replace("#", "")
    pdf.multi_cell(0, 8, clean_text)
    return bytes(pdf.output())

# --- பாஸ்வேர்ட் பாதுகாப்பு ---
def hash_password(password):
    return hashlib.sha256(str.encode(password)).hexdigest()

# --- தரவுத்தளம் (DATABASE SETUP) ---
def init_db():
    conn = sqlite3.connect('exam_autopilot.db')
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS users (
                    username TEXT PRIMARY KEY,
                    full_name TEXT,
                    password_hash TEXT,
                    created_at TEXT
                )""")
    c.execute("""CREATE TABLE IF NOT EXISTS accounts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT,
                    exam_name TEXT,
                    syllabus_table TEXT,
                    repeated_topics TEXT,
                    current_day INTEGER DEFAULT 1,
                    test_stage INTEGER DEFAULT 1,
                    weak_areas TEXT DEFAULT '',
                    progress_percent INTEGER DEFAULT 0,
                    created_at TEXT,
                    UNIQUE(username, exam_name)
                )""")
    c.execute("""CREATE TABLE IF NOT EXISTS pdf_library (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT,
                    exam_name TEXT,
                    doc_title TEXT,
                    doc_content TEXT,
                    created_at TEXT
                )""")
    c.execute("""CREATE TABLE IF NOT EXISTS notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT,
                    exam_name TEXT,
                    content TEXT,
                    timestamp TEXT
                )""")
    conn.commit()
    conn.close()

init_db()

# --- தரவுத்தள செயல்பாடுகள் ---
def register_user(username, full_name, password):
    conn = sqlite3.connect('exam_autopilot.db')
    c = conn.cursor()
    try:
        c.execute("INSERT INTO users (username, full_name, password_hash, created_at) VALUES (?, ?, ?, ?)",
                  (username.strip().lower(), full_name.strip(), hash_password(password), datetime.now().strftime("%Y-%m-%d")))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()

def login_user(username, password):
    conn = sqlite3.connect('exam_autopilot.db')
    c = conn.cursor()
    c.execute("SELECT full_name FROM users WHERE username = ? AND password_hash = ?",
              (username.strip().lower(), hash_password(password)))
    data = c.fetchone()
    conn.close()
    return data[0] if data else None

def get_user_exams(username):
    conn = sqlite3.connect('exam_autopilot.db')
    c = conn.cursor()
    c.execute("""SELECT exam_name, syllabus_table, repeated_topics, current_day, 
                        test_stage, weak_areas, progress_percent 
                 FROM accounts WHERE username = ?""", (username,))
    data = c.fetchall()
    conn.close()
    return data

def create_exam_account(username, exam_name):
    conn = sqlite3.connect('exam_autopilot.db')
    c = conn.cursor()
    try:
        c.execute("""INSERT INTO accounts (username, exam_name, syllabus_table, repeated_topics, 
                     current_day, test_stage, weak_areas, progress_percent, created_at) 
                     VALUES (?, ?, '', '', 1, 1, '', 0, ?)""",
                  (username, exam_name.strip(), datetime.now().strftime("%Y-%m-%d")))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()

def update_exam_data(username, exam_name, **kwargs):
    conn = sqlite3.connect('exam_autopilot.db')
    c = conn.cursor()
    for key, val in kwargs.items():
        c.execute(f"UPDATE accounts SET {key} = ? WHERE username = ? AND exam_name = ?", (val, username, exam_name))
    conn.commit()
    conn.close()

def save_to_library(username, exam_name, title, content):
    conn = sqlite3.connect('exam_autopilot.db')
    c = conn.cursor()
    c.execute("INSERT INTO pdf_library (username, exam_name, doc_title, doc_content, created_at) VALUES (?, ?, ?, ?, ?)",
              (username, exam_name, title, content, datetime.now().strftime("%Y-%m-%d %H:%M")))
    conn.commit()
    conn.close()

def get_library_docs(username, exam_name):
    conn = sqlite3.connect('exam_autopilot.db')
    c = conn.cursor()
    c.execute("SELECT id, doc_title, doc_content, created_at FROM pdf_library WHERE username = ? AND exam_name = ? ORDER BY id DESC", (username, exam_name))
    data = c.fetchall()
    conn.close()
    return data

def save_note(username, exam_name, text):
    conn = sqlite3.connect('exam_autopilot.db')
    c = conn.cursor()
    c.execute("INSERT INTO notes (username, exam_name, content, timestamp) VALUES (?, ?, ?, ?)",
              (username, exam_name, text, datetime.now().strftime("%Y-%m-%d %H:%M")))
    conn.commit()
    conn.close()

def get_notes(username, exam_name):
    conn = sqlite3.connect('exam_autopilot.db')
    c = conn.cursor()
    c.execute("SELECT content, timestamp FROM notes WHERE username = ? AND exam_name = ? ORDER BY id DESC", (username, exam_name))
    data = c.fetchall()
    conn.close()
    return data

# காப்புப் பிரதி (Backup & Restore)
def export_user_backup(username):
    conn = sqlite3.connect('exam_autopilot.db')
    c = conn.cursor()
    c.execute("SELECT exam_name, syllabus_table, repeated_topics, current_day, test_stage, weak_areas, progress_percent, created_at FROM accounts WHERE username = ?", (username,))
    accs = c.fetchall()
    c.execute("SELECT exam_name, content, timestamp FROM notes WHERE username = ?", (username,))
    nts = c.fetchall()
    c.execute("SELECT exam_name, doc_title, doc_content, created_at FROM pdf_library WHERE username = ?", (username,))
    docs = c.fetchall()
    conn.close()
    return json.dumps({"accounts": accs, "notes": nts, "docs": docs}, ensure_ascii=False)

def import_user_backup(username, json_str):
    data = json.loads(json_str)
    conn = sqlite3.connect('exam_autopilot.db')
    c = conn.cursor()
    for acc in data.get("accounts", []):
        c.execute("""INSERT OR REPLACE INTO accounts 
                     (username, exam_name, syllabus_table, repeated_topics, current_day, test_stage, weak_areas, progress_percent, created_at) 
                     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""", (username, *acc))
    for nt in data.get("notes", []):
        c.execute("INSERT INTO notes (username, exam_name, content, timestamp) VALUES (?, ?, ?, ?)", (username, *nt))
    for doc in data.get("docs", []):
        c.execute("INSERT INTO pdf_library (username, exam_name, doc_title, doc_content, created_at) VALUES (?, ?, ?, ?, ?)", (username, *doc))
    conn.commit()
    conn.close()

# இணையம் & தமிழ் YouTube வீடியோ தேடல்
def search_online_tamil(query):
    results_text = ""
    try:
        with DDGS() as ddgs:
            web_results = list(ddgs.text(f"{query} Tamil previous question paper notes", max_results=3))
            results_text += "🌐 **இணையதள ஆதாரங்கள்:**\n"
            for r in web_results:
                results_text += f"- [{r['title']}]({r['href']}): {r['body']}\n"
            
            yt_results = list(ddgs.videos(f"{query} explanation in Tamil", max_results=3))
            results_text += "\n🎥 **தமிழ் YouTube வீடியோக்கள்:**\n"
            for v in yt_results:
                results_text += f"- [{v['title']}]({v['content']})\n"
    except Exception as e:
        results_text = f"தேடல் தகவல்: {e}"
    return results_text

# Groq AI செயல்பாடு
def ask_groq(client, prompt):
    chat_completion = client.chat.completions.create(
        messages=[{"role": "user", "content": prompt}],
        model="openai/gpt-oss-120b",
        temperature=0.5
    )
    return chat_completion.choices[0].message.content

# --- உள்நுழைவு மற்றும் பதிவுப் பக்கம் ---
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
    st.session_state.username = ""
    st.session_state.full_name = ""

if not st.session_state.logged_in:
    st.title("🎓 AI Auto-Pilot போட்டித் தேர்வுப் பயிற்சி மையம்")
    st.markdown("நீங்கள் எதையும் தேட வேண்டாம் — உங்கள் AI ஆசிரியரே தினமும் என்ன படிக்க வேண்டும், எதில் கவனம் செலுத்த வேண்டும் என்பதை வழிநடத்துவார்.")
    
    auth_tab1, auth_tab2 = st.tabs(["🔑 உள்நுழைக (Login)", "📝 புதிய கணக்கு உருவாக்கு (Sign Up)"])
    
    with auth_tab1:
        l_user = st.text_input("பயனர் பெயர் (Username):", key="l_user")
        l_pass = st.text_input("கடவுச்சொல் (Password):", type="password", key="l_pass")
        if st.button("உள்நுழை (Login)"):
            full_name = login_user(l_user, l_pass)
            if full_name:
                st.session_state.logged_in = True
                st.session_state.username = l_user.strip().lower()
                st.session_state.full_name = full_name
                st.rerun()
            else:
                st.error("❌ பயனர் பெயர் அல்லது கடவுச்சொல் தவறானது!")

    with auth_tab2:
        r_name = st.text_input("உங்கள் முழுப் பெயர்:", key="r_name")
        r_user = st.text_input("புதிய பயனர் பெயர் (Username - ஆங்கிலத்தில்):", key="r_user")
        r_pass = st.text_input("புதிய கடவுச்சொல் (Password):", type="password", key="r_pass")
        if st.button("கணக்கை உருவாக்கு (Create Account)"):
            if r_name and r_user and r_pass:
                if register_user(r_user, r_name, r_pass):
                    st.success("✅ கணக்கு உருவாக்கப்பட்டது! இப்போது 'உள்நுழைக' பகுதிக்குச் சென்று Login செய்யவும்.")
                else:
                    st.error("⚠️ இந்த பயனர் பெயர் ஏற்கனவே உள்ளது.")
            else:
                st.warning("அனைத்து விவரங்களையும் நிரப்பவும்.")
    st.stop()

# --- GROQ API KEY ---
try:
    GROQ_API_KEY = st.secrets.get("GROQ_API_KEY","")
except Exception:
    GROQ_API_KEY = ""

if not GROQ_API_KEY:
    GROQ_API_KEY = st.sidebar.text_input("Groq API Key உள்ளிடவும்:", type="password")
    if not GROQ_API_KEY:
        st.warning("👈 இடது பக்கத்தில் உங்கள் Groq API Key-ஐ உள்ளிடவும்.")
        st.stop()

client = Groq(api_key=GROQ_API_KEY)

# --- SIDEBAR ---
curr_user = st.session_state.username
curr_name = st.session_state.full_name

st.sidebar.title(f"👋 வணக்கம், {curr_name}!")
if st.sidebar.button("🚪 வெளியேறு (Logout)"):
    st.session_state.logged_in = False
    st.rerun()

st.sidebar.markdown("---")
st.sidebar.subheader("📁 புதிய தேர்வு கணக்கு")
new_exam = st.sidebar.text_input("தேர்வின் பெயர் (உதா: TNPSC Group 4, Railway RRB):")
if st.sidebar.button("தேர்வைச் சேர்"):
    if new_exam:
        if create_exam_account(curr_user, new_exam):
            st.sidebar.success(f"'{new_exam}' சேர்க்கப்பட்டது!")
            st.rerun()
        else:
            st.sidebar.error("ஏற்கனவே உள்ளது!")

with st.sidebar.expander("💾 தரவு காப்பு (Backup / Restore)"):
    st.download_button("⬇️ Download Backup", data=export_user_backup(curr_user), file_name=f"{curr_user}_backup.json", mime="application/json")
    up_file = st.file_uploader("⬆️ Restore Backup", type=["json"])
    if up_file and st.button("Restore Now"):
        import_user_backup(curr_user, up_file.read().decode("utf-8"))
        st.success("மீட்டெடுக்கப்பட்டது!")
        st.rerun()

user_exams = get_user_exams(curr_user)

if not user_exams:
    st.info("👈 இடது பக்கத்தில் உங்கள் தேர்வை (உதா: TNPSC Group 4 / Railway RRB) சேர்த்தால், AI உங்களுக்கான முழுப் பயிற்சித் திட்டத்தையும் தானாகவே உருவாக்கித் தரும்!")
    selected_exam = "பொதுப் பயிற்சி"
    curr_syllabus, curr_repeated, curr_day, curr_stage, curr_weak, curr_progress = "", "", 1, 1, "", 0
else:
    st.sidebar.markdown("---")
    exam_names = [acc[0] for acc in user_exams]
    selected_exam = st.sidebar.selectbox("🎯 தற்போதைய தேர்வு:", exam_names)
    acc = [a for a in user_exams if a[0] == selected_exam][0]
    curr_syllabus, curr_repeated, curr_day, curr_stage, curr_weak, curr_progress = acc[1], acc[2], acc[3], acc[4], acc[5], acc[6]

    st.sidebar.markdown("---")
    st.sidebar.subheader("📊 உங்கள் வளர்ச்சி நிலை")
    st.sidebar.metric("தற்போதைய பயிற்சி நாள்", f"நாள் {curr_day}")
    st.sidebar.metric("தேர்வு நிலை (Test Stage)", f"நிலை {curr_stage} / 3")
    
    new_prog = st.sidebar.slider("மொத்த முன்னேற்றம் (%)", 0, 100, curr_progress)
    if new_prog != curr_progress:
        update_exam_data(curr_user, selected_exam, progress_percent=new_prog)
        st.rerun()

    if curr_progress < 35:
        st.sidebar.info("🌱 **ஆரம்ப நிலை:** தினசரி AI பாடங்களைத் தவறாமல் படியுங்கள். அடிப்படை வலுவானால் வெற்றி எளிது!")
    elif curr_progress < 75:
        st.sidebar.warning("🔥 **இடைநிலை:** அருமை! இப்போது 3-நிலைத் தேர்வுகளில் கவனம் செலுத்தி வேகத்தை அதிகரியுங்கள்.")
    else:
        st.sidebar.success("🏆 **வெற்றி நிலை:** நீங்கள் தேர்வில் சாதனை படைக்கத் தயாராகிவிட்டீர்கள்!")

# --- முதன்மைப் பக்கம் ---
st.title(f"🚀 {selected_exam} - AI Auto-Pilot பயிற்சி மையம்")

tabs = st.tabs([
    "🎯 1. இன்றைய பாடம் (Auto-Pilot)",
    "📋 2. பாடத்திட்டம் & Repeated Topics",
    "🏆 3. 3-நிலை மாதிரித் தேர்வு",
    "📚 4. தானியங்கி PDF நூலகம்",
    "🎙️ 5. குரல் குறிப்புகள்",
    "🗣️ 6. அதிவேக மொழி கற்றல்"
])

# ==============================================================================
# TAB 1: இன்றைய பாடம் (ZERO-SEARCH AUTO-PILOT COACH)
# ==============================================================================
with tabs[0]:
    st.subheader(f"📅 நாள் {curr_day} - உங்களுக்கான இன்றைய சிறப்புப் பயிற்சி")
    
    if curr_weak:
        st.error(f"⚠️ **AI கண்டறிந்த உங்கள் பலவீனமான பகுதி (Focus Area):** {curr_weak} — இன்றைய பாடத்தில் இதை முதலில் சரிசெய்வோம்!")

    if not user_exams:
        st.warning("முதலில் இடது பக்கத்தில் ஒரு தேர்வைச் சேர்க்கவும்.")
    else:
        col_a, col_b = st.columns(2)
        with col_a:
            if st.button(f"▶️ நாள் {curr_day}-க்கான பாடத்தைத் தொடங்கு (AI தானாக நடத்தும்)"):
                with st.spinner("உங்கள் நிலை, பழைய வினாத்தாள்கள் மற்றும் பலவீனமான பகுதிகளை ஆய்வு செய்து இன்றைய வகுப்பு தயாராகிறது..."):
                    online_refs = search_online_tamil(f"{selected_exam} day {curr_day} important repeated topics")
                    prompt = f"""
                    You are an elite, motivating Tamil Nadu competitive exam coach for '{selected_exam}'.
                    Today is Day {curr_day} of the student's preparation.
                    Student's Weak Areas to strengthen: '{curr_weak if curr_weak else "None yet - build strong foundation"}'.
                    
                    Do NOT ask the student what they want to study. YOU decide the exact high-yield topic for Day {curr_day} based on '{selected_exam}' syllabus and repeated previous year questions.
                    Write the ENTIRE lesson strictly in clear, simple Tamil (தமிழ்). Avoid Tanglish.
                    
                    Structure the class clearly:
                    1. **இன்றைய தலைப்பு & ஏன் இது மிக முக்கியம் (Highlighted Repeated Topic Alert)**
                    2. **எளிய விளக்கம் & குறுக்குவழிகள் (Concept + Shortcut Tricks in Tamil)**
                    3. **பழைய வினாத்தாள் திருப்புதல் (3 Previous Year Repeated Questions with Answers & Explanations)**
                    4. **பலவீனத்தை பலமாக்கும் சிறப்புக் குறிப்பு (Weakness Booster Tip)**
                    """
                    lesson = ask_groq(client, prompt)
                    st.session_state['today_lesson'] = lesson
                    st.session_state['today_refs'] = online_refs

        with col_b:
            if st.button(f"✅ நாள் {curr_day} முடிந்தது (அடுத்த நாளுக்குச் செல்)"):
                next_day = curr_day + 1
                next_prog = min(100, curr_progress + 3)
                update_exam_data(curr_user, selected_exam, current_day=next_day, progress_percent=next_prog)
                st.success(f"வாழ்த்துக்கள்! நாள் {next_day}-க்கு முன்னேறிவிட்டீர்கள்!")
                time.sleep(1)
                st.rerun()

        if 'today_lesson' in st.session_state:
            st.markdown(st.session_state['today_lesson'])
            st.markdown("---")
            st.markdown("### 🎥 இன்றைய பாடத்திற்கான தமிழ் வீடியோ ஆதாரங்கள்")
            st.markdown(st.session_state.get('today_refs', ''))

# ==============================================================================
# TAB 2: பாடத்திட்டம் + REPEATED QUESTIONS & REVISION PLAN
# ==============================================================================
with tabs[1]:
    st.subheader(f"📋 {selected_exam} - முழுப் பாடத்திட்டம், பழைய வினாத்தாள் திருப்புதல் & Repeated Topics")
    
    if user_exams:
        if st.button("🔄 பாடத்திட்டம் & Repeated Topics அட்டவணையை உருவாக்கு"):
            with st.spinner("கடந்த 10 ஆண்டு வினாத்தாள்களை ஆய்வு செய்து முக்கியத் தலைப்புகளை Highlight செய்கிறேன்..."):
                prompt = f"""
                Act as an expert exam analyst for '{selected_exam}'.
                Write strictly in clear Tamil (தமிழ்). Do NOT use Tanglish.
                
                Provide two major sections:
                SECTION 1: **🔥 அதிக முறை கேட்கப்பட்ட முக்கியத் தலைப்புகள் (Repeated High-Yield Topics Highlighted)**
                List the top 10 topics where 70% of questions repeatedly come from in '{selected_exam}', along with how many questions usually appear from each.
                
                SECTION 2: **📅 வரிசைப்படுத்தப்பட்ட பயிற்சி & பழைய வினாத்தாள் திருப்புதல் அட்டவணை (Study + PYQ Revision Plan)**
                Create a Markdown Table with columns: | நாள் | பாடம் | தலைப்பு (Repeated Topics ⭐ குறியுடன்) | பழைய வினாத்தாள் திருப்புதல் (PYQ Revision) | தேர்வு நிலை |
                """
                res = ask_groq(client, prompt)
                update_exam_data(curr_user, selected_exam, syllabus_table=res)
                st.rerun()

        if curr_syllabus:
            st.markdown(curr_syllabus)
        else:
            st.info("மேலே உள்ள பொத்தானை அழுத்தினால், AI தானாகவே Repeated Topics-ஐ Highlight செய்து முழுப் பாடத்திட்டத்தையும் உருவாக்கும்.")

# ==============================================================================
# TAB 3: 3-நிலை மாதிரித் தேர்வு (3-STAGE PROGRESSIVE MOCK TEST)
# ==============================================================================
with tabs[2]:
    st.subheader("🏆 3-நிலை மாதிரித் தேர்வு (3-Stage Progressive Exam System)")
    
    st.markdown("""
    * **நிலை 1 (Stage 1 - அடிப்படை):** படித்த பாடத்திலிருந்து அடிப்படைக் கேள்விகள்.
    * **நிலை 2 (Stage 2 - Repeated Questions):** பழைய வினாத்தாள்களில் அடிக்கடி கேட்கப்பட்ட கேள்விகள்.
    * **நிலை 3 (Stage 3 - இறுதித் தேர்வு):** நேரக் கட்டுப்பாடு மற்றும் கடினமான கேள்விகள்.
    """)

    if user_exams:
        stage_choice = st.radio(
            "தேர்வு நிலையைத் தேர்ந்தெடுக்கவும்:",
            [1, 2, 3],
            index=curr_stage - 1,
            format_func=lambda x: f"நிலை {x} ({'அடிப்படை' if x==1 else 'Repeated Questions' if x==2 else 'இறுதித் தேர்வு'})"
        )

        if st.button(f"📝 நிலை {stage_choice} தேர்வைத் தொடங்கு (AI கேள்விகளை உருவாக்கும்)"):
            with st.spinner(f"நிலை {stage_choice}-க்கான பிரத்யேக வினாத்தாள் தயாராகிறது..."):
                difficulty = "Basic foundation level" if stage_choice == 1 else "Repeated Previous Year Questions (High-Yield)" if stage_choice == 2 else "Tough Final Exam Standard with tricky options"
                prompt = f"""
                Create a 5-question multiple-choice test for '{selected_exam}' (Day {curr_day} level).
                Difficulty & Focus: {difficulty}.
                Weak areas to include: '{curr_weak}'.
                IMPORTANT: Write strictly in clear Tamil (தமிழ்). Do NOT use Tanglish.
                
                Return ONLY a valid JSON list of 5 objects with these exact keys:
                [
                  {{
                    "question": "கேள்வி தமிழில்",
                    "options": ["விடை அ", "விடை ஆ", "விடை இ", "விடை ஈ"],
                    "answer": "சரியான விடை (options-ல் உள்ளவாறு அப்படியே)",
                    "topic": "இந்தக் கேள்வி எந்தத் தலைப்பு",
                    "explanation": "விரிவான விளக்கம் தமிழில்"
                  }}
                ]
                Do not include any markdown formatting like ```json or extra text outside the JSON array.
                """
                raw_json = ask_groq(client, prompt)
                try:
                    clean_j = raw_json.strip()
                    if clean_j.startswith("```"):
                        lines = clean_j.splitlines()
                        clean_j = "\n".join(lines[1:-1])
                    questions = json.loads(clean_j)
                    st.session_state['quiz_questions'] = questions
                    st.session_state['quiz_stage'] = stage_choice
                    st.session_state['quiz_start_time'] = time.time()
                except Exception:
                    st.error("வினாத்தாள் உருவாக்குவதில் சிறிய பிழை. மீண்டும் ஒருமுறை பொத்தானை அழுத்தவும்.")

        if 'quiz_questions' in st.session_state:
            st.markdown("---")
            qs = st.session_state['quiz_questions']
            user_answers = {}
            
            with st.form("mock_test_form"):
                for idx, q in enumerate(qs):
                    st.markdown(f"**{idx+1}. {q['question']}** *(தலைப்பு: {q['topic']})*")
                    user_answers[idx] = st.radio(f"விடையைத் தேர்ந்தெடுக்கவும் ({idx+1}):", q['options'], key=f"q_{idx}", label_visibility="collapsed")
                    st.write("")
                
                submitted = st.form_submit_button("✅ விடைகளைச் சமர்ப்பி (Submit Test)")
                
            if submitted:
                elapsed = round(time.time() - st.session_state['quiz_start_time'], 1)
                score = 0
                weak_topics = []
                
                st.markdown(f"### 📊 தேர்வு முடிவுகள் (எடுத்த நேரம்: {elapsed} வினாடிகள்)")
                for idx, q in enumerate(qs):
                    if user_answers[idx] == q['answer']:
                        score += 1
                        st.success(f"**கேள்வி {idx+1}: சரி!** — {q['explanation']}")
                    else:
                        weak_topics.append(q['topic'])
                        st.error(f"**கேள்வி {idx+1}: தவறு!** (உங்கள் விடை: {user_answers[idx]} | சரியான விடை: **{q['answer']}**)\n\n💡 விளக்கம்: {q['explanation']}")
                
                st.metric("மொத்த மதிப்பெண்", f"{score} / {len(qs)}")
                
                if weak_topics:
                    new_weak = ", ".join(list(set(weak_topics)))
                    update_exam_data(curr_user, selected_exam, weak_areas=new_weak)
                    st.warning(f"🎯 **AI பலவீனக் கண்டறிதல்:** நீங்கள் **{new_weak}** ஆகிய தலைப்புகளில் கூடுதல் கவனம் செலுத்த வேண்டும். அடுத்த பாடத்தில் AI இதை உங்களுக்கு வலுவாக்கும்!")
                else:
                    update_exam_data(curr_user, selected_exam, weak_areas="")
                    if st.session_state['quiz_stage'] < 3:
                        next_stg = st.session_state['quiz_stage'] + 1
                        update_exam_data(curr_user, selected_exam, test_stage=next_stg)
                        st.balloons()
                        st.success(f"🎉 அற்புதம்! அனைத்துக் கேள்விகளுக்கும் சரியான விடை! நீங்கள் **நிலை {next_stg}**-க்குத் தகுதி பெற்றுவிட்டீர்கள்!")

# ==============================================================================
# TAB 4: தானியங்கி PDF நூலகம் (AUTO PREVIOUS PAPERS & BOOKS IN PDF)
# ==============================================================================
with tabs[3]:
    st.subheader("📚 தானியங்கி PDF நூலகம் (பழைய வினாத்தாள்கள் & குறிப்புகள்)")
    st.markdown("நீங்கள் தேட வேண்டாம் — AI ஆன்லைனில் இருந்து பழைய வினாத்தாள்கள் மற்றும் பாடக் குறிப்புகளை எடுத்து PDF புத்தகமாகச் சேமித்து வைக்கும்.")

    if user_exams:
        col_p1, col_p2 = st.columns(2)
        with col_p1:
            if st.button("📥 பழைய வினாத்தாள் தொகுப்பை உருவாக்கி PDF-ஆகச் சேமி"):
                with st.spinner("ஆன்லைனில் பழைய வினாத்தாள்களைத் தேடி தமிழ் PDF உருவாக்குகிறேன்..."):
                    web_q = search_online_tamil(f"{selected_exam} previous year question paper with answers")
                    prompt = f"""
                    Compile a comprehensive Previous Year Question Paper & Answer Bank for '{selected_exam}' based on:
                    {web_q}
                    Write strictly in clear Tamil (தமிழ்). Include 15 important previous year questions with detailed solutions and shortcut formulas.
                    """
                    pdf_text = ask_groq(client, prompt)
                    title = f"{selected_exam} - பழைய வினாத்தாள் தொகுப்பு ({datetime.now().strftime('%d-%m-%Y')})"
                    save_to_library(curr_user, selected_exam, title, pdf_text)
                    st.success("✅ பழைய வினாத்தாள் PDF உங்கள் நூலகத்தில் சேமிக்கப்பட்டது!")
                    st.rerun()

        with col_p2:
            if st.button("📘 முக்கிய சூத்திரங்கள் & குறிப்புகளை PDF-ஆகச் சேமி"):
                with st.spinner("முக்கியப் பாடக் குறிப்புகளைத் தொகுத்து PDF உருவாக்குகிறேன்..."):
                    prompt = f"""
                    Create a complete Quick-Revision Reference Book (Repeated Topics, Key Formulas, Important Dates/Articles) for '{selected_exam}'.
                    Write strictly in clear Tamil (தமிழ்). Make it structured and easy to revise before the exam.
                    """
                    pdf_text = ask_groq(client, prompt)
                    title = f"{selected_exam} - முக்கியக் குறிப்புகள் கையேடு ({datetime.now().strftime('%d-%m-%Y')})"
                    save_to_library(curr_user, selected_exam, title, pdf_text)
                    st.success("✅ பாடக் குறிப்புகள் PDF உங்கள் நூலகத்தில் சேமிக்கப்பட்டது!")
                    st.rerun()

        st.markdown("---")
        st.markdown("### 📂 உங்கள் சேமிக்கப்பட்ட PDF புத்தகங்கள்")
        docs = get_library_docs(curr_user, selected_exam)
        if not docs:
            st.info("இன்னும் PDF எதுவும் உருவாக்கப்படவில்லை. மேலே உள்ள பொத்தான்களை அழுத்தி உருவாக்கவும்.")
        else:
            for d_id, d_title, d_content, d_time in docs:
                with st.expander(f"📄 {d_title} (உருவாக்கப்பட்டது: {d_time})"):
                    pdf_bytes = create_tamil_pdf(d_title, d_content)
                    st.download_button(
                        label="⬇️ PDF பதிவிறக்கம் செய் (Download PDF)",
                        data=pdf_bytes,
                        file_name=f"{d_title}.pdf",
                        mime="application/pdf",
                        key=f"dl_{d_id}"
                    )
                    st.markdown(d_content)

# ==============================================================================
# TAB 5: குரல் குறிப்புகள் (VOICE TO TEXT NOTES)
# ==============================================================================
with tabs[4]:
    st.subheader("🎙️ பேசி குறிப்புகளைச் சேமியுங்கள்")
    audio_val = st.audio_input("மைக் பொத்தானை அழுத்திப் பேசுங்கள்")
    if audio_val and st.button("குரலை எழுத்தாக மாற்று"):
        with st.spinner("எழுத்தாக மாற்றுகிறேன்..."):
            trans = client.audio.transcriptions.create(
                file=("audio.wav", audio_val.read()),
                model="whisper-large-v3-turbo",
                response_format="text"
            )
            st.session_state['voice_note'] = trans
            
    n_txt = st.text_area("குறிப்புகள்:", value=st.session_state.get('voice_note', ''))
    if st.button("💾 குறிப்பைச் சேமி"):
        if n_txt:
            save_note(curr_user, selected_exam, n_txt)
            st.success("சேமிக்கப்பட்டது!")
            
    for nc, nt in get_notes(curr_user, selected_exam):
        st.info(f"**[{nt}]** {nc}")

# ==============================================================================
# TAB 6: அதிவேக மொழி கற்றல் (AUDIO + PRONUNCIATION + ROLEPLAY)
# ==============================================================================
with tabs[5]:
    st.subheader("🗣️ அதிவேக மொழி கற்றல் (கேட்டல் + பேசுதல் + உரையாடல்)")
    
    lang_map = {
        "ஆங்கிலம் (Spoken English)": "en",
        "இந்தி (Hindi)": "hi",
        "பிரெஞ்சு (French)": "fr",
        "ஜெர்மன் (German)": "de",
        "ஜப்பானிய மொழி (Japanese)": "ja"
    }
    
    col_l1, col_l2 = st.columns(2)
    with col_l1:
        chosen_lang_label = st.selectbox("கற்க விரும்பும் மொழி:", list(lang_map.keys()))
        lang_code = lang_map[chosen_lang_label]
    with col_l2:
        situation = st.selectbox("பயிற்சிச் சூழ்நிலை:", [
            "அன்றாட வாழ்த்துக்கள் & அறிமுகம்",
            "கடையில் பொருட்கள் வாங்குவது",
            "அலுவலகம் & நேர்காணல் (Interview)",
            "பயணம் & வழி கேட்பது"
        ])
        
    if st.button("🎧 இன்றைய பேச்சுப் பயிற்சியைத் தொடங்கு"):
        with st.spinner("பாடம் மற்றும் ஒலி வடிவம் (Audio) தயாராகிறது..."):
            prompt = f"""
            Teach 5 essential daily-use sentences in '{chosen_lang_label}' for the situation: '{situation}' to a Tamil speaker.
            Explain strictly in clear Tamil (தமிழ்).
            Also provide ONE key practice sentence on the very last line prefixed strictly with 'PRACTICE_SENTENCE: ' (in {chosen_lang_label} script only).
            """
            l_out = ask_groq(client, prompt)
            st.session_state['lang_lesson'] = l_out
            
            practice_line = ""
            for line in l_out.splitlines():
                if "PRACTICE_SENTENCE:" in line:
                    practice_line = line.split("PRACTICE_SENTENCE:")[1].strip()
            st.session_state['practice_sentence'] = practice_line

    if 'lang_lesson' in st.session_state:
        st.markdown(st.session_state['lang_lesson'])
        
    p_sent = st.session_state.get('practice_sentence', '')
    if p_sent:
        st.markdown("---")
        st.markdown("### 🔊 உச்சரிப்பைக் கேட்டு நீங்களும் பேசிப் பாருங்கள்:")
        st.info(f"**பயிற்சி வாக்கியம்:** {p_sent}")
        
        try:
            tts = gTTS(text=p_sent, lang=lang_code)
            audio_fp = BytesIO()
            tts.write_to_fp(audio_fp)
            st.audio(audio_fp.getvalue(), format="audio/mp3")
        except Exception:
            pass
            
        spoken_audio = st.audio_input("🎤 மேலே உள்ள வாக்கியத்தை நீங்களும் பேசிப் பாருங்கள்:")
        if spoken_audio and st.button("✅ என் உச்சரிப்பைச் சரிபார்"):
            with st.spinner("உங்கள் உச்சரிப்பை AI ஆய்வு செய்கிறது..."):
                user_spoken = client.audio.transcriptions.create(
                    file=("speech.wav", spoken_audio.read()),
                    model="whisper-large-v3-turbo",
                    response_format="text"
                )
                eval_prompt = f"""
                Target sentence in {chosen_lang_label}: "{p_sent}"
                What the Tamil student actually spoke: "{user_spoken}"
                Evaluate the student's pronunciation and accuracy in friendly, encouraging Tamil (தமிழ்). Give a score out of 10 and explain how to improve if needed.
                """
                feedback = ask_groq(client, eval_prompt)
                st.write(f"**நீங்கள் பேசியது:** {user_spoken}")
                st.success(feedback)
