# GapFinder AI

GapFinder AI is a local-first study diagnosis app. Upload a syllabus, study
notes, and past papers; take a source-cited diagnostic; review topic-level
gaps; and build a revision schedule around your available time.

## Run locally

Prerequisites: Python 3.10+ and Node.js 18+.

1. From the project root, create and activate a Python environment, then install
   the backend packages:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. Start the API from the project root:

   ```powershell
   uvicorn backend.main:app --reload
   ```

3. In a second terminal, start the frontend:

   ```powershell
   cd frontend
   npm install
   npm run dev
   ```

4. Open the Vite URL printed in the terminal (normally
   `http://localhost:5173`) and sign in:

   - Email: `student@demo.com`
   - Password: `demo123`

The demo account is seeded automatically with a Biology syllabus, notes, and
past paper. SQLite data and uploads are stored under `storage/`.

## AI and retrieval

The RAG flow deliberately separates retrieval from generation:

1. **Retrieval** searches only the signed-in student's indexed material. With
   Gemini configured, the backend embeds source chunks with
   `gemini-embedding-001`, stores vectors in SQLite, and ranks relevant chunks
   by cosine similarity. Without a key, it uses local term matching.
   Both paths return filename, page, and section metadata.
2. **Generation** (when configured) receives only the retrieved excerpts.
   Gemini creates grounded short-answer/multiple-choice questions, evaluates
   written answers, and drafts tutor responses. The backend attaches citations
   from retrieved metadata rather than asking the model to invent them.
3. **Diagnosis** aggregates saved quiz outcomes into Weak, Medium, and Strong
   topic statuses. The revision plan prioritizes untested/weak topics and
   considers past-paper matches.

To enable the full Gemini RAG and generation path:

1. Sign in to your Google account and create your own API key in
   [Google AI Studio](https://aistudio.google.com/app/apikey).
2. From the project root, copy the example environment file:

   ```powershell
   Copy-Item .env.example .env
   ```

3. Open `.env`, replace the empty `GEMINI_API_KEY` value with your key, save,
   and restart the API. Never commit or share your key.

When enabled, text chunks are sent to Google's Gemini API to create embeddings
and grounded outputs; do not enable this for material you cannot send to that
service. The API health endpoint reports generation and retrieval modes.
Without an API key, the app still runs in local demo mode.

Without a key, the app remains usable in `local-grounded` mode: it uses local
term retrieval, short-answer prompts based on retrieved text, key-term answer
checks, cited tutor excerpts, and source citations. This fallback is useful
for demos but is not a substitute for semantic RAG or LLM generation.

## Supported uploads

- PDF (`.pdf`) and plain text (`.txt`)
- Material types: syllabus, study notes, and past paper
- Maximum upload size: 15 MB per file

The project uses local SQLite storage; each signed-in account has isolated
documents, chunks, topics, attempts, and plan settings.

## Security notes

- Passwords use salted PBKDF2-SHA256 hashes. Existing accounts created by an
  earlier version are upgraded after their next successful sign-in.
- Uploaded files are size-limited, parsed locally, and removed after indexing.
- The demo credentials are public for judging and must not be used for a real
  account. This project is intended for local demos; configure production
  authentication, HTTPS, and restricted CORS origins before public deployment.
