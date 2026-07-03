# MentorAI — AI-Powered Coding Mentor

A full-stack app that gives students detailed, structured feedback on their code using the Gemini API.

## Project Structure

```
MentorAI/
├── backend/                  # FastAPI app
│   ├── app/
│   │   ├── main.py           # App entry point + CORS
│   │   ├── routes/
│   │   │   └── mentor.py     # POST /api/mentor
│   │   ├── services/
│   │   │   └── gemini.py     # Gemini API service layer
│   │   └── models/
│   │       └── schemas.py    # Pydantic request/response models
│   ├── .env.example
│   └── requirements.txt
└── frontend/                 # React + Vite app
    └── src/
        ├── App.jsx            # Root component + state
        ├── components/
        │   ├── CodeEditor.jsx     # Monaco editor
        │   ├── ProblemInput.jsx   # Problem statement textarea
        │   ├── IntuitionInput.jsx # Student approach textarea
        │   └── ResponsePanel.jsx  # Markdown feedback display
        └── services/
            └── api.js         # Centralised fetch layer
```

## Getting Started

### Backend

```bash
cd backend
python -m venv .venv
# Windows:  .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then fill in GEMINI_API_KEY
uvicorn app.main:app --reload
```

API runs at `http://localhost:8000`. Docs at `http://localhost:8000/docs`.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

App runs at `http://localhost:5173`.

## API

### `POST /api/mentor`

**Request body**
```json
{
  "problem": "Two Sum — find indices of two numbers that add to target",
  "code": "def two_sum(nums, target): ...",
  "intuition": "I used a hash map to store complements"
}
```

**Response**
```json
{
  "feedback": "## Correctness\n Your solution is correct! ..."
}
```
