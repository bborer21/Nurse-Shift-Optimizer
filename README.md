# Nurse Shift Optimiser

A desktop scheduling tool for nurses that generates an optimised work schedule
maximising consecutive days off.

---

## For developers: building the distributable files

### One-time setup (takes ~10 minutes)

1. **Create a free GitHub account** at https://github.com/signup

2. **Create a new repository**
   - Go to https://github.com/new
   - Name it something like `nurse-shift-optimiser`
   - Set it to **Public** (required for free Actions minutes)
   - Click **Create repository**

3. **Upload your files**
   In your new repository, click **Add file → Upload files** and upload:
   - `nurse_scheduler.py`
   - `.github/workflows/build.yml`  ← make sure the folder structure is kept

   Then click **Commit changes**.

4. **Watch the build run**
   - Click the **Actions** tab at the top of your repository
   - You'll see a workflow called **Build Executables** running
   - It takes about 3–5 minutes to complete
   - A green checkmark means success

5. **Download your executables**
   - Click on the completed workflow run
   - Scroll down to the **Artifacts** section
   - Download `NurseShiftOptimiser-Mac.zip` and `NurseShiftOptimiser-Windows`

---

### Every time you update the app

Just upload the new `nurse_scheduler.py` to GitHub (or edit it directly in
the browser). The build runs automatically and new executables appear in
Actions → the latest run → Artifacts.

---

## Sharing via Substack

1. Unzip `NurseShiftOptimiser-Mac.zip` — you'll see `NurseShiftOptimiser.app`
2. Upload the `.zip` file to **Google Drive** or **Dropbox** (set sharing to
   "Anyone with the link")
3. In your Substack post, paste the shareable link

---

## Instructions for Mac users (include these in your Substack post)

1. Download `NurseShiftOptimiser-Mac.zip`
2. Double-click the zip to unzip it — you'll get `NurseShiftOptimiser.app`
3. **First launch only:** macOS will block it because it's not from the App Store.
   To open it:
   - Right-click (or Control-click) the app → **Open**
   - A dialog appears saying it's from an unidentified developer
   - Click **Open** again
   - From then on it opens normally by double-clicking
4. No Python, no installations, no terminal needed.

---

## Instructions for Windows users

1. Download `NurseShiftOptimiser.exe`
2. Double-click to run
3. If Windows SmartScreen appears, click **More info → Run anyway**
4. No Python or VS Code needed
