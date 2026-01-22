import customtkinter as ctk
import os
import json
import threading
import subprocess
import requests
import qrcode
import shutil
import sys
from flask import Flask, request
from groq import Groq
from PIL import Image

# ================== CONFIG & CONSTANTS ==================
CONFIG_FILE = "config.json"
MEMORY_FILE = "memory.json"
NODE_API = "http://localhost:3000"
GIF_PATH = "tw.gif"

# Theme Colors (Cyberpunk Style)
COLOR_BG = "#050505"      # Pitch Black
COLOR_PANEL = "#141414"   # Dark Gray
COLOR_ACCENT = "#00E5FF"  # Cyan/Electric Blue
COLOR_TEXT = "#FFFFFF"
COLOR_DANGER = "#FF2E2E"

DEFAULT_CONFIG = {
    "GROQ_API_KEY": "",
    "USER_PROMPT": "Be concise and helpful.",
    "CONTACTS": [] # List of {number, name, instruction}
}

# ================== FLASK SERVER (BACKGROUND) ==================
app = Flask(__name__)
gui_ref = None

@app.route("/update_status", methods=["POST"])
def update_status():
    if gui_ref: gui_ref.handle_node_status(request.json)
    return {"status": "ok"}

@app.route("/incoming", methods=["POST"])
def incoming():
    if gui_ref:
        gui_ref.log_msg(f"MSG FROM {request.json['sender']}", request.json['text'])
        threading.Thread(target=gui_ref.process_ai, args=(request.json,)).start()
    return {"status": "queued"}

# ================== GIF COMPONENT ==================
class CyberGif(ctk.CTkLabel):
    def __init__(self, master, filename, size=(200, 200)):
        super().__init__(master, text="")
        self.frames = []
        self.idx = 0
        self.running = True
        try:
            im = Image.open(filename)
            for i in range(im.n_frames):
                im.seek(i)
                self.frames.append(ctk.CTkImage(im.copy(), size=size))
            self.animate()
        except:
            self.configure(text="[GIF ERROR]", text_color="red")

    def animate(self):
        if not self.running or not self.frames: return
        self.configure(image=self.frames[self.idx])
        self.idx = (self.idx + 1) % len(self.frames)
        self.after(50, self.animate)

# ================== MAIN GUI CLASS ==================
class TwBotGUI(ctk.CTk):
    def __init__(self):
        super().__init__()
        
        # 1. Window Setup
        self.title("Jarvis | TW_AI System")
        self.iconbitmap("icon.ico") 
        self.geometry("1100x700")
        self.configure(fg_color=COLOR_BG)
        self.resizable(True, True) # ALLOW MAXIMIZE
        
        # 2. State & Config
        self.config = self.load_config()
        self.groq = None
        self.node_proc = None
        self.init_groq()

        # 3. Layout Grid
        self.grid_columnconfigure(1, weight=1) # Main area expands
        self.grid_rowconfigure(0, weight=1)

        # 4. Build UI
        self.create_sidebar()
        self.create_frames()
        self.start_services()

    # --- CONFIG MANAGER ---
    def load_config(self):
        if not os.path.exists(CONFIG_FILE): return DEFAULT_CONFIG
        try:
            with open(CONFIG_FILE, "r") as f: 
                data = json.load(f)
                if "CONTACTS" not in data: data["CONTACTS"] = []
                return data
        except: return DEFAULT_CONFIG

    def save_config(self):
        with open(CONFIG_FILE, "w") as f: json.dump(self.config, f, indent=4)
        self.init_groq()

    # --- UI COMPONENTS ---
    def create_sidebar(self):
        self.sidebar = ctk.CTkFrame(self, width=220, fg_color=COLOR_PANEL, corner_radius=0)
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)

        # Branding
        ctk.CTkLabel(self.sidebar, text="TW_AI", font=("Impact", 32), text_color=COLOR_ACCENT).pack(pady=(40, 5))
        ctk.CTkLabel(self.sidebar, text="WHATSAPP CONTROLLER", font=("Arial", 10), text_color="gray").pack(pady=(0, 40))

        # Navigation Buttons
        self.nav_btn("📊 DASHBOARD", lambda: self.show_frame("dash"))
        self.nav_btn("👥 CONTACTS", lambda: self.show_frame("contacts"))
        self.nav_btn("⚙️ SETTINGS", lambda: self.show_frame("settings"))
        self.nav_btn("🔗 CONNECT", lambda: self.show_frame("connect"))

        # Status Footer
        self.status_lbl = ctk.CTkLabel(self.sidebar, text="⚫ SYSTEM OFFLINE", font=("Consolas", 12))
        self.status_lbl.pack(side="bottom", pady=20)

    def nav_btn(self, text, cmd):
        btn = ctk.CTkButton(self.sidebar, text=text, fg_color="transparent", hover_color="#222", 
                            anchor="w", font=("Arial", 14, "bold"), height=50, corner_radius=0, command=cmd)
        btn.pack(fill="x", padx=0)

    def create_frames(self):
        # Container for all pages
        self.container = ctk.CTkFrame(self, fg_color="transparent")
        self.container.grid(row=0, column=1, sticky="nsew", padx=20, pady=20)
        self.container.grid_columnconfigure(0, weight=1)
        self.container.grid_rowconfigure(0, weight=1)

        # 1. Dashboard Page
        self.page_dash = ctk.CTkFrame(self.container, fg_color="transparent")
        self.build_dashboard()

        # 2. Contacts Page
        self.page_contacts = ctk.CTkFrame(self.container, fg_color="transparent")
        self.build_contacts()

        # 3. Settings Page
        self.page_settings = ctk.CTkFrame(self.container, fg_color="transparent")
        self.build_settings()

        # 4. Connect Page
        self.page_connect = ctk.CTkFrame(self.container, fg_color="transparent")
        self.build_connect()

        self.show_frame("dash")

    def show_frame(self, name):
        for frame in [self.page_dash, self.page_contacts, self.page_settings, self.page_connect]:
            frame.grid_forget()
        
        if name == "dash": self.page_dash.grid(row=0, column=0, sticky="nsew")
        if name == "contacts": 
            self.refresh_contact_list() # Reload list
            self.page_contacts.grid(row=0, column=0, sticky="nsew")
        if name == "settings": self.page_settings.grid(row=0, column=0, sticky="nsew")
        if name == "connect": self.page_connect.grid(row=0, column=0, sticky="nsew")

    # --- DASHBOARD LOGIC ---
    def build_dashboard(self):
        # Top Bar
        head = ctk.CTkFrame(self.page_dash, fg_color="transparent")
        head.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(head, text="LIVE NEURAL FEED", font=("Arial", 20, "bold"), text_color=COLOR_ACCENT).pack(side="left")

        # Split View
        content = ctk.CTkFrame(self.page_dash, fg_color="transparent")
        content.pack(fill="both", expand=True)

        # Terminal Log
        self.log_box = ctk.CTkTextbox(content, fg_color="#0A0A0A", text_color="#00FF00", 
                                      font=("Consolas", 12), border_width=1, border_color="#333")
        self.log_box.pack(side="left", fill="both", expand=True, padx=(0, 15))
        
        # Right Panel (GIF)
        right = ctk.CTkFrame(content, width=250, fg_color=COLOR_PANEL)
        right.pack(side="right", fill="y")
        
        if os.path.exists(GIF_PATH):
            CyberGif(right, GIF_PATH).pack(pady=20)
        else:
            ctk.CTkLabel(right, text="NO GIF", text_color="gray").pack(pady=20)

        ctk.CTkLabel(right, text="ACTIVE MODULES", font=("Arial", 12, "bold")).pack()
        ctk.CTkLabel(right, text="• Node.js Core\n• Flask Uplink\n• Groq AI Bridge", justify="left", text_color="gray").pack(pady=10)

    # --- CONTACT MANAGER (NO JSON!) ---
    def build_contacts(self):
        top = ctk.CTkFrame(self.page_contacts, fg_color="transparent")
        top.pack(fill="x", pady=10)
        ctk.CTkLabel(top, text="CONTACT PROTOCOLS", font=("Arial", 20, "bold"), text_color=COLOR_ACCENT).pack(side="left")
        ctk.CTkButton(top, text="+ ADD CONTACT", fg_color=COLOR_ACCENT, text_color="black", 
                      command=self.open_add_contact_popup).pack(side="right")

        # Scrollable List
        self.contact_list_frame = ctk.CTkScrollableFrame(self.page_contacts, fg_color="#111")
        self.contact_list_frame.pack(fill="both", expand=True)

    def refresh_contact_list(self):
        # Clear existing
        for widget in self.contact_list_frame.winfo_children():
            widget.destroy()

        # Populate
        if not self.config["CONTACTS"]:
            ctk.CTkLabel(self.contact_list_frame, text="No custom protocols defined.", text_color="gray").pack(pady=20)
            return

        for i, contact in enumerate(self.config["CONTACTS"]):
            row = ctk.CTkFrame(self.contact_list_frame, fg_color="#222")
            row.pack(fill="x", pady=5, padx=5)
            
            info = f"{contact['name']} ({contact['number']})"
            ctk.CTkLabel(row, text=info, font=("Arial", 14, "bold"), width=200, anchor="w").pack(side="left", padx=10)
            ctk.CTkLabel(row, text=f"\"{contact['instruction'][:40]}...\"", text_color="gray").pack(side="left", padx=10)
            
            # Delete Button
            ctk.CTkButton(row, text="DELETE", fg_color=COLOR_DANGER, width=60, 
                          command=lambda x=i: self.delete_contact(x)).pack(side="right", padx=10, pady=10)

    def delete_contact(self, index):
        del self.config["CONTACTS"][index]
        self.save_config()
        self.refresh_contact_list()

    def open_add_contact_popup(self):
        win = ctk.CTkToplevel(self)
        win.title("Add New Protocol")
        win.geometry("400x400")
        win.attributes("-topmost", True)
        win.configure(fg_color="#1a1a1a")

        ctk.CTkLabel(win, text="Name (e.g., Mom)", text_color="white").pack(pady=5)
        e_name = ctk.CTkEntry(win, fg_color="black"); e_name.pack(fill="x", padx=20)

        ctk.CTkLabel(win, text="Number (e.g., 919876543210)", text_color="white").pack(pady=5)
        e_num = ctk.CTkEntry(win, fg_color="black"); e_num.pack(fill="x", padx=20)

        ctk.CTkLabel(win, text="Instructions (e.g., Be polite)", text_color="white").pack(pady=5)
        e_inst = ctk.CTkTextbox(win, height=100, fg_color="black"); e_inst.pack(fill="x", padx=20)

        def save():
            if e_name.get() and e_num.get():
                self.config["CONTACTS"].append({
                    "name": e_name.get(),
                    "number": e_num.get(),
                    "instruction": e_inst.get("0.0", "end").strip()
                })
                self.save_config()
                self.refresh_contact_list()
                win.destroy()
        
        ctk.CTkButton(win, text="SAVE PROTOCOL", fg_color=COLOR_ACCENT, text_color="black", command=save).pack(pady=20)

    # --- SETTINGS LOGIC ---
    def build_settings(self):
        ctk.CTkLabel(self.page_settings, text="SYSTEM PARAMETERS", font=("Arial", 20, "bold"), text_color=COLOR_ACCENT).pack(anchor="w", pady=(0, 20))
        
        # API Key
        ctk.CTkLabel(self.page_settings, text="GROQ API KEY", anchor="w").pack(fill="x")
        self.entry_api = ctk.CTkEntry(self.page_settings, fg_color="#111", border_color="gray")
        self.entry_api.pack(fill="x", pady=(5, 15))
        self.entry_api.insert(0, self.config["GROQ_API_KEY"])

        # Base Prompt (Read Only)
        ctk.CTkLabel(self.page_settings, text="CORE IDENTITY (HARDCODED)", anchor="w", text_color="gray").pack(fill="x")
        lbl = ctk.CTkLabel(self.page_settings, text="You are Tw, an AI Assistant. You handle WhatsApp replies.", 
                           fg_color="#111", corner_radius=5, anchor="w", padx=10)
        lbl.pack(fill="x", pady=(5, 15))

        # User Prompt
        ctk.CTkLabel(self.page_settings, text="PERSONALITY / INSTRUCTIONS", anchor="w").pack(fill="x")
        self.txt_prompt = ctk.CTkTextbox(self.page_settings, height=100, fg_color="#111")
        self.txt_prompt.pack(fill="x", pady=(5, 20))
        self.txt_prompt.insert("0.0", self.config["USER_PROMPT"])

        ctk.CTkButton(self.page_settings, text="SAVE CONFIGURATION", fg_color="#006400", 
                      height=40, command=self.save_settings_gui).pack(fill="x")

    def save_settings_gui(self):
        self.config["GROQ_API_KEY"] = self.entry_api.get().strip()
        self.config["USER_PROMPT"] = self.txt_prompt.get("0.0", "end").strip()
        self.save_config()
        self.log_msg("SYS", "Settings Updated Successfully")

    # --- CONNECTION LOGIC ---
    def build_connect(self):
        center = ctk.CTkFrame(self.page_connect, fg_color="transparent")
        center.place(relx=0.5, rely=0.5, anchor="center")

        ctk.CTkLabel(center, text="UPLINK STATUS", font=("Arial", 20, "bold")).pack(pady=10)
        
        # QR Box
        self.qr_label = ctk.CTkLabel(center, text="", width=250, height=250, fg_color="black", corner_radius=10)
        self.qr_label.pack(pady=10)
        
        self.lbl_conn_details = ctk.CTkLabel(center, text="Initialize Connection...", text_color="gray")
        self.lbl_conn_details.pack(pady=10)

        ctk.CTkButton(center, text="LOGOUT & RESET SESSION", fg_color=COLOR_DANGER, command=self.do_logout).pack(pady=20)

    # --- BACKEND LOGIC ---
    def start_services(self):
        # Start Flask
        threading.Thread(target=lambda: app.run(port=5000, use_reloader=False), daemon=True).start()
        # Start Node
        self.log_msg("SYS", "Initializing Node.js Subsystem...")
        threading.Thread(target=self.run_node, daemon=True).start()

    def run_node(self):
            # First, kill any existing node.exe processes to prevent "Ghost" bots
            subprocess.call("taskkill /F /IM node.exe", shell=True, stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
            
            # Start new process
            self.node_proc = subprocess.Popen(
                ["node", "index.js"], 
                cwd=os.getcwd(), 
                shell=True,
                stdout=subprocess.PIPE, 
                stderr=subprocess.PIPE
            )

    def handle_node_status(self, data):
        status = data.get("status")
        if status == "scan_qr":
            self.show_qr(data.get("qr_code"))
            self.lbl_conn_details.configure(text="SCAN QR WITH WHATSAPP")
            self.status_lbl.configure(text="🟡 WAITING FOR SCAN", text_color="yellow")
        elif status == "connected":
            self.qr_label.configure(image=None, text="✅ SECURE LINK ESTABLISHED")
            self.lbl_conn_details.configure(text=f"Logged in as: {data.get('user')}")
            self.status_lbl.configure(text="🟢 ONLINE", text_color=COLOR_ACCENT)
        elif status == "disconnected":
            self.status_lbl.configure(text="🔴 DISCONNECTED", text_color="red")

    def show_qr(self, data):
            qr = qrcode.QRCode(border=1)
            qr.add_data(data)
            qr.make(fit=True)
            
            # 1. Create the QR Wrapper
            qr_wrapper = qr.make_image(fill_color=COLOR_ACCENT, back_color="black")
            
            # 2. Extract the actual PIL Image (Fixes the ValueError)
            actual_image = qr_wrapper.get_image()
            
            # 3. Pass to CustomTkinter
            img = ctk.CTkImage(light_image=actual_image, dark_image=actual_image, size=(250, 250))
            self.qr_label.configure(image=img, text="")

    def do_logout(self):
            # 1. Kill the Node Process aggressively
            if self.node_proc:
                subprocess.call("taskkill /F /IM node.exe", shell=True)
                self.node_proc = None
            
            # 2. Wait a split second for Windows to release file locks
            self.after(1000) 
            
            # 3. Delete the Auth folder
            if os.path.exists("auth"):
                try:
                    shutil.rmtree("auth")
                    self.log_msg("SYS", "Session files deleted.")
                except Exception as e:
                    self.log_msg("ERR", f"Could not delete session: {e}")

            # 4. Restart Node
            self.run_node()
            self.log_msg("SYS", "System Reset. Waiting for new QR...")

    def log_msg(self, src, msg):
        self.log_box.configure(state="normal")
        self.log_box.insert("end", f"[{src}] {msg}\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    # --- AI BRAIN ---
    def init_groq(self):
        key = self.config["GROQ_API_KEY"]
        self.groq = Groq(api_key=key) if key else None

    def process_ai(self, data):
            if not self.groq: 
                return self.log_msg("ERR", "No API Key")
            
            chat_id = data["chat_id"]
            sender = data["sender"]
            text = data["text"]

            # 1. Check for Custom Contact Instructions
            contact_instruction = ""
            for c in self.config["CONTACTS"]:
                if c["number"] in sender:
                    contact_instruction = f"Important: You are talking to {c['name']}. {c['instruction']}"
                    self.log_msg("AI", f"Recognized Contact: {c['name']}")
                    break

            # 2. Build Prompt
            system_p = f"""
            You are Tw, a personal assistant handling WhatsApp.
            Your owner has provided this personality: {self.config['USER_PROMPT']}
            {contact_instruction}
            Never break character. Keep replies under 2 sentences.
            """

            # 3. Memory
            history = []
            try:
                # FIX: Added encoding='utf-8'
                with open(MEMORY_FILE, "r", encoding="utf-8") as f: 
                    mem = json.load(f)
                    history = mem.get(chat_id, [])[-6:]
            except: pass

            msgs = [{"role": "system", "content": system_p}]
            for m in history: msgs.append({"role": m["role"], "content": m["text"]})
            msgs.append({"role": "user", "content": text})

            try:
                resp = self.groq.chat.completions.create(model="llama-3.3-70b-versatile", messages=msgs)
                reply = resp.choices[0].message.content
                
                # Send to Node
                requests.post(f"{NODE_API}/send", json={"chat_id": chat_id, "message": reply})
                self.log_msg("TW_AI", f"Replied: {reply}")

                # Save Memory
                history.append({"role": "user", "text": text})
                history.append({"role": "assistant", "text": reply})
                
                all_mem = {}
                if os.path.exists(MEMORY_FILE):
                    # FIX: Added encoding='utf-8'
                    with open(MEMORY_FILE, "r", encoding="utf-8") as f: all_mem = json.load(f)
                
                all_mem[chat_id] = history
                
                # FIX: Added encoding='utf-8' (This fixes the charmap error)
                with open(MEMORY_FILE, "w", encoding="utf-8") as f: json.dump(all_mem, f, ensure_ascii=False, indent=2)

            except Exception as e:
                self.log_msg("ERR", str(e))

if __name__ == "__main__":
    gui_ref = TwBotGUI()
    gui_ref.mainloop()