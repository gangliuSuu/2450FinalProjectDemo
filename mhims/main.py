#!/usr/bin/env python3
"""
MHIMS — Mental Health Information Management System (Teaching Edition)
GUI: Tkinter (stdlib) | DB: SQLite (stdlib) | No third-party deps

Accounts (seeded on first run):
  - admin / admin123  (role: admin)
  - drsmith / doctor123 (role: doctor)

Run:
  python -m mhims
  or
  python mhims/main.py
"""
import tkinter as tk
from tkinter import ttk, messagebox
import sqlite3, hashlib
from datetime import datetime

DB_PATH = "mhims.db"

# ---------------------- DB LAYER ----------------------
def get_conn():
    return sqlite3.connect(DB_PATH)

def sha256(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT UNIQUE NOT NULL,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('admin','doctor'))
);
CREATE TABLE IF NOT EXISTS patients (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  dob TEXT,                 -- YYYY-MM-DD
  note TEXT,
  doctor_id INTEGER,
  FOREIGN KEY (doctor_id) REFERENCES users(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_pat_name ON patients(name);
CREATE INDEX IF NOT EXISTS idx_pat_doctor ON patients(doctor_id);
"""

SEED_USERS = [
    ("admin", sha256("admin123"), "admin"),
    ("drsmith", sha256("doctor123"), "doctor"),
]

def init_db():
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        # seed if empty
        cur = conn.execute("SELECT COUNT(*) FROM users")
        n = cur.fetchone()[0]
        if n == 0:
            conn.executemany(
                "INSERT INTO users(username,password_hash,role) VALUES(?,?,?)",
                SEED_USERS
            )

def verify_user(username: str, password: str):
    with get_conn() as conn:
        cur = conn.execute("SELECT id, password_hash, role FROM users WHERE username=?", (username,))
        row = cur.fetchone()
        if not row:
            return None
        uid, phash, role = row
        if sha256(password) == phash:
            return {"id": uid, "username": username, "role": role}
        return None

def list_doctors():
    with get_conn() as conn:
        cur = conn.execute("SELECT id, username FROM users WHERE role='doctor' ORDER BY username")
        return cur.fetchall()

def create_user(username: str, password: str, role: str):
    try:
        with get_conn() as conn:
            conn.execute(
                "INSERT INTO users(username,password_hash,role) VALUES(?,?,?)",
                (username, sha256(password), role)
            )
        return True, None
    except sqlite3.IntegrityError:
        return False, f"Username already exists: {username}"
    except Exception as e:
        return False, str(e)

def list_patients(current_user):
    with get_conn() as conn:
        if current_user["role"] == "doctor":
            cur = conn.execute("""
                SELECT p.id, p.name, p.dob, COALESCE(p.note,''), COALESCE(u.username,'(unassigned)')
                FROM patients p LEFT JOIN users u ON p.doctor_id=u.id
                WHERE p.doctor_id=?
                ORDER BY p.name
            """, (current_user["id"],))
        else:
            cur = conn.execute("""
                SELECT p.id, p.name, p.dob, COALESCE(p.note,''), COALESCE(u.username,'(unassigned)')
                FROM patients p LEFT JOIN users u ON p.doctor_id=u.id
                ORDER BY p.name
            """)
        return cur.fetchall()

def add_patient(name: str, dob: str, note: str, doctor_id: int | None):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO patients(name, dob, note, doctor_id) VALUES(?,?,?,?)",
            (name, dob or None, note or None, doctor_id)
        )

def get_patient(pid: int):
    with get_conn() as conn:
        cur = conn.execute("SELECT id, name, dob, note, doctor_id FROM patients WHERE id=?", (pid,))
        return cur.fetchone()

def update_patient(pid: int, name: str, dob: str, note: str, doctor_id: int | None):
    with get_conn() as conn:
        conn.execute(
            "UPDATE patients SET name=?, dob=?, note=?, doctor_id=? WHERE id=?",
            (name, dob or None, note or None, doctor_id, pid)
        )

def delete_patient(pid: int):
    with get_conn() as conn:
        conn.execute("DELETE FROM patients WHERE id=?", (pid,))

# ---------------------- GUI HELPERS ----------------------
def validate_date_or_empty(s: str) -> bool:
    if not s:
        return True
    try:
        datetime.strptime(s, "%Y-%m-%d")
        return True
    except ValueError:
        return False

# ---------------------- DIALOGS ----------------------
class UserCreateDialog(tk.Toplevel):
    def __init__(self, master):
        super().__init__(master)
        self.title("Create User")
        self.resizable(False, False)
        self.result = None

        frm = ttk.Frame(self, padding=12)
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text="Username").grid(row=0, column=0, sticky="e", padx=6, pady=6)
        ttk.Label(frm, text="Password").grid(row=1, column=0, sticky="e", padx=6, pady=6)
        ttk.Label(frm, text="Role").grid(row=2, column=0, sticky="e", padx=6, pady=6)

        self.ent_user = ttk.Entry(frm, width=24)
        self.ent_pwd = ttk.Entry(frm, width=24, show="*")
        self.role = tk.StringVar(value="doctor")
        role_cb = ttk.Combobox(frm, textvariable=self.role, values=["admin", "doctor"], state="readonly", width=22)

        self.ent_user.grid(row=0, column=1, pady=6)
        self.ent_pwd.grid(row=1, column=1, pady=6)
        role_cb.grid(row=2, column=1, pady=6)

        btns = ttk.Frame(frm)
        btns.grid(row=3, column=0, columnspan=2, pady=10)
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="right", padx=4)
        ttk.Button(btns, text="Create", command=self.on_ok).pack(side="right", padx=4)

        self.grab_set()
        self.ent_user.focus_set()

    def on_ok(self):
        u = self.ent_user.get().strip()
        p = self.ent_pwd.get().strip()
        r = self.role.get().strip()
        if not u or not p:
            messagebox.showwarning("Warning", "Username and password cannot be empty")
            return
        self.result = (u, p, r)
        self.destroy()

class PatientDialog(tk.Toplevel):
    def __init__(self, master, current_user, patient=None):
        super().__init__(master)
        self.title("Patient Information")
        self.resizable(False, False)
        self.result = None
        self.current_user = current_user
        self.patient = patient

        frm = ttk.Frame(self, padding=12)
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text="Name*").grid(row=0, column=0, sticky="e", padx=6, pady=6)
        ttk.Label(frm, text="DOB (YYYY-MM-DD)").grid(row=1, column=0, sticky="e", padx=6, pady=6)
        ttk.Label(frm, text="Note").grid(row=2, column=0, sticky="ne", padx=6, pady=6)
        ttk.Label(frm, text="Doctor").grid(row=3, column=0, sticky="e", padx=6, pady=6)

        self.ent_name = ttk.Entry(frm, width=30)
        self.ent_dob = ttk.Entry(frm, width=30)
        self.txt_note = tk.Text(frm, width=30, height=6)

        self.doctors = list_doctors()
        self.doctor_var = tk.StringVar()
        values = [f"{uid}:{uname}" for uid, uname in self.doctors]
        self.cmb_doctor = ttk.Combobox(frm, textvariable=self.doctor_var, values=values, width=28, state="readonly")

        if self.current_user["role"] == "doctor":
            self.cmb_doctor.set(f"{self.current_user['id']}:{self.current_user['username']}")
            self.cmb_doctor.configure(state="disabled")

        self.ent_name.grid(row=0, column=1, pady=6)
        self.ent_dob.grid(row=1, column=1, pady=6)
        self.txt_note.grid(row=2, column=1, pady=6)
        self.cmb_doctor.grid(row=3, column=1, pady=6)

        if patient:
            pid, name, dob, note, doctor_id = patient
            self.ent_name.insert(0, name)
            if dob: self.ent_dob.insert(0, dob)
            if note: self.txt_note.insert("1.0", note)
            if doctor_id is not None:
                for uid, uname in self.doctors:
                    if uid == doctor_id:
                        self.cmb_doctor.set(f"{uid}:{uname}")
                        break

        btns = ttk.Frame(frm)
        btns.grid(row=4, column=0, columnspan=2, pady=10)
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="right", padx=4)
        ttk.Button(btns, text="Save", command=self.on_ok).pack(side="right", padx=4)

        self.grab_set()
        self.ent_name.focus_set()

    def on_ok(self):
        name = self.ent_name.get().strip()
        dob = self.ent_dob.get().strip()
        note = self.txt_note.get("1.0", "end").strip()
        if not name:
            messagebox.showwarning("Warning", "Name is required")
            return
        if not validate_date_or_empty(dob):
            messagebox.showwarning("Warning", "DOB must be YYYY-MM-DD or empty")
            return
        doctor_id = None
        if self.current_user["role"] == "doctor":
            doctor_id = self.current_user["id"]
        else:
            if self.doctor_var.get():
                try:
                    doctor_id = int(self.doctor_var.get().split(":")[0])
                except Exception:
                    doctor_id = None
        if self.patient:
            pid = self.patient[0]
            self.result = ("update", pid, name, dob, note, doctor_id)
        else:
            self.result = ("create", name, dob, note, doctor_id)
        self.destroy()

# ---------------------- GUI HELPERS ----------------------
def validate_date_or_empty(s: str) -> bool:
    if not s:
        return True
    try:
        datetime.strptime(s, "%Y-%m-%d")
        return True
    except ValueError:
        return False

# ---------------------- MAIN APP ----------------------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("MHIMS Prototype")
        self.geometry("900x560")
        self.minsize(900, 560)
        self.current_user = None
        self._build_login()

    def _build_login(self):
        for w in self.winfo_children():
            w.destroy()
        frm = ttk.Frame(self, padding=24)
        frm.pack(expand=True)
        ttk.Label(frm, text="Mental Health Information Management System (Teaching Edition)", font=("Arial", 16, "bold")).grid(row=0, column=0, columnspan=2, pady=(0,16))
        ttk.Label(frm, text="Username").grid(row=1, column=0, sticky="e", padx=6, pady=8)
        ttk.Label(frm, text="Password").grid(row=2, column=0, sticky="e", padx=6, pady=8)
        self.ent_user = ttk.Entry(frm, width=28)
        self.ent_pwd = ttk.Entry(frm, show="*", width=28)
        self.ent_user.grid(row=1, column=1, pady=8)
        self.ent_pwd.grid(row=2, column=1, pady=8)
        btn = ttk.Button(frm, text="Login", command=self.on_login)
        btn.grid(row=3, column=0, columnspan=2, pady=12)
        hint = ("Example accounts:\n  admin / admin123  (admin)\n  drsmith / doctor123 (doctor)")
        ttk.Label(frm, text=hint, foreground="#666").grid(row=4, column=0, columnspan=2, pady=6)
        self.ent_user.focus_set()

    def on_login(self):
        u = self.ent_user.get().strip()
        p = self.ent_pwd.get().strip()
        user = verify_user(u, p)
        if not user:
            messagebox.showerror("Login Failed", "Invalid username or password")
            return
        self.current_user = user
        self._build_shell()

    def _build_shell(self):
        for w in self.winfo_children():
            w.destroy()
        top = ttk.Frame(self, padding=(12,8))
        top.pack(fill="x")
        ttk.Label(top, text=f"Current User: {self.current_user['username']} ({self.current_user['role']})",
                  font=("Arial", 11, "bold")).pack(side="left")
        ttk.Button(top, text="Logout", command=self._build_login).pack(side="right", padx=6)
        main = ttk.Frame(self, padding=8)
        main.pack(fill="both", expand=True)
        left = ttk.Frame(main)
        left.pack(side="left", fill="y", padx=(0,8))
        self.btn_pat = ttk.Button(left, text="Patients", command=self.show_patients)
        self.btn_pat.pack(fill="x", pady=4)
        if self.current_user["role"] == "admin":
            self.btn_users = ttk.Button(left, text="Create User", command=self.create_user_dialog)
            self.btn_users.pack(fill="x", pady=4)
        self.content = ttk.Frame(main)
        self.content.pack(side="right", fill="both", expand=True)
        self.show_patients()

    def create_user_dialog(self):
        dlg = UserCreateDialog(self)
        self.wait_window(dlg)
        if dlg.result:
            u, p, r = dlg.result
            ok, err = create_user(u, p, r)
            if ok:
                messagebox.showinfo("Success", f"User created: {u} ({r})")
            else:
                messagebox.showerror("Failed", err or "Unknown error")

    def show_patients(self):
        for w in self.content.winfo_children():
            w.destroy()
        bar = ttk.Frame(self.content)
        bar.pack(fill="x", pady=(0,6))
        ttk.Label(bar, text="Patient List", font=("Arial", 12, "bold")).pack(side="left")
        ttk.Button(bar, text="Refresh", command=self.refresh_patients).pack(side="right", padx=4)
        ttk.Button(bar, text="Delete", command=self.delete_selected).pack(side="right", padx=4)
        ttk.Button(bar, text="Edit", command=self.edit_selected).pack(side="right", padx=4)
        ttk.Button(bar, text="New", command=self.new_patient).pack(side="right", padx=4)
        cols = ("id", "name", "dob", "note", "doctor")
        self.tree = ttk.Treeview(self.content, columns=cols, show="headings", height=18)
        self.tree.heading("id", text="ID")
        self.tree.heading("name", text="Name")
        self.tree.heading("dob", text="DOB")
        self.tree.heading("note", text="Note")
        self.tree.heading("doctor", text="Doctor")
        self.tree.column("id", width=60, anchor="center")
        self.tree.column("name", width=180)
        self.tree.column("dob", width=120, anchor="center")
        self.tree.column("note", width=360)
        self.tree.column("doctor", width=120, anchor="center")
        self.tree.pack(fill="both", expand=True)
        self.refresh_patients()

    def refresh_patients(self):
        for i in self.tree.get_children():
            self.tree.delete(i)
        rows = list_patients(self.current_user)
        for pid, name, dob, note, doctor in rows:
            self.tree.insert("", "end", values=(pid, name, dob or "", note or "", doctor))

    def get_selected_patient_id(self):
        sel = self.tree.selection()
        if not sel:
            return None
        vals = self.tree.item(sel[0], "values")
        return int(vals[0])

    def new_patient(self):
        dlg = PatientDialog(self, self.current_user, patient=None)
        self.wait_window(dlg)
        if dlg.result:
            kind, *data = dlg.result
            if kind == "create":
                name, dob, note, doctor_id = data
                try:
                    add_patient(name, dob, note, doctor_id)
                    self.refresh_patients()
                except Exception as e:
                    messagebox.showerror("Failed", str(e))

    def edit_selected(self):
        pid = self.get_selected_patient_id()
        if pid is None:
            messagebox.showinfo("Info", "Please select a record first")
            return
        row = get_patient(pid)
        if not row:
            messagebox.showerror("Error", "Record not found")
            return
        if self.current_user["role"] == "doctor" and row[4] != self.current_user["id"]:
            messagebox.showwarning("Permission Denied", "You can only edit your own patients")
            return
        dlg = PatientDialog(self, self.current_user, patient=row)
        self.wait_window(dlg)
        if dlg.result:
            kind, *data = dlg.result
            if kind == "update":
                pid2, name, dob, note, doctor_id = data
                try:
                    update_patient(pid2, name, dob, note, doctor_id)
                    self.refresh_patients()
                except Exception as e:
                    messagebox.showerror("Failed", str(e))

    def delete_selected(self):
        pid = self.get_selected_patient_id()
        if pid is None:
            messagebox.showinfo("Info", "Please select a record first")
            return
        row = get_patient(pid)
        if not row:
            messagebox.showerror("Error", "Record not found")
            return
        if self.current_user["role"] == "doctor" and row[4] != self.current_user["id"]:
            messagebox.showwarning("Permission Denied", "You can only delete your own patients")
            return
        if messagebox.askyesno("Confirm Delete", "Are you sure you want to delete this patient record?"):
            try:
                delete_patient(pid)
                self.refresh_patients()
            except Exception as e:
                messagebox.showerror("Failed", str(e))

def main():
    init_db()
    app = App()
    app.mainloop()

if __name__ == "__main__":
    main()
