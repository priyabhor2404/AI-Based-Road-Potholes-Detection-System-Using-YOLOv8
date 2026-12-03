import tkinter as tk
from tkinter import messagebox as ms
import sqlite3
from PIL import Image, ImageTk
from subprocess import call

# ---------------- WINDOW ---------------- #
root = tk.Tk()
root.title("Login")

w, h = root.winfo_screenwidth(), root.winfo_screenheight()
root.state("zoomed")

# ---------------- COLORS ---------------- #
card_bg = "#1e293b"
accent = "#3b82f6"
text_light = "#e2e8f0"
entry_bg = "#f1f5f9"

# ---------------- BACKGROUND ---------------- #
bg = Image.open("2.1.jpg")
bg = bg.resize((w, h))
bg_img = ImageTk.PhotoImage(bg)

canvas = tk.Canvas(root, width=w, height=h)
canvas.pack(fill="both", expand=True)
canvas.create_image(0, 0, image=bg_img, anchor="nw")
canvas.create_rectangle(0, 0, w, h, fill="black", stipple="gray25")

# ---------------- VARIABLES ---------------- #
username = tk.StringVar()
password = tk.StringVar()

# ---------------- LOGIN FUNCTION ---------------- #
def login():
    with sqlite3.connect('evaluation.db') as db:
        c = db.cursor()
        c.execute("CREATE TABLE IF NOT EXISTS registration"
                  "(Fullname TEXT, address TEXT, username TEXT, Email TEXT, Phoneno TEXT, Gender TEXT, age TEXT, password TEXT)")
        
        c.execute("SELECT * FROM registration WHERE username=? AND password=?",
                  (username.get(), password.get()))
        result = c.fetchall()

        if result:
            ms.showinfo("Success", "Login Successful")
            root.destroy()
            call(["python", "testing.py"])
        else:
            ms.showerror("Error", "Invalid Username or Password")

# ---------------- GO REGISTER ---------------- #
def go_register(event):
    root.destroy()
    call(["python", "registration.py"])

# ---------------- CARD ---------------- #
card = tk.Frame(root, bg=card_bg)
card.place(relx=0.5, rely=0.5, anchor="center", width=400, height=420)

# ---------------- TITLE ---------------- #
tk.Label(card, text="Welcome Back",
         font=("Segoe UI", 22, "bold"),
         bg=card_bg, fg="white").pack(pady=20)

tk.Label(card, text="Login to your account",
         font=("Segoe UI", 10),
         bg=card_bg, fg="#94a3b8").pack()

# ---------------- INPUT ---------------- #
def input_field(label, var, show=None):
    tk.Label(card, text=label,
             bg=card_bg, fg=text_light,
             font=("Segoe UI", 10)).pack(anchor="w", padx=40, pady=(15, 0))

    entry = tk.Entry(card,
                     textvariable=var,
                     font=("Segoe UI", 12),
                     bg=entry_bg,
                     relief="flat")
    entry.pack(padx=40, fill="x", ipady=6)

    if show:
        entry.config(show=show)
    return entry

user_entry = input_field("Username", username)
pass_entry = input_field("Password", password, "*")

# ---------------- SHOW PASSWORD ---------------- #
def toggle_password():
    if pass_entry.cget("show") == "":
        pass_entry.config(show="*")
    else:
        pass_entry.config(show="")

tk.Checkbutton(card, text="Show Password",
               command=toggle_password,
               bg=card_bg, fg="white",
               activebackground=card_bg).pack(anchor="w", padx=40, pady=5)

# ---------------- LOGIN BUTTON ---------------- #
login_btn = tk.Button(card, text="LOGIN",
                      command=login,
                      font=("Segoe UI", 14, "bold"),
                      bg=accent, fg="white",
                      bd=0, cursor="hand2")
login_btn.pack(pady=20, ipadx=10, ipady=5)

# Hover effect
def on_enter(e): login_btn.config(bg="#2563eb")
def on_leave(e): login_btn.config(bg=accent)

login_btn.bind("<Enter>", on_enter)
login_btn.bind("<Leave>", on_leave)

# ---------------- CREATE ACCOUNT LINK ---------------- #
frame_link = tk.Frame(card, bg=card_bg)
frame_link.pack(pady=10)

tk.Label(frame_link,
         text="Don't have an account?",
         bg=card_bg, fg="#94a3b8",
         font=("Segoe UI", 10)).pack(side="left")

link = tk.Label(frame_link,
                text=" Create one",
                bg=card_bg,
                fg=accent,
                font=("Segoe UI", 10, "bold"),
                cursor="hand2")
link.pack(side="left")

# Hover effect for link
def link_enter(e): link.config(fg="#60a5fa")
def link_leave(e): link.config(fg=accent)

link.bind("<Enter>", link_enter)
link.bind("<Leave>", link_leave)
link.bind("<Button-1>", go_register)

# ---------------- RUN ---------------- #
root.mainloop()