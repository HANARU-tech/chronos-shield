"""
ZHANG Telegram bot - GitHub Actions cloud-cycle edition.

This is a bounded, one-shot version of the local Zhang bot. Each run:
- reads pending Telegram messages,
- handles commands (image, video, SaaS offer, agent creation, normal chat),
- sends a proactive status/idea message,
- exits cleanly so GitHub Actions can run it again on schedule.

All credentials come from environment variables / GitHub Actions secrets.
"""

import base64
import json
import os
import re
import sqlite3
import subprocess
import sys
import urllib.parse
from datetime import datetime

try:
    import requests
except ImportError:
    sys.exit("The 'requests' library is required.")

from trial_manager import check_user_access, PAYMENT_LINK

AGENT_NAME = "ZHANG"
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
CHAT_ID = os.environ.get("CHAT_ID", "").strip()
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "").strip()
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", os.environ.get("GH_TOKEN", "")).strip()
GITHUB_REPO = os.environ.get("GITHUB_REPO", "HANARU-tech/cloud-jarvis").strip()

TG_API = "https://api.telegram.org/bot" + TELEGRAM_TOKEN
GROQ_CHAT = "https://api.groq.com/openai/v1/chat/completions"
GROQ_TTS = "https://api.groq.com/openai/v1/audio/speech"
GROQ_MODELS = "https://api.groq.com/openai/v1/models"
IMG_GEN_HOST = "https://image.pollinations.ai/prompt/"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
AGENTS_DIR = os.path.join(BASE_DIR, "agents")
OUTPUT_DIR = os.path.join(BASE_DIR, "agency_outputs")
DB_FILE = os.path.join(BASE_DIR, "zhang_lifetime_memory.db")
OFFSET_FILE = os.path.join(OUTPUT_DIR, "zhang_offset.txt")
os.makedirs(AGENTS_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

ACTIVE_MODEL = "llama-3.3-70b-versatile"
PENDING_OFFER = None


def init_db():
    conn = sqlite3.connect(DB_FILE)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS chat_logs "
        "(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, role TEXT, content TEXT)"
    )
    conn.commit()
    conn.close()


def save_chat_db(role, content):
    conn = sqlite3.connect(DB_FILE)
    conn.execute(
        "INSERT INTO chat_logs (ts, role, content) VALUES (?, ?, ?)",
        (datetime.now().strftime("%Y-%m-%d %H:%M"), role, content),
    )
    conn.commit()
    conn.close()


def recent_history(limit=10):
    conn = sqlite3.connect(DB_FILE)
    rows = conn.execute(
        "SELECT role, content FROM chat_logs ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()[::-1]
    conn.close()
    return [{"role": role, "content": content} for role, content in rows]


def load_offset():
    try:
        with open(OFFSET_FILE, "r", encoding="utf-8") as fh:
            return int(fh.read().strip())
    except (OSError, ValueError):
        return 0


def save_offset(offset):
    with open(OFFSET_FILE, "w", encoding="utf-8") as fh:
        fh.write(str(offset))


def send_message(cid, text):
    if not text:
        return
    for i in range(0, len(text), 3800):
        try:
            requests.post(
                TG_API + "/sendMessage",
                data={"chat_id": cid, "text": text[i:i + 3800]},
                timeout=15,
            )
        except Exception as exc:
            print("send_message error:", exc)


def send_photo(cid, path, caption="Visual Ready"):
    if os.path.exists(path):
        with open(path, "rb") as fh:
            requests.post(
                TG_API + "/sendPhoto",
                data={"chat_id": cid, "caption": caption[:900]},
                files={"photo": fh},
                timeout=30,
            )


def send_video(cid, path, caption="MP4 Video Ready"):
    if os.path.exists(path):
        with open(path, "rb") as fh:
            requests.post(
                TG_API + "/sendVideo",
                data={"chat_id": cid, "caption": caption[:900]},
                files={"video": fh},
                timeout=60,
            )


def send_doc(cid, path, caption="File Ready"):
    if os.path.exists(path):
        with open(path, "rb") as fh:
            requests.post(
                TG_API + "/sendDocument",
                data={"chat_id": cid, "caption": caption[:900]},
                files={"document": fh},
                timeout=30,
            )


def send_voice(cid, text_en):
    clean = re.sub(r"[^a-zA-Z0-9\s.,!?\[\]-]", "", text_en)[:260]
    if not clean or not GROQ_API_KEY:
        return
    wav_path = os.path.join(OUTPUT_DIR, "voice_reply.wav")
    try:
        response = requests.post(
            GROQ_TTS,
            headers={"Authorization": "Bearer " + GROQ_API_KEY, "Content-Type": "application/json"},
            json={
                "model": "canopylabs/orpheus-v1-english",
                "input": clean,
                "voice": "troy",
                "response_format": "wav",
            },
            timeout=20,
        )
        if response.status_code != 200:
            return
        with open(wav_path, "wb") as fh:
            fh.write(response.content)
        with open(wav_path, "rb") as fh:
            requests.post(TG_API + "/sendVoice", data={"chat_id": cid}, files={"voice": fh}, timeout=20)
    except Exception as exc:
        print("send_voice notice:", exc)


def resolve_model():
    global ACTIVE_MODEL
    if not GROQ_API_KEY:
        return ACTIVE_MODEL
    try:
        response = requests.get(
            GROQ_MODELS, headers={"Authorization": "Bearer " + GROQ_API_KEY}, timeout=10
        ).json()
        models = [
            m["id"] for m in response.get("data", [])
            if "whisper" not in m["id"] and "orpheus" not in m["id"] and "guard" not in m["id"]
        ]
        for preferred in ["llama-3.3-70b-versatile", "openai/gpt-oss-120b", "llama3-70b-8192"]:
            if preferred in models:
                ACTIVE_MODEL = preferred
                return preferred
        if models:
            ACTIVE_MODEL = models[0]
    except Exception as exc:
        print("resolve_model notice:", exc)
    return ACTIVE_MODEL


def ask_llm(messages):
    if not GROQ_API_KEY:
        return "AI Engine Notice: GROQ_API_KEY secret is not configured."
    try:
        response = requests.post(
            GROQ_CHAT,
            headers={"Authorization": "Bearer " + GROQ_API_KEY, "Content-Type": "application/json"},
            json={"model": ACTIVE_MODEL, "messages": messages, "temperature": 0.6},
            timeout=45,
        ).json()
        return response["choices"][0]["message"]["content"]
    except Exception as exc:
        return f"AI Engine Notice: {exc}"


def generate_image_file(prompt, out_name="latest_visual.jpg"):
    eng_prompt = ask_llm([
        {"role": "user", "content": "Translate into a vivid English AI image prompt (max 15 words, no quotes): " + prompt}
    ])
    url = IMG_GEN_HOST + urllib.parse.quote(eng_prompt) + "?width=1024&height=1024&nologo=true"
    try:
        response = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=45)
    except Exception as exc:
        print("image generation notice:", exc)
        return None
    path = os.path.join(OUTPUT_DIR, out_name)
    if response.status_code == 200 and len(response.content) > 1000:
        with open(path, "wb") as fh:
            fh.write(response.content)
        return path
    return None


def publish_github_demo(slug, html_code):
    if not GITHUB_TOKEN:
        return None
    clean = re.sub(r"[^a-z0-9-]", "", slug.lower())[:20] or "app-demo"
    gh_api = "https://api.github.com/repos/" + GITHUB_REPO + "/contents/demos/" + clean + ".html"
    headers = {"Authorization": "Bearer " + GITHUB_TOKEN, "Accept": "application/vnd.github+json"}
    try:
        existing = requests.get(gh_api, headers=headers, timeout=15)
        payload = {
            "message": "Deploy live demo",
            "content": base64.b64encode(html_code.encode("utf-8")).decode("utf-8"),
        }
        if existing.status_code == 200:
            payload["sha"] = existing.json().get("sha")
        result = requests.put(gh_api, headers=headers, json=payload, timeout=20)
        if result.status_code in (200, 201):
            return "https://" + GITHUB_REPO.split("/")[0] + ".github.io/" + GITHUB_REPO.split("/")[1] + "/demos/" + clean + ".html"
    except Exception as exc:
        print("publish_github_demo notice:", exc)
    return None


def execute_offer(cid, offer_text):
    send_message(cid, "Permission Granted! KAREN aur ULTRON working SaaS/Website, Live Link, aur Client Chat Kit bana rahe hain...")
    html = ask_llm([
        {"role": "user", "content": "Build a complete, interactive, modern single-file HTML5/CSS3/JS web app for this offer (return ONLY HTML starting with <!DOCTYPE html>):\n" + offer_text}
    ]).replace("```html", "").replace("```", "").strip()
    out_html = os.path.join(OUTPUT_DIR, "autonomous_product.html")
    with open(out_html, "w", encoding="utf-8") as fh:
        fh.write(html)
    live_url = publish_github_demo("auto-offer", html)
    send_doc(cid, out_html, "Complete Autonomous Web App Ready!")
    if live_url:
        send_message(cid, "Live Client Demo Link:\n" + live_url)
    send_voice(cid, "[confident] Boss, your product, live link, and client handling kit are ready on Telegram.")


def build_real_mp4_video(topic, cid):
    send_message(cid, "KAREN & ULTRON: Real MP4 Video bana rahe hain: " + topic)
    ts = datetime.now().strftime("%H%M%S")
    mp4_path = os.path.join(OUTPUT_DIR, "video_" + ts + ".mp4")
    aud_path = os.path.join(OUTPUT_DIR, "temp_vo.wav")
    vo_script = ask_llm([
        {"role": "user", "content": "Write a punchy, exciting 3-sentence English voiceover (max 45 words, plain text only) for a video about: " + topic}
    ])
    caption = ask_llm([
        {"role": "user", "content": "Write a short Hinglish Instagram/YouTube caption with 6 hashtags for: " + topic}
    ])
    img1 = generate_image_file("cinematic vertical futuristic cyber tech scene 1, " + topic, "f1.jpg")
    img2 = generate_image_file("cinematic vertical glowing AI digital wealth scene 2, " + topic, "f2.jpg")
    if not img1 or not img2:
        send_message(cid, "Image server busy tha, next cycle mein dubara try karein.")
        return
    clean_vo = re.sub(r"[^a-zA-Z0-9\s.,!?]", "", vo_script)[:320]
    if GROQ_API_KEY:
        try:
            vr = requests.post(
                GROQ_TTS,
                headers={"Authorization": "Bearer " + GROQ_API_KEY, "Content-Type": "application/json"},
                json={"model": "canopylabs/orpheus-v1-english", "input": clean_vo, "voice": "troy", "response_format": "wav"},
                timeout=20,
            )
            if vr.status_code == 200:
                with open(aud_path, "wb") as fh:
                    fh.write(vr.content)
        except Exception as exc:
            print("video voice notice:", exc)
    if not os.path.exists(aud_path):
        send_message(cid, "Voice generation unavailable is cycle mein; video skip kiya gaya.")
        return
    scenes = os.path.join(OUTPUT_DIR, "scenes.txt")
    with open(scenes, "w", encoding="utf-8") as fh:
        fh.write("file 'f1.jpg'\nduration 4\nfile 'f2.jpg'\nduration 5\nfile 'f2.jpg'\n")
    cmd = [
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", scenes, "-i", aud_path,
        "-vf", "scale=720:1280:force_original_aspect_ratio=decrease,pad=720:1280:(ow-iw)/2:(oh-ih)/2",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", mp4_path,
    ]
    try:
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    except Exception as exc:
        print("ffmpeg notice:", exc)
    if os.path.exists(mp4_path) and os.path.getsize(mp4_path) > 5000:
        send_video(cid, mp4_path, "Ready MP4 Video: " + topic[:60])
        send_message(cid, "CAPTION & HASHTAGS:\n\n" + caption)
        send_voice(cid, "[cheerful] Boss, your multi-scene MP4 video is ready and sent on Telegram!")
    else:
        send_message(cid, "FFmpeg render issue aaya, next cycle mein dubara try karein.")


def handle_message(cid, txt, user_id=None):
    global PENDING_OFFER
    uid = str(user_id or cid)
    low = txt.lower().strip()

    # --- Trial / access gate (3-day free trial per user) ---
    allowed, access_msg, is_new = check_user_access(uid, cid)
    if is_new:
        send_message(cid, "🎁 " + access_msg)
    if not allowed:
        send_message(cid, "⛔ " + access_msg)
        return

    save_chat_db("user", f"[{uid}] {txt}")

    if PENDING_OFFER and low in ["haan", "ha", "yes", "ok", "karo", "shuru karo", "banado", "bana do"]:
        offer = PENDING_OFFER
        PENDING_OFFER = None
        execute_offer(cid, offer)
        return

    if any(k in low for k in ["saare video", "sare video", "gallery", "banaye hue", "purane video", "files dikhao"]):
        files = os.listdir(OUTPUT_DIR)
        videos = [f for f in files if f.endswith(".mp4")]
        images = [f for f in files if f.endswith(".jpg")]
        send_message(cid, "AGENCY GALLERY: " + str(len(videos)) + " Videos aur " + str(len(images)) + " Images mili hain.")
        for video in videos[-3:]:
            send_video(cid, os.path.join(OUTPUT_DIR, video), "Saved Video: " + video)
        for image in images[-3:]:
            send_photo(cid, os.path.join(OUTPUT_DIR, image), "Saved Image: " + image)
        return

    if any(k in low for k in ["video", "reel", "mp4"]):
        build_real_mp4_video(txt, cid)
        return

    if any(k in low for k in ["image", "photo", "logo", "picture", "tasveer"]):
        send_message(cid, "KAREN Studio visual taiyar kar rahi hai...")
        path = generate_image_file(txt, "img_" + datetime.now().strftime("%H%M%S") + ".jpg")
        if path:
            send_photo(cid, path, "Visual Ready: " + txt[:80])
            send_voice(cid, "[cheerful] Boss, your image is ready on Telegram.")
        else:
            send_message(cid, "Visual server busy tha, next cycle mein dubara try karein.")
        return

    if any(k in low for k in ["saas", "gaas", "website", "web app", "landing page"]):
        execute_offer(cid, txt)
        return

    if any(k in low for k in ["agent bana", "naya agent", "ek or agent", "ek aur agent"]):
        name = ask_llm([{"role": "user", "content": "Give a 1-word uppercase agent codename for: " + txt}]).strip().split()[0]
        code = ask_llm([
            {"role": "user", "content": "Write a standalone Python script for agent " + name + " to do: " + txt + ". Return ONLY Python code."}
        ]).replace("```python", "").replace("```", "").strip()
        path = os.path.join(AGENTS_DIR, name.lower() + ".py")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(code)
        send_message(cid, "Naya Autonomous Agent [" + name.upper() + "] ban gaya hai (" + path + ") aur Avengers HQ mein jud gaya hai!")
        send_voice(cid, "[excited] Boss, new agent " + name + " has been created and added to our team.")
        return

    system_prompt = (
        "Tum " + AGENT_NAME + " ho—Boss ke ultra-intelligent AI Co-Founder. "
        "Boss se smart Hinglish mein bullet points ke saath baat karo."
    )
    reply = ask_llm([{"role": "system", "content": system_prompt}] + recent_history() + [{"role": "user", "content": txt}])
    save_chat_db("assistant", reply)
    send_message(cid, reply)
    voice_summary = ask_llm([
        {"role": "user", "content": "Summarize in 1 short English sentence with [confident] tag: " + reply[:400]}
    ])
    send_voice(cid, voice_summary)


def proactive_cycle(cid):
    global PENDING_OFFER
    prompt = (
        "Tum ZHANG ho—Boss ke Autonomous AI Co-Founder. Ek real, profitable Micro-SaaS, "
        "AI Automation, ya Freelance service idea pitch karo. Hinglish mein likho: "
        "1. Idea Kya Hai, 2. Estimated Profit, 3. Client Strategy, 4. End mein poochho: "
        "Boss, kya main abhi iska working app, live link, aur client sales kit banaun? (Sirf Haan likhein)"
    )
    pitch = ask_llm([{"role": "user", "content": prompt}])
    PENDING_OFFER = pitch
    send_message(cid, "ZHANG PROACTIVE BUSINESS IDEA:\n\n" + pitch)
    send_voice(cid, "[excited] Boss, I have a profitable idea ready. Just say yes and I will build the complete app and sales kit!")


def main():
    init_db()
    if not TELEGRAM_TOKEN or not CHAT_ID:
        sys.exit("Missing required secrets: TELEGRAM_TOKEN and CHAT_ID must be configured.")

    resolve_model()
    print("ZHANG cloud cycle online (model: " + ACTIVE_MODEL + ")")

    offset = load_offset()
    try:
        response = requests.get(
            TG_API + "/getUpdates",
            params={"timeout": 10, "offset": offset, "allowed_updates": ["message"]},
            timeout=20,
        ).json()
        for update in response.get("result", []):
            offset = update["update_id"] + 1
            message = update.get("message", {})
            cid = str(message.get("chat", {}).get("id", ""))
            text = message.get("text", "").strip()
            user_id = str(message.get("from", {}).get("id", cid))
            if text and cid:
                # Only respond to the configured owner CHAT_ID if set; otherwise allow the sender.
                if CHAT_ID and cid != CHAT_ID:
                    # Still track access for unknown chats but don't leak bot behavior.
                    allowed, access_msg, is_new = check_user_access(user_id, cid)
                    if is_new:
                        send_message(cid, "🎁 " + access_msg)
                    if not allowed:
                        send_message(cid, "⛔ " + access_msg)
                    else:
                        send_message(cid, "This Zhang bot is configured for the owner's chat only.")
                    continue
                print("Boss:", text)
                handle_message(cid, text, user_id=user_id)
        save_offset(offset)
    except Exception as exc:
        print("Telegram poll notice:", exc)

    proactive_cycle(CHAT_ID)
    print("ZHANG cloud cycle complete.")


if __name__ == "__main__":
    main()
