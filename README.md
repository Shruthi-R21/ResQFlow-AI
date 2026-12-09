# ResQFlow AI

An AI-powered disaster response and relief coordination platform featuring **5 cooperating AI agents**, **simulated disaster scenarios**, and **human-in-the-loop approval** for critical decisions.

## Tech Stack

- **Frontend:** React (JavaScript + Vite)
- **Backend:** Python FastAPI + Uvicorn
- **AI:** Google Gemini API (`google-genai`)
- **Database:** Firebase Firestore (with automatic local JSON fallback for development)
- **Maps:** Google Maps JavaScript API (with automatic Leaflet / OpenStreetMap fallback)
- **Deployment:** Google Cloud Run

## Project Structure

- `backend/` — Python FastAPI server, AI agents, simulation engine, and storage layer
- `frontend/` — React (JavaScript + Vite) dashboard and interactive map
- `.env.example` — Environment variable template (copy to `.env` when adding API keys)

## Prerequisites

- **Python 3.11+** (tested with Python 3.14.11)
- **Node.js LTS + npm** (tested with Node.js v26.14.0 / npm 11.21.3)
- **Git**

## First-Time Setup (Windows PowerShell)

1. **Create your environment file (optional for Phase 0/1 local fallback):**
   ```powershell
   Copy-Item .env.example .env
   ```

2. **Set up the Python virtual environment and install backend packages:**
   ```powershell
   python -m venv backend\.venv
   .\backend\.venv\Scripts\pip.exe install -r backend\requirements.txt
   ```

3. **Install frontend packages:**
   *(Use `npm.cmd` in Windows PowerShell to avoid script execution policy errors.)*
   ```powershell
   cd frontend
   npm.cmd install
   cd ..
   ```

## Running the App Locally

Open **two separate PowerShell terminals** in the project root (`ResQFlow-AI`):

### Terminal 1 — Start the FastAPI Backend (port 8000)
```powershell
.\backend\.venv\Scripts\python.exe -m uvicorn main:app --app-dir backend --reload --port 8000
```

### Terminal 2 — Start the React Vite Frontend (port 5173)
```powershell
cd frontend
npm.cmd run dev
```

## Verify Everything Works

- **Backend Health Endpoint:** Open [http://127.0.0.1:8000/api/health](http://127.0.0.1:8000/api/health) or [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- **Frontend Dashboard:** Open [http://localhost:5173](http://localhost:5173) (Vite automatically proxies `/api/*` requests to `http://127.0.0.1:8000`)
