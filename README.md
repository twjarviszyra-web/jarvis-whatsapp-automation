<h1 align="center">🤖 Jarvis WhatsApp Automation & AI GUI</h1>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.8%2B-blue?style=for-the-badge&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Windows-.EXE_Available-success?style=for-the-badge&logo=windows&logoColor=white" alt="Windows EXE">
  <img src="https://img.shields.io/badge/AI-GROQ_API-F56565?style=for-the-badge" alt="GROQ API">
  <img src="https://img.shields.io/badge/GUI-Tkinter%20%2F%20CustomTkinter-8A2BE2?style=for-the-badge" alt="GUI">
</p>

<p align="center">
  <b>A powerful, GUI-based WhatsApp bot that listens to incoming messages and replies automatically.</b><br>
  <i>Designed to integrate with Jarvis for conversational control, smart responses, and task delegation through WhatsApp.</i>
</p>

---

## ✨ What This Bot Does & New Features

Unlike previous CLI-only bots, this version features a beautiful **Graphical User Interface (GUI) with active, real-time logging** making it incredibly easy to understand, monitor, and customize!

* 🖥️ **Interactive GUI with Active Logs:** Monitor all incoming messages and outgoing AI responses in real-time through a clean visual interface.
* ⚡ **Plug-and-Play `.exe` Release:** No coding required for end-users! Just run the executable, add your API key, scan the QR code, and you are ready to go.
* 🧠 **Powered by GROQ API:** Lightning-fast AI responses powered by your own Groq API key.
* 🎭 **Customizable System Prompts:** Easily dictate exactly *how* the AI should act (e.g., "Act as Jarvis, be polite and concise") for highly personalized replies.
* 💬 **Auto-Replies & Smart Routing:** Connects directly with Jarvis, forwarding queries to the AI and returning responses instantly on WhatsApp.
* 🔐 **Authorized-User Filtering:** Strictly control who the bot is allowed to talk to.
* ⚙️ **Configurable Behavior:** Easily manage settings via `.env` or JSON files.

*(Note: This project focuses on message handling and AI routing, not system-level command execution directly).*

---

## 🔧 How It Works

1. **Listens:** Detects incoming WhatsApp messages.
2. **Validates:** Checks if the sender is an authorized user.
3. **Processes:** Sends the message context to the **GROQ AI** / Jarvis backend.
4. **Responds:** Receives the AI's intelligent response.
5. **Replies:** Instantly sends the reply back to the user on WhatsApp.

---

## 🚀 Installation & Setup

You can run this project in two ways: using the simple `.exe` file (for standard Windows users) or running the Python source code directly (for developers).

### Method 1: The Easy Way (Using the `.exe` Release)
1. Go to the **[Releases](../../releases)** section of this repository and download the latest `.exe` file.
2. Run the application.
3. Enter your **GROQ API Key** and your **System Prompt** directly in the GUI settings or `.env` file.
4. Scan the WhatsApp QR code that appears.
5. You're done! The bot will now actively reply to authorized messages.

### Method 2: For Developers (Python Source)

**1. Clone the repository:**
```bash
git clone https://github.com/twjarviszyra-web/jarvis-whatsapp-automation.git
cd jarvis-whatsapp-automation
