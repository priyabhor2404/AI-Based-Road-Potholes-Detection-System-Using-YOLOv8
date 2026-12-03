import tkinter as tk
from tkinter import messagebox as ms
import sqlite3
from PIL import Image, ImageTk
import re
from subprocess import call

# ---------------- WINDOW ---------------- #
window = tk.Tk()
window.title("Registration Form")

w, h = window.winfo_screenwidth(), window.winfo_screenheight()
window.state("zoomed")

# ---------------- COLORS ---------------- #
form_bg = "#1e293b"
label_color = "#cbd5e1"
entry_bg = "#f1f5f9"
btn_primary = "#2563eb"
btn_hover = "#1d4ed8"
btn_secondary = "#475569"
btn_secondary_hover = "#334155"

# ---------------- BACKGROUND ---------------- #
bg = Image.open("2.1.jpg")
bg = bg.resize((w, h))
bg_img = ImageTk.PhotoImage(bg)

canvas = tk.Canvas(window, width=w, height=h)
canvas.pack(fill="both", expand=True)
canvas.create_image(0, 0, image=bg_img, anchor="nw")
canvas.create_rectangle(0, 0, w, h, fill="black", stipple="gray25")

# ---------------- DATABASE ---------------- #
conn = sqlite3.connect('evaluation.db')
cursor = conn.cursor()
cursor.execute("""CREATE TABLE IF NOT EXISTS registration
(Fullname TEXT, address TEXT, username TEXT, Email TEXT, Phoneno TEXT, Gender TEXT, age TEXT, password TEXT)""")
conn.commit()

# ---------------- VARIABLES ---------------- #
Fullname = tk.StringVar()
address = tk.StringVar()
username = tk.StringVar()
Email = tk.StringVar()
Phoneno = tk.StringVar()
gender = tk.StringVar()
age = tk.StringVar()
password = tk.StringVar()
password1 = tk.StringVar()

# ---------------- VALIDATION ---------------- #
def only_numbers(char):
    return char.isdigit()

validate_cmd = window.register(only_numbers)

def password_check(p):
    return (len(p) >= 6 and any(c.isdigit() for c in p)
            and any(c.isupper() for c in p)
            and any(c.islower() for c in p)
            and any(c in "$@#%" for c in p))

# ---------------- REGISTER ---------------- #
def insert():
    try:
        if gender.get() == "":
            ms.showerror("Error", "Select Gender")
            return

        if not Phoneno.get().isdigit() or len(Phoneno.get()) != 10:
            ms.showerror("Error", "Enter valid 10-digit phone")
            return

        if not age.get().isdigit():
            ms.showerror("Error", "Age must be number")
            return

        if password.get() != password1.get():
            ms.showerror("Error", "Passwords do not match")
            return

        if not password_check(password.get()):
            ms.showerror("Error", "Weak password")
            return

        cursor.execute("INSERT INTO registration VALUES (?,?,?,?,?,?,?,?)",
                       (Fullname.get(), address.get(), username.get(),
                        Email.get(), Phoneno.get(), gender.get(),
                        age.get(), password.get()))
        conn.commit()

        ms.showinfo("Success", "Registered Successfully")

    except Exception as e:
        ms.showerror("Error", str(e))

# ---------------- FORM ---------------- #
form = tk.Frame(window, bg=form_bg)
form.place(relx=0.5, rely=0.5, anchor="center", width=720, height=600)

tk.Label(form, text="User Registration",
         font=("Segoe UI", 26, "bold"),
         bg=form_bg, fg="white").place(x=200, y=20)

# ---------------- FIELD ---------------- #
def field(label, var, y, show=None, numeric=False):
    tk.Label(form, text=label,
             font=("Segoe UI", 12),
             bg=form_bg, fg=label_color).place(x=50, y=y)

    entry = tk.Entry(form, textvariable=var,
                     font=("Segoe UI", 12),
                     bg=entry_bg)

    if numeric:
        entry.config(validate="key",
                     validatecommand=(validate_cmd, '%S'))

    entry.place(x=260, y=y, width=320, height=32)

    if show:
        entry.config(show=show)
    return entry

field("Full Name", Fullname, 90)
field("Address", address, 130)
field("Email", Email, 170)
field("Phone", Phoneno, 210, numeric=True)

# ---------------- GENDER ---------------- #
tk.Label(form, text="Gender",
         bg=form_bg, fg=label_color).place(x=50, y=250)

tk.Radiobutton(form, text="Male", variable=gender, value="Male",
               bg=form_bg, fg="white").place(x=260, y=250)

tk.Radiobutton(form, text="Female", variable=gender, value="Female",
               bg=form_bg, fg="white").place(x=340, y=250)

field("Age", age, 290, numeric=True)
field("Username", username, 330)

pass_entry = field("Password", password, 370, "*")
confirm_entry = field("Confirm Password", password1, 410, "*")

# ---------------- SHOW PASSWORD ---------------- #
def toggle():
    if pass_entry.cget("show") == "":
        pass_entry.config(show="*")
        confirm_entry.config(show="*")
    else:
        pass_entry.config(show="")
        confirm_entry.config(show="")

tk.Checkbutton(form, text="Show Password",
               command=toggle,
               bg=form_bg, fg="white").place(x=260, y=450)

# ---------------- BUTTON FUNCTIONS ---------------- #
def go_login():
    window.destroy()
    call(["python", "login.py"])

# ---------------- BUTTON STYLE ---------------- #
def style_button(btn, normal, hover):
    btn.bind("<Enter>", lambda e: btn.config(bg=hover))
    btn.bind("<Leave>", lambda e: btn.config(bg=normal))

# ---------------- BUTTON FRAME ---------------- #
btn_frame = tk.Frame(form, bg=form_bg)
btn_frame.place(relx=0.5, y=520, anchor="center")

# REGISTER BUTTON
register_btn = tk.Button(btn_frame, text="REGISTER",
                         command=insert,
                         font=("Segoe UI", 13, "bold"),
                         bg=btn_primary, fg="white",
                         width=15, bd=0, cursor="hand2")
register_btn.grid(row=0, column=0, padx=20)
style_button(register_btn, btn_primary, btn_hover)

# SIGN IN BUTTON
login_btn = tk.Button(btn_frame, text="SIGN IN",
                      command=go_login,
                      font=("Segoe UI", 13, "bold"),
                      bg=btn_secondary, fg="white",
                      width=12, bd=0, cursor="hand2")
login_btn.grid(row=0, column=1, padx=20)
style_button(login_btn, btn_secondary, btn_secondary_hover)

# ---------------- RUN ---------------- #
window.mainloop()