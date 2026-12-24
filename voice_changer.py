import glob
import os
import re
import subprocess

VOICE_EFFECTS = {
    "1": ("Ψιλή φωνή (Σκίουρος)", "aresample=44100,asetrate=44100*1.45,aresample=44100,atempo=0.69"),
    "2": ("Βαθιά φωνή (Μπάσα)", "aresample=44100,asetrate=44100*0.72,aresample=44100,atempo=1.39"),
    "3": ("Φωνή Ρομπότ", "aresample=44100,aecho=0.8:0.88:6:0.4,asetrate=44100*0.9,aresample=44100,atempo=1.11"),
    "4": ("Ηχώ (Σπήλαιο)", "aecho=0.8:0.9:500|1000:0.4|0.2"),
}

DOWNLOAD_DIR = os.path.expanduser("~/storage/downloads")
if not os.path.exists(DOWNLOAD_DIR):
    DOWNLOAD_DIR = os.getcwd()

def safe_filename(name):
    return re.sub(r'[\\/*?:"<>|]', "", name).strip()[:60] or "video"

def main():
    print("\n=== Αλλαγή Φωνής YouTube (Termux) ===")
    url = input("Επικόλλησε τον σύνδεσμο YouTube: ").strip()
    if not url:
        print("Δεν έδωσες σύνδεσμο.")
        return

    print("\nΕπίλεξε εφέ φωνής:")
    for key, (label, _) in VOICE_EFFECTS.items():
        print(f"  {key}. {label}")

    choice = input("\nΕπιλογή (1-4): ").strip()
    if choice not in VOICE_EFFECTS:
        print("Μη έγκυρη επιλογή.")
        return

    effect_name, audio_filter = VOICE_EFFECTS[choice]
    temp_pattern = os.path.join(DOWNLOAD_DIR, "temp_yt_dl.*")
    for old in glob.glob(temp_pattern):
        try:
            os.remove(old)
        except OSError:
            pass

    try:
        print("\n[1/2] Κατέβασμα βίντεο...")
        dl_cmd = [
            "yt-dlp",
            "--js-runtimes", "node",
            "--no-playlist",
            "-f", "bv*[ext=mp4]+ba[ext=m4a]/bv*+ba/b",
            "--merge-output-format", "mp4",
            "-o", os.path.join(DOWNLOAD_DIR, "temp_yt_dl.%(ext)s"),
            "--print", "title",
            "--print", "after_move:filepath",
            "--no-simulate",
            "-q",
            url,
        ]
        dl_res = subprocess.run(dl_cmd, capture_output=True, text=True)
        if dl_res.returncode != 0:
            print("Σφάλμα κατά το κατέβασμα:\n", dl_res.stderr.strip())
            return

        lines = [line.strip() for line in dl_res.stdout.splitlines() if line.strip()]
        title = safe_filename(lines[0]) if lines else "video"
        temp_file = lines[-1] if len(lines) >= 2 and os.path.exists(lines[-1]) else None

        if not temp_file:
            matches = glob.glob(temp_pattern)
            if not matches:
                print("Δεν βρέθηκε το προσωρινό αρχείο βίντεο.")
                return
            temp_file = matches[0]

        output_file = os.path.join(DOWNLOAD_DIR, f"{title}_voice.mp4")

        print(f"[2/2] Εφαρμογή εφέ ({effect_name})...")
        ff_cmd = [
            "ffmpeg", "-y",
            "-i", temp_file,
            "-c:v", "copy",
            "-af", audio_filter,
            "-c:a", "aac", "-b:a", "192k",
            output_file,
        ]
        ff_res = subprocess.run(ff_cmd, capture_output=True, text=True)
        if ff_res.returncode != 0:
            print("Σφάλμα FFmpeg:\n", ff_res.stderr[-400:])
            return

        print(f"\nΕΤΟΙΜΟ! Αποθηκεύτηκε στα Downloads ως:\n{os.path.basename(output_file)}")

    except Exception as e:
        print(f"\nΣφάλμα: {e}")
    finally:
        for old in glob.glob(temp_pattern):
            try:
                os.remove(old)
            except OSError:
                pass

if __name__ == "__main__":
    main()
