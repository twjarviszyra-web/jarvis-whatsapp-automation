import sys
import os
import json
import threading
import subprocess
import requests
import qrcode
import shutil
import io
import time
from flask import Flask, request
from groq import Groq

from PyQt5.QtWidgets import (QApplication, QMainWindow, QTextEdit, QStackedWidget, QWidget, QLineEdit, 
                             QGridLayout, QVBoxLayout, QHBoxLayout, QPushButton, QFrame, QLabel, 
                             QSizePolicy, QScrollBar, QDialog, QFormLayout, QDialogButtonBox, 
                             QTabWidget, QListWidget, QListWidgetItem, QMessageBox)
from PyQt5.QtGui import (QIcon, QPainter, QMovie, QColor, QTextCharFormat, QFont, QPixmap, QTextBlockFormat, QImage)
from PyQt5.QtCore import Qt, QSize, QTimer, pyqtSignal, QObject, QThread

# ==========================================================================================
# ⚙️ GLOBAL CONFIG
# ==========================================================================================

CONFIG_FILE = "config.json"
MEMORY_FILE = "memory.json"
NODE_API = "http://localhost:3080"
FLASK_PORT = 5000

DEFAULT_CONFIG = {
    "GROQ_API_KEY": "",
    "USER_PROMPT": "Be concise and helpful.",
    "CONTACTS": [] 
}

current_dir = os.getcwd()
GraphicsDirPath = rf"{current_dir}\Frontend\Graphics"

def GraphicsPath(Filename):
    path = os.path.join(GraphicsDirPath, Filename)
    if not os.path.exists(path):
        return "" # Handle missing gracefully or return placeholder
    return path

# ==========================================================================================
# 🧩 BACKEND WORKERS & LOGIC
# ==========================================================================================

class FlaskWorker(QThread):
    """
    Runs the Flask server in a separate thread.
    Emits signals to the GUI when requests come in.
    """
    # Signals must be defined on the class
    sig_status_update = pyqtSignal(dict)
    sig_new_message = pyqtSignal(dict) # {sender, text}

    def __init__(self):
        super().__init__()
        self.app = Flask(__name__)
        
        # Define routes inside __init__ to bind to *this* instance
        @self.app.route("/update_status", methods=["POST"])
        def update_status():
            self.sig_status_update.emit(request.json)
            return {"status": "ok"}

        @self.app.route("/incoming", methods=["POST"])
        def incoming():
            data = request.json
            self.sig_new_message.emit(data)
            return {"status": "queued"}

    def run(self):
        # Run Flask without the reloader to avoid thread issues
        self.app.run(port=FLASK_PORT, use_reloader=False)

class BotController(QObject):
    """
    Manages the 'Brain' of the bot: Node process, AI Logic, Configuration.
    Living on the main thread (mostly) but launching threads for heavy lifting.
    """
    sig_log = pyqtSignal(str, str) # source, message
    sig_qr_ready = pyqtSignal(object) # QPixmap
    sig_status_change = pyqtSignal(str) # "online", "disconnected", "scan_qr"

    def __init__(self):
        super().__init__()
        self.config = self.load_config()
        self.groq_client = None
        self.node_proc = None
        self.init_groq()

    def load_config(self):
        if not os.path.exists(CONFIG_FILE): return DEFAULT_CONFIG
        try:
            with open(CONFIG_FILE, "r", encoding='utf-8') as f: 
                data = json.load(f)
                if "CONTACTS" not in data: data["CONTACTS"] = []
                return data
        except: return DEFAULT_CONFIG

    def save_config(self):
        with open(CONFIG_FILE, "w", encoding='utf-8') as f: 
            json.dump(self.config, f, indent=4)
        self.init_groq()

    def init_groq(self):
        key = self.config.get("GROQ_API_KEY", "")
        if key:
            self.groq_client = Groq(api_key=key)
            self.sig_log.emit("SYS", "Groq Client Initialized")
        else:
            self.groq_client = None
            self.sig_log.emit("SYS", "No Groq API Key found")

    def start_node(self):
        threading.Thread(target=self._run_node_thread, daemon=True).start()

    def _run_node_thread(self):
        # Kill existing
        subprocess.call("taskkill /F /IM node.exe", shell=True, stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
        
        self.sig_log.emit("SYS", "Starting Node.js Bridge...")
        self.node_proc = subprocess.Popen(
            ["node", "index.js"], 
            cwd=current_dir, 
            shell=True,
            stdout=subprocess.PIPE, 
            stderr=subprocess.PIPE
        )
        # We could read stdout here but Flask handles the status updates usually

    def logout_and_reset(self):
        # 1. Kill Node
        subprocess.call("taskkill /F /IM node.exe", shell=True)
        self.node_proc = None
        time.sleep(1)

        # 2. Delete Auth
        if os.path.exists("auth"):
            try:
                shutil.rmtree("auth")
                self.sig_log.emit("SYS", "Session files deleted.")
            except Exception as e:
                self.sig_log.emit("ERR", f"Delete Auth Failed: {e}")

        # 3. Restart
        self.start_node()

    def handle_status(self, data):
        status = data.get("status")
        if status == "scan_qr":
            self.sig_status_change.emit("scan_qr")
            qr_data = data.get("qr_code")
            self.generate_qr_pixmap(qr_data)
        elif status == "connected":
            self.sig_status_change.emit("online")
            user = data.get("user", "Unknown")
            self.sig_log.emit("SYS", f"Connected as {user}")
        elif status == "disconnected":
            self.sig_status_change.emit("disconnected")

    def generate_qr_pixmap(self, data):
        qr = qrcode.QRCode(border=1)
        qr.add_data(data)
        qr.make(fit=True)
        img = qr.make_image(fill_color="cyan", back_color="black")
        
        # Convert PIL to QPixmap
        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        qimg = QImage.fromData(buffer.getvalue())
        pixmap = QPixmap.fromImage(qimg)
        self.sig_qr_ready.emit(pixmap)

    def process_incoming(self, data):
        sender = data.get("sender")
        text = data.get("text")
        self.sig_log.emit(f"MSG [{sender}]", text)
        
        threading.Thread(target=self._ai_reply_thread, args=(data,), daemon=True).start()

    def _ai_reply_thread(self, data):
        if not self.groq_client: return

        chat_id = data.get("chat_id")
        text = data.get("text")
        sender = data.get("sender")

        # 1. Check Contact Instructions
        contact_ins = ""
        for c in self.config["CONTACTS"]:
            if c["number"] in sender:
                contact_ins = f"Important: You are talking to {c['name']}. {c['instruction']}"
                self.sig_log.emit("AI", f"Identified Contact: {c['name']}")
                break
        
        # 2. History
        history = []
        try:
            if os.path.exists(MEMORY_FILE):
                with open(MEMORY_FILE, "r", encoding='utf-8') as f:
                    mem = json.load(f)
                    history = mem.get(chat_id, [])[-6:]
        except: pass

        # 3. Construct Messages
        system_prompt = f"""
        You are Jarvis, a personal assistant handling WhatsApp.
        Configuration: {self.config.get('USER_PROMPT', '')}
        {contact_ins}
        Keep replies concise (under 2 sentences) and professional yet cool.
        """
        
        msgs = [{"role": "system", "content": system_prompt}]
        for m in history: msgs.append({"role": m["role"], "content": m["text"]})
        msgs.append({"role": "user", "content": text})

        # 4. Call Groq
        try:
            resp = self.groq_client.chat.completions.create(model="llama-3.3-70b-versatile", messages=msgs)
            reply = resp.choices[0].message.content

            # 5. Send back
            requests.post(f"{NODE_API}/send", json={"chat_id": chat_id, "message": reply})
            self.sig_log.emit("JARVIS", reply)

            # 6. Save Memory
            history.append({"role": "user", "text": text})
            history.append({"role": "assistant", "text": reply})
            
            all_mem = {}
            if os.path.exists(MEMORY_FILE):
                with open(MEMORY_FILE, "r", encoding='utf-8') as f: all_mem = json.load(f)
            all_mem[chat_id] = history
            
            with open(MEMORY_FILE, "w", encoding='utf-8') as f: 
                json.dump(all_mem, f, ensure_ascii=False, indent=2)

        except Exception as e:
            self.sig_log.emit("ERR", str(e))

# ==========================================================================================
# 🎨 UI / SETTINGS DIALOGS
# ==========================================================================================

class SettingsDialog(QDialog):
    def __init__(self, controller, parent=None):
        super().__init__(parent)
        self.controller = controller
        self.setWindowTitle("System Configuration")
        self.setStyleSheet("""
            QDialog { background-color: #1a1a1a; color: white; }
            QLabel { color: #ccc; font-family: Segoe UI; font-size: 14px; }
            QLineEdit, QTextEdit { 
                background-color: #2b2b2b; color: cyan; 
                border: 1px solid #444; padding: 5px; border-radius: 4px;
            }
            QTabWidget::pane { border: 1px solid #444; }
            QTabBar::tab { background: #333; color: white; padding: 8px 20px; }
            QTabBar::tab:selected { background: #00BFFF; color: black; }
            QPushButton { 
                background-color: #444; color: white; padding: 6px; border-radius: 4px;
            }
            QPushButton:hover { background-color: #555; }
        """)
        self.resize(600, 500)
        self.initUI()

    def initUI(self):
        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        
        # TAB 1: General
        self.tab_general = QWidget()
        self.init_general_tab()
        self.tabs.addTab(self.tab_general, "General")

        # TAB 2: Contacts
        self.tab_contacts = QWidget()
        self.init_contacts_tab()
        self.tabs.addTab(self.tab_contacts, "Contacts")

        layout.addWidget(self.tabs)
        
        # Save Button
        btn_save = QPushButton("Save All Config")
        btn_save.setStyleSheet("background-color: #006400; font-weight: bold;")
        btn_save.clicked.connect(self.save_all)
        layout.addWidget(btn_save)

    def init_general_tab(self):
        form = QFormLayout(self.tab_general)
        form.setSpacing(15)
        
        self.inp_key = QLineEdit(self.controller.config.get("GROQ_API_KEY", ""))
        self.inp_prompt = QTextEdit()
        self.inp_prompt.setPlainText(self.controller.config.get("USER_PROMPT", ""))
        self.inp_prompt.setPlaceholderText("Define the AI personality here...")

        form.addRow("Groq API Key:", self.inp_key)
        form.addRow("System Prompt:", self.inp_prompt)

    def init_contacts_tab(self):
        layout = QVBoxLayout(self.tab_contacts)
        
        # Add New
        add_box = QHBoxLayout()
        self.new_name = QLineEdit(); self.new_name.setPlaceholderText("Name")
        self.new_num = QLineEdit(); self.new_num.setPlaceholderText("Number (e.g. 9198...)")
        self.new_ins = QLineEdit(); self.new_ins.setPlaceholderText("Custom Instruction")
        btn_add = QPushButton("+ Add")
        btn_add.clicked.connect(self.add_contact)
        
        add_box.addWidget(self.new_name)
        add_box.addWidget(self.new_num)
        add_box.addWidget(self.new_ins)
        add_box.addWidget(btn_add)
        
        layout.addLayout(add_box)

        # List
        self.contact_list = QListWidget()
        self.refresh_contacts()
        layout.addWidget(self.contact_list)

        # Delete
        btn_del = QPushButton("Delete Selected")
        btn_del.setStyleSheet("background-color: #8B0000;")
        btn_del.clicked.connect(self.delete_contact)
        layout.addWidget(btn_del)

    def refresh_contacts(self):
        self.contact_list.clear()
        for c in self.controller.config["CONTACTS"]:
            item = QListWidgetItem(f"{c['name']} | {c['number']} | {c['instruction']}")
            self.contact_list.addItem(item)

    def add_contact(self):
        name = self.new_name.text().strip()
        num = self.new_num.text().strip()
        ins = self.new_ins.text().strip()
        if name and num:
            self.controller.config["CONTACTS"].append({"name": name, "number": num, "instruction": ins})
            self.refresh_contacts()
            self.new_name.clear(); self.new_num.clear(); self.new_ins.clear()

    def delete_contact(self):
        row = self.contact_list.currentRow()
        if row >= 0:
            del self.controller.config["CONTACTS"][row]
            self.refresh_contacts()

    def save_all(self):
        self.controller.config["GROQ_API_KEY"] = self.inp_key.text().strip()
        self.controller.config["USER_PROMPT"] = self.inp_prompt.toPlainText().strip()
        self.controller.save_config()
        QMessageBox.information(self, "Saved", "Configuration updated successfully.")
        self.accept()

# ==========================================================================================
# 🎨 MAIN UI
# ==========================================================================================

class CustomTopBar(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedHeight(40)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 10, 0)
        layout.addStretch()

        # Settings
        btn_settings = QPushButton()
        btn_settings.setIcon(QIcon(GraphicsPath("Settings.png")))
        btn_settings.setFixedSize(30, 30)
        btn_settings.setStyleSheet("background: transparent; border: none;")
        btn_settings.clicked.connect(parent.open_settings)
        layout.addWidget(btn_settings)

        # Close
        btn_close = QPushButton()
        btn_close.setIcon(QIcon(GraphicsPath("Close.png")))
        btn_close.setFixedSize(30, 30)
        btn_close.setStyleSheet("background: transparent; border: none;")
        btn_close.clicked.connect(parent.close)
        layout.addWidget(btn_close)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton: self.parent().offset = event.pos()
    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.LeftButton and self.parent().offset:
            self.parent().move(event.globalPos() - self.parent().offset)

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint)
        self.resize(1100, 700)
        self.setStyleSheet("background-color: black;")
        self.offset = None

        # Controller & Workers
        self.controller = BotController()
        # Connect Signals
        self.controller.sig_log.connect(self.append_log)
        self.controller.sig_qr_ready.connect(self.show_qr_view)
        self.controller.sig_status_change.connect(self.update_status_label)

        self.flask_worker = FlaskWorker()
        self.flask_worker.sig_status_update.connect(self.controller.handle_status)
        self.flask_worker.sig_new_message.connect(self.controller.process_incoming)
        self.flask_worker.start()

        self.initUI()
        
        # auto-start node logic after short delay
        QTimer.singleShot(1000, self.controller.start_node)

    def initUI(self):
        # Layout
        central = QWidget()
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # --- LEFT PANEL ---
        left_panel = QWidget()
        left_panel.setStyleSheet("background-color: #050505; border-right: 1px solid #222;")
        lp_layout = QVBoxLayout(left_panel)
        
        # GIF
        self.gif_label = QLabel()
        self.gif_label.setAlignment(Qt.AlignCenter)
        self.movie = QMovie(GraphicsPath("Jarvis1.gif"))
        self.movie.setScaledSize(QSize(300, 225))
        self.gif_label.setMovie(self.movie)
        self.movie.start()
        lp_layout.addStretch()
        lp_layout.addWidget(self.gif_label)
        lp_layout.addStretch()
        
        # Status
        self.status_label = QLabel("INITIALIZING...")
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setStyleSheet("color: gray; font-size: 14px; font-family: Segoe UI; letter-spacing: 2px;")
        lp_layout.addWidget(self.status_label)
        lp_layout.addSpacing(30)
        
        # --- RIGHT PANEL ---
        right_panel = QWidget()
        rp_layout = QVBoxLayout(right_panel)
        rp_layout.setContentsMargins(0,0,0,0)
        
        # Top Bar
        rp_layout.addWidget(CustomTopBar(self))
        
        # Stacked Widget (Chat vs QR)
        self.stack = QStackedWidget()
        
        # Page 1: Chat
        self.chat_view = QTextEdit()
        self.chat_view.setReadOnly(True)
        self.chat_view.setStyleSheet("""
            QTextEdit { background: transparent; border: none; font-size: 13px; color: #ccc; padding: 20px; }
            QScrollBar:vertical { width: 8px; background: #111; }
            QScrollBar::handle:vertical { background: cyan; border-radius: 4px; }
        """)
        self.stack.addWidget(self.chat_view)
        
        # Page 2: QR Code
        self.qr_page = QWidget()
        qr_layout = QVBoxLayout(self.qr_page)
        qr_layout.setAlignment(Qt.AlignCenter)
        
        self.qr_img_label = QLabel()
        self.qr_img_label.setAlignment(Qt.AlignCenter)
        self.qr_img_label.setFixedSize(300, 300)
        self.qr_img_label.setStyleSheet("border: 2px solid cyan; border-radius: 10px;")
        
        lbl_info = QLabel("SCAN WITH WHATSAPP")
        lbl_info.setStyleSheet("color: cyan; font-size: 18px; font-weight: bold; margin-top: 20px;")
        
        btn_reset = QPushButton("RESET SESSION")
        btn_reset.setFixedSize(200, 40)
        btn_reset.setStyleSheet("background-color: #8B0000; color: white; border-radius: 5px; font-weight: bold;")
        btn_reset.clicked.connect(self.reset_session)
        
        qr_layout.addWidget(self.qr_img_label)
        qr_layout.addWidget(lbl_info, alignment=Qt.AlignCenter)
        qr_layout.addWidget(btn_reset, alignment=Qt.AlignCenter)
        
        self.stack.addWidget(self.qr_page)
        
        rp_layout.addWidget(self.stack)

        # Assemble
        main_layout.addWidget(left_panel, 35)
        main_layout.addWidget(right_panel, 65)
        self.setCentralWidget(central)

    # --- SLOTS ---
    def append_log(self, source, msg):
        color = "#00FF00" if source == "JARVIS" else ("#00BFFF" if source == "SYS" else ("#FF4500" if source == "ERR" else "white"))
        
        cursor = self.chat_view.textCursor()
        fmt = QTextCharFormat()
        
        # Source
        fmt.setForeground(QColor("gray"))
        cursor.insertText(f"[{source}] ", fmt)
        
        # Message
        fmt.setForeground(QColor(color))
        cursor.insertText(f"{msg}\n", fmt)
        
        self.chat_view.setTextCursor(cursor)
        self.chat_view.verticalScrollBar().setValue(self.chat_view.verticalScrollBar().maximum())

    def update_status_label(self, status):
        if status == "online":
            self.status_label.setText("SYSTEM ONLINE")
            self.status_label.setStyleSheet("color: cyan; font-size: 14px; font-family: Segoe UI; letter-spacing: 2px;")
            self.stack.setCurrentIndex(0) # Show Chat
        elif status == "scan_qr":
            self.status_label.setText("ACTION REQUIRED")
            self.status_label.setStyleSheet("color: yellow; font-size: 14px; font-family: Segoe UI; letter-spacing: 2px;")
        elif status == "disconnected":
            self.status_label.setText("DISCONNECTED")
            self.status_label.setStyleSheet("color: red; font-size: 14px; font-family: Segoe UI; letter-spacing: 2px;")

    def show_qr_view(self, pixmap):
        self.qr_img_label.setPixmap(pixmap.scaled(280, 280, Qt.KeepAspectRatio))
        self.stack.setCurrentIndex(1) # Show QR Page

    def open_settings(self):
        dial = SettingsDialog(self.controller, self)
        dial.exec_()

    def reset_session(self):
        self.controller.logout_and_reset()
        self.status_label.setText("RESETTING...")
        self.stack.setCurrentIndex(0)

    def closeEvent(self, event):
        # Cleanup
        subprocess.call("taskkill /F /IM node.exe", shell=True)
        event.accept()

if __name__ == '__main__':
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())
