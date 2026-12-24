import glob
import os
import re
import shutil
import subprocess
import threading
import tkinter as tk
from tkinter import messagebox

TEMP_DIR = os.path.expanduser("~/.cache/yt_voice_changer")
os.makedirs(TEMP_DIR, exist_ok=True)

DOWNLOAD_DIR = os.path.expanduser("~/storage/downloads")
if not os.path.exists(DOWNLOAD_DIR):
    DOWNLOAD_DIR = os.getcwd()


def safe_filename(name):
    return re.sub(r'[\\/*?:"<>|]', "", name).strip()[:60] or "video"


def build_atempo_chain(factor):
    """Σπάει το atempo σε αλυσίδα ώστε να μένει πάντα στο έγκυρο όριο [0.5, 2.0]."""
    filters = []
    while factor > 2.0:
        filters.append("atempo=2.0")
        factor /= 2.0
    while factor < 0.5:
        filters.append("atempo=0.5")
        factor /= 0.5
    filters.append(f"atempo={factor:.4f}")
    return ",".join(filters)


class VoiceChangerX11App:
    def __init__(self, root):
        self.root = root
        self.root.title("YouTube Voice Changer (X11)")
        self.root.configure(bg="#1e1e2e")
        self.root.geometry("540x760")

        self.cached_url = None
        self.cached_source = None
        self.cached_title = "video"
        self.preview_file = os.path.join(TEMP_DIR, "preview_result.mp4")
        self.player_proc = None

        # Τίτλος
        tk.Label(
            root, text="YouTube Voice Changer (X11)",
            font=("Sans", 16, "bold"), fg="#cdd6f4", bg="#1e1e2e"
        ).pack(pady=(14, 8))

        # Πεδίο URL
        tk.Label(
            root, text="Σύνδεσμος YouTube:",
            font=("Sans", 11), fg="#bac2de", bg="#1e1e2e"
        ).pack(anchor="w", padx=18)

        self.url_entry = tk.Entry(root, font=("Sans", 12), bg="#313244", fg="#ffffff", insertbackground="#ffffff")
        self.url_entry.pack(fill="x", padx=18, pady=(4, 12))

        # Έτοιμα Presets
        tk.Label(
            root, text="Γρήγορα Presets:",
            font=("Sans", 11), fg="#bac2de", bg="#1e1e2e"
        ).pack(anchor="w", padx=18)

        preset_frame = tk.Frame(root, bg="#1e1e2e")
        preset_frame.pack(fill="x", padx=18, pady=(4, 12))

        presets = [
            ("Κανονική", 1.0, 1.0, False),
            ("Nightcore", 1.25, 1.20, False),
            ("Σκίουρος", 1.45, 1.0, False),
            ("Μπάσα", 0.72, 1.0, False),
            ("Slowed+Echo", 0.82, 0.85, True),
        ]
        for label, p, s, e in presets:
            tk.Button(
                preset_frame, text=label, font=("Sans", 9, "bold"),
                bg="#45475a", fg="#ffffff", relief="flat", padx=6, pady=4,
                command=lambda p=p, s=s, e=e: self.apply_preset(p, s, e)
            ).pack(side="left", padx=3, expand=True, fill="x")

        # Slider Τόνου (Pitch)
        self.pitch_var = tk.DoubleVar(value=1.25)
        self.pitch_label = tk.Label(
            root, text="Τόνος φωνής (Pitch): 1.25x",
            font=("Sans", 11, "bold"), fg="#89b4fa", bg="#1e1e2e"
        )
        self.pitch_label.pack(anchor="w", padx=18, pady=(6, 0))

        tk.Scale(
            root, from_=0.50, to=2.00, resolution=0.05, orient="horizontal",
            variable=self.pitch_var, showvalue=False, bg="#1e1e2e", fg="#ffffff",
            troughcolor="#313244", highlightthickness=0,
            command=lambda v: self.pitch_label.config(text=f"Τόνος φωνής (Pitch): {float(v):.2f}x")
        ).pack(fill="x", padx=18, pady=(2, 10))

        # Slider Ταχύτητας (Speed)
        self.speed_var = tk.DoubleVar(value=1.00)
        self.speed_label = tk.Label(
            root, text="Ταχύτητα (Speed): 1.00x (1.00x = γρήγορη αντιγραφή εικόνας)",
            font=("Sans", 11, "bold"), fg="#a6e3a1", bg="#1e1e2e"
        )
        self.speed_label.pack(anchor="w", padx=18, pady=(4, 0))

        tk.Scale(
            root, from_=0.50, to=2.00, resolution=0.05, orient="horizontal",
            variable=self.speed_var, showvalue=False, bg="#1e1e2e", fg="#ffffff",
            troughcolor="#313244", highlightthickness=0,
            command=lambda v: self.speed_label.config(text=f"Ταχύτητα (Speed): {float(v):.2f}x")
        ).pack(fill="x", padx=18, pady=(2, 10))

        # Επιλογή Ηχούς
        self.echo_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            root, text="Προσθήκη Ηχούς (Echo / Reverb)",
            variable=self.echo_var, font=("Sans", 11),
            fg="#cdd6f4", bg="#1e1e2e", selectcolor="#313244",
            activebackground="#1e1e2e", activeforeground="#ffffff"
        ).pack(anchor="w", padx=18, pady=(2, 14))

        # Κουμπιά Ενεργειών
        self.process_btn = tk.Button(
            root, text="1. Επεξεργασία (Προσωρινό αρχείο)",
            font=("Sans", 12, "bold"), bg="#89b4fa", fg="#11111b",
            height=2, command=self.start_processing
        )
        self.process_btn.pack(fill="x", padx=18, pady=5)

        self.preview_btn = tk.Button(
            root, text="2. Προβολή & Ακρόαση σε X11 (mpv)",
            font=("Sans", 12, "bold"), bg="#f9e2af", fg="#11111b",
            height=2, state="disabled", command=self.play_preview
        )
        self.preview_btn.pack(fill="x", padx=18, pady=5)

        self.save_btn = tk.Button(
            root, text="3. Μόνιμη Αποθήκευση στα Downloads",
            font=("Sans", 12, "bold"), bg="#a6e3a1", fg="#11111b",
            height=2, state="disabled", command=self.save_permanently
        )
        self.save_btn.pack(fill="x", padx=18, pady=5)

        self.clear_btn = tk.Button(
            root, text="Καθαρισμός Προσωρινών Αρχείων (Cache)",
            font=("Sans", 10), bg="#f38ba8", fg="#11111b",
            height=1, command=self.clear_temp
        )
        self.clear_btn.pack(fill="x", padx=18, pady=(12, 6))

        # Κατάσταση
        self.status_label = tk.Label(
            root, text=f"Προσωρινός φάκελος:\n{TEMP_DIR}",
            font=("Sans", 10), fg="#a6adc8", bg="#1e1e2e",
            wraplength=500, justify="center"
        )
        self.status_label.pack(padx=18, pady=10)

    def apply_preset(self, pitch, speed, echo):
        self.pitch_var.set(pitch)
        self.speed_var.set(speed)
        self.echo_var.set(echo)
        self.pitch_label.config(text=f"Τόνος φωνής (Pitch): {pitch:.2f}x")
        self.speed_label.config(text=f"Ταχύτητα (Speed): {speed:.2f}x")

    def set_status(self, text, color="#a6adc8"):
        self.root.after(0, lambda: self.status_label.config(text=text, fg=color))

    def set_buttons(self, processing=False, has_preview=False):
        def _update():
            self.process_btn.config(state="disabled" if processing else "normal")
            self.clear_btn.config(state="disabled" if processing else "normal")
            p_state = "normal" if (not processing and has_preview) else "disabled"
            self.preview_btn.config(state=p_state)
            self.save_btn.config(state=p_state)
        self.root.after(0, _update)

    def start_processing(self):
        url = self.url_entry.get().strip()
        if not url:
            messagebox.showwarning("Προσοχή", "Επικόλλησε πρώτα έναν σύνδεσμο YouTube.")
            return

        pitch = self.pitch_var.get()
        speed = self.speed_var.get()
        echo = self.echo_var.get()

        self.set_buttons(processing=True, has_preview=False)
        threading.Thread(
            target=self.worker_process,
            args=(url, pitch, speed, echo),
            daemon=True
        ).start()

    def worker_process(self, url, pitch, speed, echo):
        try:
            # Βήμα 1: Κατέβασμα μόνο αν άλλαξε το URL ή λείπει το προσωρινό αρχείο
            if url != self.cached_url or not self.cached_source or not os.path.exists(self.cached_source):
                self.set_status("[1/2] Κατέβασμα βίντεο στον προσωρινό φάκελο...", "#f9e2af")
                for old in glob.glob(os.path.join(TEMP_DIR, "source_video.*")):
                    os.remove(old)

                dl_cmd = [
                    "yt-dlp",
                    "--js-runtimes", "node",
                    "--no-playlist",
                    "-f", "bv*[ext=mp4]+ba[ext=m4a]/bv*+ba/b",
                    "--merge-output-format", "mp4",
                    "-o", os.path.join(TEMP_DIR, "source_video.%(ext)s"),
                    "--print", "title",
                    "--print", "after_move:filepath",
                    "--no-simulate",
                    "-q",
                    url,
                ]
                dl_res = subprocess.run(dl_cmd, capture_output=True, text=True)
                if dl_res.returncode != 0:
                    raise RuntimeError(f"Σφάλμα yt-dlp:\n{dl_res.stderr.strip()}")

                lines = [l.strip() for l in dl_res.stdout.splitlines() if l.strip()]
                self.cached_title = safe_filename(lines[0]) if lines else "video"
                src = lines[-1] if len(lines) >= 2 and os.path.exists(lines[-1]) else None
                if not src:
                    matches = glob.glob(os.path.join(TEMP_DIR, "source_video.*"))
                    if not matches:
                        raise RuntimeError("Δεν βρέθηκε το κατεβασμένο αρχείο.")
                    src = matches[0]

                self.cached_source = src
                self.cached_url = url
            else:
                self.set_status("Χρήση ήδη κατεβασμένου βίντεο (από cache)...", "#89dceb")

            # Βήμα 2: Εφαρμογή φίλτρων στο προσωρινό αρχείο προεπισκόπησης
            self.set_status("[2/2] Επεξεργασία φωνής στο προσωρινό αρχείο...", "#89dceb")

            tempo_needed = speed / pitch
            atempo_str = build_atempo_chain(tempo_needed)
            af_parts = [
                "aresample=44100",
                f"asetrate=44100*{pitch:.4f}",
                "aresample=44100",
                atempo_str,
            ]
            if echo:
                af_parts.append("aecho=0.8:0.88:60|120:0.4|0.25")
            audio_filter = ",".join(af_parts)

            ff_cmd = ["ffmpeg", "-y", "-i", self.cached_source]
            if abs(speed - 1.0) > 0.01:
                ff_cmd += ["-vf", f"setpts=PTS/{speed:.4f}", "-c:v", "libx264", "-preset", "ultrafast"]
            else:
                ff_cmd += ["-c:v", "copy"]

            ff_cmd += ["-af", audio_filter, "-c:a", "aac", "-b:a", "192k", self.preview_file]

            ff_res = subprocess.run(ff_cmd, capture_output=True, text=True)
            if ff_res.returncode != 0:
                raise RuntimeError(f"Σφάλμα FFmpeg:\n{ff_res.stderr[-350:]}")

            self.set_status(
                f"Έτοιμο το προσωρινό αρχείο!\nΤόνος: {pitch:.2f}x | Ταχύτητα: {speed:.2f}x\n"
                "Πάτα 'Προβολή' για δοκιμή ή 'Αποθήκευση' αν σου αρέσει.",
                "#a6e3a1",
            )
            self.set_buttons(processing=False, has_preview=True)

        except Exception as e:
            self.set_status("Παρουσιάστηκε σφάλμα.", "#f38ba8")
            self.set_buttons(processing=False, has_preview=os.path.exists(self.preview_file))
            self.root.after(0, lambda err=str(e): messagebox.showerror("Σφάλμα", err))

    def play_preview(self):
        if not os.path.exists(self.preview_file):
            messagebox.showwarning("Προσοχή", "Δεν υπάρχει ακόμα προσωρινό αρχείο.")
            return
        if self.player_proc and self.player_proc.poll() is None:
            self.player_proc.terminate()
        try:
            self.player_proc = subprocess.Popen(
                ["mpv", "--force-window=yes", "--vo=x11", self.preview_file]
            )
        except FileNotFoundError:
            messagebox.showerror("Λείπει το mpv", "Εγκατάστησε το mpv-x:\npkg install mpv-x")

    def save_permanently(self):
        if not os.path.exists(self.preview_file):
            return
        p = self.pitch_var.get()
        s = self.speed_var.get()
        out_name = f"{self.cached_title}_p{p:.2f}_s{s:.2f}.mp4"
        dest = os.path.join(DOWNLOAD_DIR, out_name)
        shutil.copy2(self.preview_file, dest)
        self.set_status(f"Αποθηκεύτηκε μόνιμα στα Downloads:\n{out_name}", "#a6e3a1")
        messagebox.showinfo("Αποθηκεύτηκε", f"Το αρχείο αντιγράφηκε στο:\n{dest}")

    def clear_temp(self):
        if self.player_proc and self.player_proc.poll() is None:
            self.player_proc.terminate()
        for f in glob.glob(os.path.join(TEMP_DIR, "*")):
            try:
                os.remove(f)
            except OSError:
                pass
        self.cached_url = None
        self.cached_source = None
        self.set_buttons(processing=False, has_preview=False)
        self.set_status("Τα προσωρινά αρχεία διαγράφηκαν.", "#f9e2af")


if __name__ == "__main__":
    root = tk.Tk()
    app = VoiceChangerX11App(root)
    root.mainloop()
