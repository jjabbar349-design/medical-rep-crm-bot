# 🏥 AI-Powered Medical Rep CRM (WhatsApp Bot)

A full-stack automation tool built to streamline field reporting for Medical Representatives. This bot allows users to log doctor visits, sales, and expenses directly via WhatsApp using text or **Voice Notes**.

## 🚀 Features
- **🗣️ Voice-to-Text:** Logs visits instantly using AssemblyAI speech recognition.
- **🏢 Multi-Tenant Architecture:** Securely routes data for multiple companies using a single backend.
- **📊 Dashboard:** Auto-calculates daily "Visits vs Expenses" (`/summary`).
- **🛡️ Secure:** Role-based authentication using a Master Config Sheet.
- **☁️ Cloud Sync:** Real-time 2-way sync with Google Sheets.

## 🛠️ Tech Stack
- **Language:** Python
- **Framework:** Flask
- **APIs:** Twilio (WhatsApp), Google Sheets API, AssemblyAI
- **Deployment:** Render (PaaS)

## 📸 Usage
1. **Log Visit:** `Dr Ravi Dolo 50`
2. **Log Expense:** `Petrol 500 rs`
3. **View Stats:** `/stats`

---
*Built by [JASIM JABBAR MP]*