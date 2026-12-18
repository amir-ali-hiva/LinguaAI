# LinguaAI (MVP Prototype)

Mobile-first AI language tutor teaching **English (A1)** to **Persian-speaking adult learners (16+)** aligned with `SB_Evolve-1.pdf` (Units 1–2).

## Documentation & Architecture
- Domain Glossary: [CONTEXT.md](CONTEXT.md)
- Design Decisions & Risks: [docs/DESIGN.md](docs/DESIGN.md)
- Architecture Decision Records: [docs/adr/](docs/adr/)

## Backend Setup (`Python 3.14` + `FastAPI` + `SQLite`)
1. Paste your Gemini API key into `backend/.env`:
   ```env
   GEMINI_API_KEY=your_key_here
   LLM_PROVIDER=gemini
   ```
   *(Set `LLM_PROVIDER=mock` for zero-quota offline testing.)*
2. Run tests and Golden Eval Suite:
   ```powershell
   backend\.venv\Scripts\python.exe -m pytest backend\tests -v
   backend\.venv\Scripts\python.exe -m evals.golden_eval --provider mock
   ```
3. Start the backend server (reachable over LAN for Expo Go):
   ```powershell
   cd backend
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
   ```

## Mobile Setup (`React Native` + `Expo` + `TypeScript`)
> Requires **Node.js (LTS)** installed and available in `PATH`.
```powershell
cd mobile
npm install
npx expo start
```
In the app's login screen, enter your PC's LAN URL (e.g. `http://192.168.1.10:8000`) when testing on a physical phone.
