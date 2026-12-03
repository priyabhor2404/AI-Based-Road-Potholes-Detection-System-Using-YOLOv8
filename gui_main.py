# -*- coding: utf-8 -*-
import tkinter as tk
from PIL import Image, ImageTk
from subprocess import call

# ----------------- Main Window ----------------- #
root = tk.Tk()
root.title("Road Pothole Detection")

w, h = root.winfo_screenwidth(), root.winfo_screenheight()
root.state("zoomed")
root.resizable(True, True)

# ----------------- Background ----------------- #
bg = Image.open("2.1.jpg")
bg = bg.resize((w, h), Image.Resampling.LANCZOS)
bg_img = ImageTk.PhotoImage(bg)

canvas = tk.Canvas(root, width=w, height=h)
canvas.pack(fill="both", expand=True)
canvas.create_image(0, 0, image=bg_img, anchor="nw")

# Overlay
canvas.create_rectangle(0, 0, w, h, fill="black", stipple="gray25")

# ----------------- Title ----------------- #
canvas.create_text(w//2, 120,
                   text="ROAD POTHOLE DETECTION",
                   fill="white",
                   font=("Segoe UI", 38, "bold"))

canvas.create_text(w//2, 180,
                   text="Smart Road Monitoring System",
                   fill="#dddddd",
                   font=("Segoe UI", 16))

# ----------------- Card ----------------- #
shadow = tk.Frame(root, bg="#000000")
shadow.place(relx=0.5, rely=0.55, anchor="center", width=460, height=420)

border = tk.Frame(root, bg="#ff4d4d")
border.place(relx=0.5, rely=0.55, anchor="center", width=450, height=410)

card = tk.Frame(root, bg="#1a1a1a")
card.place(relx=0.5, rely=0.55, anchor="center", width=430, height=390)

# ----------------- Card Title ----------------- #
tk.Label(card, text="Welcome",
         bg="#1a1a1a", fg="white",
         font=("Segoe UI", 20, "bold")
         ).place(relx=0.5, y=40, anchor="center")

tk.Label(card, text="Access the system",
         bg="#1a1a1a", fg="#bbbbbb",
         font=("Segoe UI", 11)
         ).place(relx=0.5, y=75, anchor="center")

tk.Frame(card, bg="#ff4d4d", height=2, width=300)\
    .place(relx=0.5, y=105, anchor="center")

# ----------------- Animated Text ----------------- #
status_label = tk.Label(card,
                        text="",
                        bg="#1a1a1a",
                        fg="#00ffcc",
                        font=("Segoe UI", 11, "bold"))
status_label.place(relx=0.5, y=140, anchor="center")

messages = [
    "⏳ Initializing System...",
    "✔ System Ready",
    "✔ Secure Access Enabled",
    "✔ Monitoring Active"
]

def animate_text(i=0):
    status_label.config(text=messages[i])
    root.after(1500, animate_text, (i+1) % len(messages))

animate_text()

# ----------------- Info Lines ----------------- #
def create_info(text, y):
    tk.Label(card,
             text=text,
             bg="#1a1a1a",
             fg="#dddddd",
             font=("Segoe UI", 10)
             ).place(relx=0.5, y=y, anchor="center")



# ----------------- Button Hover ----------------- #
def hover_in(e):
    e.widget.config(bg="#ff1a1a")

def hover_out(e, color):
    e.widget.config(bg=color)

# ----------------- Button Animation ----------------- #
def pulse(btn, grow=True):
    if grow:
        btn.config(width=24)
    else:
        btn.config(width=23)
    root.after(500, pulse, btn, not grow)

# ----------------- Commands ----------------- #
def Login():
    call(["python", "login.py"])

def Register():
    call(["python", "registration.py"])

def Exit():
    root.destroy()

# ----------------- Buttons ----------------- #
def create_btn(text, cmd, y, color):
    btn = tk.Button(card,
                    text=text,
                    command=cmd,
                    font=("Segoe UI", 13, "bold"),
                    bg=color,
                    fg="white",
                    bd=0,
                    cursor="hand2")
    btn.place(relx=0.5, y=y, anchor="center", width=230, height=45)

    btn.bind("<Enter>", hover_in)
    btn.bind("<Leave>", lambda e: hover_out(e, color))

    pulse(btn)

# ✅ Proper aligned positions
create_btn("LOGIN", Login, 240, "#ff4d4d")
create_btn("REGISTER", Register, 300, "#ff4d4d")
create_btn("EXIT", Exit, 360, "#444444")

# ----------------- Footer ----------------- #
canvas.create_text(w//2, h-30,
                   text="© 2026 Road Safety System",
                   fill="#aaaaaa",
                   font=("Segoe UI", 12))

# ----------------- Run ----------------- #
root.mainloop()