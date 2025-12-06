from fastapi import FastAPI, Request
import requests
import json
import openai
import gspread
from oauth2client.service_account import ServiceAccountCredentials
from datetime import datetime

app = FastAPI()

# ----------------------------------------
# CONFIG (these will be environment variables on Render)
# ----------------------------------------
import os
WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN")
PHONE_NUMBER_ID = os.getenv("PHONE_NUMBER_ID")
openai.api_key = os.getenv("OPENAI_API_KEY")

# ----------------------------------------
# GOOGLE SHEETS CONNECTION
# ----------------------------------------
scope = [
    "https://spreadsheets.google.com/feeds",
    "https://www.googleapis.com/auth/drive"
]

creds = ServiceAccountCredentials.from_json_keyfile_name(
    "service_account.json", scope
)
client = gspread.authorize(creds)

sheet = client.open("ADAMO_DATABASE")
users_sheet = sheet.worksheet("Users")
trace_sheet = sheet.worksheet("TraceLogs")
credit_sheet = sheet.worksheet("CreditRequests")
drone_sheet = sheet.worksheet("DroneRequests")

# ----------------------------------------
# SEND WHATSAPP MESSAGE
# ----------------------------------------
def send_whatsapp(to, text):
    url = f"https://graph.facebook.com/v17.0/{PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json"
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "text": {"body": text}
    }
    requests.post(url, headers=headers, json=payload)

# ----------------------------------------
# IA RESPONSE
# ----------------------------------------
def ai_answer(prompt):
    completion = openai.ChatCompletion.create(
        model="gpt-3.5-turbo",
        messages=[
            {
                "role": "system",
                "content": (
                    "Tu es ADAMO, un conseiller agricole ivoirien. "
                    "Tu t'adresses à des producteurs peu alphabétisés. "
                    "Réponds en français simple, en 2 phrases maximum."
                )
            },
            {"role": "user", "content": prompt}
        ]
    )
    return completion.choices[0].message["content"]

# ----------------------------------------
# POST WEBHOOK
# ----------------------------------------
@app.post("/webhook")
async def webhook(request: Request):
    data = await request.json()

    try:
        entry = data["entry"][0]["changes"][0]["value"]["messages"][0]
        sender = entry["from"]
        msg_type = entry["type"]
    except Exception:
        return {"status": "ignored"}

    if msg_type == "text":
        text = entry["text"]["body"].lower()

        if text in ["bonjour", "salut", "hello"]:
            send_whatsapp(
                sender,
                "Bonjour 👋, je suis *ADAMO*, ton compagnon agricole.\n"
                "Dans quelle filière travailles-tu ?\n"
                "1️⃣ Cacao\n2️⃣ Riz\n3️⃣ Manioc\n4️⃣ Hévéa\n5️⃣ Anacarde"
            )
            return {"status": "ok"}

        if any(word in text for word in ["récolté", "semé", "planté", "traité"]):
            trace_sheet.append_row([
                sender,
                str(datetime.now()),
                "",
                "",
                "",
                "",
                "",
                "",
                text,
                "",
                ""
            ])
            send_whatsapp(sender, "👍 Activité enregistrée dans ta traçabilité.")
            return {"status": "ok"}

        if "crédit" in text or "credit" in text:
            credit_sheet.append_row([
                sender,
                str(datetime.now()),
                "",
                "",
                "",
                "",
                text
            ])
            send_whatsapp(sender, "📄 Ta demande de crédit est enregistrée.")
            return {"status": "ok"}

        if "drone" in text:
            drone_sheet.append_row([
                sender,
                str(datetime.now()),
                "",
                "",
                "",
                "",
                text
            ])
            send_whatsapp(sender, "🛩️ Demande de drone enregistrée.")
            return {"status": "ok"}

        reply = ai_answer(text)
        send_whatsapp(sender, reply)
        return {"status": "ok"}

    return {"status": "ignored"}

# ----------------------------------------
# VERIFY WEBHOOK (GET)
# ----------------------------------------
@app.get("/webhook")
async def verify(request: Request):
    params = request.query_params
    if params.get("hub.verify_token") == "adamo_token":
        return params.get("hub.challenge")
    return "Invalid token"
