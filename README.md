# SHAHEENA AI

Creator: Shamsheer Aslam

- `index.html` - the existing website (GitHub Pages), unchanged.
- `backend/` - FastAPI AI server (Gemini, Anthropic or any OpenAI-compatible provider).
- `flutter_app/` - Android chat app (voice in/out, optional ESP32 light control).
- `esp32/` - ESP32 smart light demo firmware.

## Backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env    # then fill in YOUR values
uvicorn main:app --host 0.0.0.0 --port 8000
```

Check: `http://127.0.0.1:8000/health`

On Render: Root Directory `backend`, Build `pip install -r requirements.txt`,
Start `uvicorn main:app --host 0.0.0.0 --port $PORT`. Put the values from `.env.example`
(`SHAHEENA_ADMIN_PASSWORD`, `AI_PROVIDER`, `AI_API_KEY`, `AI_MODEL_ID`) in Render's Environment Variables.

## Android app

```bash
cd flutter_app
flutter create . --platforms=android
flutter pub get
flutter build apk --release
```

After `flutter create`, add `<uses-permission android:name="android.permission.RECORD_AUDIO"/>` and
`<uses-permission android:name="android.permission.INTERNET"/>` to `android/app/src/main/AndroidManifest.xml`.
If the ESP32 uses plain `http://`, also add `android:usesCleartextTraffic="true"` to the `<application>` tag.
Put your backend URL in `lib/config.dart` or in the app Settings.

## Safety

- Never commit `.env` or any API key. `.gitignore` already blocks `.env`.
- Use only an HTTPS backend in public.
- The app never sends messages, makes payments or calls, or deletes anything on its own.
- ESP32: use your own trusted Wi-Fi, test with a low-voltage LED first, and have a qualified electrician do any mains wiring.
- Not included yet: user accounts, billing, abuse detection. Add these before a public launch.
