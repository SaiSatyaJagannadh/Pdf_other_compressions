# PDF Toolkit

A PDF web app built with Streamlit, with 32 tools: https://dj-pdf-tool-kit.streamlit.app

- **Workflows:** Create a workflow
- **Organize PDF:** Merge PDF, Split PDF, Rotate PDF, Organize PDF, Scan to PDF
- **Optimize PDF:** Compress PDF, Repair PDF, OCR PDF
- **Convert PDF:** PDF to Word, PDF to PowerPoint, PDF to Excel, Word to PDF, PowerPoint to PDF, Excel to PDF, PDF to JPG, JPG to PDF, HTML to PDF, PDF to PDF/A, PDF to Markdown, Extract text or images
- **Edit PDF:** Edit PDF, Sign PDF, Watermark, Page numbers, Crop PDF, Fill PDF forms, Edit metadata
- **PDF Security:** Unlock PDF, Protect PDF, Compare PDF, Redact PDF

Compress PDF shows the real size your file gets at every level before you choose one. Above 25 MB it asks
first, because that means compressing the file three times.

The home page shows your most used tools (Compress PDF is always first) and a history of what you did and
when. The history is kept only in your own browser. It never contains files or file names, and the server
has no copy, so another browser or device starts empty.

Many tools accept several files at once and return a ZIP. After each result you can continue straight
to another tool. Every tool has its own link, for example `?tool=merge`.

Files are processed in memory or in a temporary folder that is deleted straight away. There is no
database, no analytics and no external API.

> **The login is currently switched off:** anyone with the app link can use the tools.
> To turn it on, set `REQUIRE_LOGIN = True` in `auth.py`, push, and add the `[auth]` secrets below.

## 1. Test locally first

```bash
# System programs (macOS). Tools whose program is missing are disabled, the rest still work.
brew install ghostscript tesseract qpdf
brew install --cask libreoffice

python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt pytest

# Create your login. The password is not shown or saved; copy the printed [auth] block.
python scripts/hash_password.py
cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # replace its [auth] block with yours

python -m pytest
streamlit run app.py
```

On Debian/Ubuntu, install the programs with `xargs sudo apt-get install -y < packages.txt`.

## 2. Push to GitHub

This repo already has a remote, so after a change:

```bash
git add -A
git status          # .streamlit/secrets.toml must NOT be listed
git commit -m "Describe the change"
git push
```

For a new repo: `gh repo create my-pdf-toolkit --private --source . --push`.
GitHub Actions runs the full test suite, with the real system programs, on every push.

## 3. Deploy on Streamlit Community Cloud

1. Open <https://share.streamlit.io> and sign in with GitHub.
2. Choose **Create app**, then deploy from GitHub.
3. Pick this repository, branch `main`, and main file `app.py`.
4. Open **Advanced settings**:
   - Python version: **3.12**
   - Secrets: paste the `[auth]` block printed by `scripts/hash_password.py`
5. Choose **Deploy**. The first build takes several minutes because LibreOffice is large.

To change secrets later: app menu > **Settings** > **Secrets**.

## 4. Make the app private

App menu > **Settings** > **Sharing** > allow only specific people, and list only your own email.
Do this even though the app has its own login: strangers then never reach the login page, so they
cannot trigger the lockout either.

## Security notes

- Five failed logins lock the login for 15 minutes, for everyone. The counter is in memory, so
  restarting the app resets it.
- A session ends after 30 minutes without activity. Reloading the page also logs you out.
- Downloading a result, leaving a tool, **Clear all files** and logging out all wipe your files.
  A served download stays in memory for up to a minute so that the browser can fetch it.
- Only the type of an error is logged, never a file name, its content or the error text.

## Limits of Community Cloud

Streamlit documents these limits and may change them
([current numbers](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app)):

| Limit | Value | What it means here |
|---|---|---|
| Memory | 690 MB to 2.7 GB | A 200 MB upload is allowed, but heavy work on it can run out of memory and restart the app |
| CPU | 0.078 to 2 cores | OCR, LibreOffice and target-size compression are the slow tools |
| Sleep | After 12 hours without traffic | Open the app and wake it up; nothing is lost because nothing is stored |

If a tool is too slow or the app restarts:

- **Any tool:** split the PDF first, process the parts, then merge them.
- **Compress:** use a preset. Target size may need up to 12 attempts.
- **OCR:** keep "Only pages without text" and leave straightening off. It stops after 25 minutes.
- **Office to PDF:** the first conversion is the slowest. It stops after 5 minutes.
- **PDF to JPG / PNG:** use 150 DPI instead of 300 or 600.
- **Still too slow:** run the app on your own computer with `streamlit run app.py`. Same code, no cloud limits.

One job runs at a time, so a second tab waits for the first.

## Things to know

- Target-size compression first tries Ghostscript. If that is not enough, it turns pages into
  images, which makes text unselectable. The app tells you when this happens.
- To add OCR languages, add packages such as `tesseract-ocr-hin` or `tesseract-ocr-tel` to
  `packages.txt`. A language picker then appears.
- PDF to Word, Excel, PowerPoint and Markdown work best on simple layouts. Scans need OCR first.
- HTML to PDF takes a file or pasted code. It does not open web addresses, so nobody can use the app to
  reach other servers. AI summaries and translation are left out because they need an external service.
- Sign PDF adds a picture of a signature, not a certificate-based digital signature.
- Redact PDF deletes the content. Crop and the "Cover" item in Edit PDF only hide it.
- Text watermarks support Latin letters. Use an image watermark for other scripts.

## Structure

```
app.py      login gate and routing        tools/    one module per tool, each with render()
auth.py     login, lockout, timeout       utils/    temp files, Ghostscript, ranges, ZIP, PDF helpers
ui.py      design, upload, download      tests/    pytest suite
canvas.py  draw boxes and signatures
activity.py  most used, history, browser Back button
```
