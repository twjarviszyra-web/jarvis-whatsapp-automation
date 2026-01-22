// index.js
const {
    default: makeWASocket,
    useMultiFileAuthState,
    DisconnectReason,
    fetchLatestBaileysVersion,
    jidNormalizedUser
} = require("@whiskeysockets/baileys");

const express = require("express");
const cors = require("cors");
const axios = require("axios");
const pino = require("pino");
const fs = require("fs");

const PYTHON_URL = "http://127.0.0.1:5000"; 
const PORT = 3000;

const app = express();
app.use(express.json());
app.use(cors());

let sock = null;

// Communicator
async function sendToPython(endpoint, data) {
    try { await axios.post(`${PYTHON_URL}${endpoint}`, data); } catch (e) {}
}

async function startWhatsApp() {
    const { state, saveCreds } = await useMultiFileAuthState("./auth");
    const { version } = await fetchLatestBaileysVersion();

    sock = makeWASocket({
        version,
        auth: state,
        printQRInTerminal: false,
        logger: pino({ level: "silent" }),
        browser: ["Tw AI Controller", "Chrome", "1.0.0"],
        syncFullHistory: false
    });

    sock.ev.on("creds.update", saveCreds);

    sock.ev.on("connection.update", async (update) => {
        const { connection, lastDisconnect, qr } = update;

        if (qr) await sendToPython("/update_status", { status: "scan_qr", qr_code: qr });
        
        if (connection === "open") {
            const user = jidNormalizedUser(sock.user.id).split("@")[0];
            await sendToPython("/update_status", { status: "connected", user: user });
        }

        if (connection === "close") {
            const reason = lastDisconnect?.error?.output?.statusCode;
            await sendToPython("/update_status", { status: "disconnected" });
            if (reason !== DisconnectReason.loggedOut) {
                setTimeout(startWhatsApp, 3000);
            } else {
                try { fs.rmSync("./auth", { recursive: true, force: true }); } catch(e){}
                startWhatsApp();
            }
        }
    });

    sock.ev.on("messages.upsert", async ({ messages, type }) => {
        if (type !== "notify") return;
        for (const msg of messages) {
            if (!msg.message || msg.key.fromMe) continue;
            // Ignore old messages (older than 10s)
            if (Date.now() / 1000 - msg.messageTimestamp > 10) continue;

            const text = msg.message.conversation || msg.message.extendedTextMessage?.text;
            if (!text) continue;

            const remoteJid = msg.key.remoteJid;
            const isGroup = remoteJid.endsWith("@g.us");
            const sender = isGroup ? msg.key.participant.split("@")[0] : remoteJid.split("@")[0];

            await sock.readMessages([msg.key]); // Blue tick
            
            await sendToPython("/incoming", {
                chat_id: remoteJid,
                sender: sender,
                text: text,
                is_group: isGroup
            });
        }
    });
}

app.post("/send", async (req, res) => {
    try {
        if (sock) {
            await sock.sendMessage(req.body.chat_id, { text: req.body.message });
            res.json({ status: "success" });
        } else {
            res.status(503).json({ error: "Offline" });
        }
    } catch (e) { res.status(500).json({ error: e.message }); }
});

app.post("/logout", async (req, res) => {
    if(sock) await sock.logout();
    try { fs.rmSync("./auth", { recursive: true, force: true }); } catch(e){}
    process.exit(0);
});

startWhatsApp();
app.listen(PORT, () => console.log(`Node Core Running on ${PORT}`));