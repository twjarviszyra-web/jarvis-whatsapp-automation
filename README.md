A WhatsApp-based bot that listens to incoming messages and replies automatically.
It is designed to integrate with Jarvis, allowing conversational control, smart responses, and task delegation through WhatsApp.

This project focuses on message handling and AI routing, not system-level command execution.

✨ What This Bot Does

💬 Auto-replies to WhatsApp messages

🤝 Connects directly with Jarvis

🧠 Forwards queries to Jarvis AI

📩 Returns Jarvis responses back to WhatsApp

🔄 Supports real-time conversations

🔐 Authorized-user filtering

📜 Conversation logging

⚙️ Configurable behavior via JSON / env files

🚀 Lightweight and fast

🔧 How It Works

Listens for incoming WhatsApp messages.

Validates the sender.

Sends the message to Jarvis.

Receives the response from Jarvis.

Replies instantly on WhatsApp.

📦 Setup
git clone https://github.com/twjarviszyra-web/jarvis-whatsapp-automation.git
cd jarvis-whatsapp-automation
pip install -r requirements.txt

▶️ Running the Bot
python main.py


Once running, the bot will automatically respond to new messages.

🔐 Important Note

This bot is intended for personal use and private automation only.

Configure allowed numbers.

Do not expose credentials.

Respect WhatsApp’s terms of service.

Use responsibly.

🧩 Jarvis Integration

The controller acts as a communication bridge between WhatsApp and Jarvis.

Jarvis handles:

Natural language understanding

Task planning

Decision making

External tool usage

The WhatsApp bot only focuses on message transport and delivery.

🛠 Configuration

Edit:

config.json

.env

jarvis_settings.json

to customize access control and behavior.
