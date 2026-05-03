import os
import sqlite3
from datetime import datetime, date, timedelta
from typing import Optional, List
from contextlib import contextmanager
from fastapi import FastAPI, HTTPException, Depends, Query, Header
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from jose import jwt, JWTError
import hashlib

SECRET_KEY = "change-this-secret-key"
ALGORITHM = "HS256"
TOKEN_EXPIRE_HOURS = 72
DB_PATH = "data/app.db"
os.makedirs("data", exist_ok=True)
def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def verify_password(password, hashed):
    return hashlib.sha256(password.encode()).hexdigest() == hashed



@contextmanager
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_database():
    with get_db() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL, phone TEXT, role TEXT DEFAULT 'member',
            password_hash TEXT NOT NULL, is_active INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS equipment_categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL, icon TEXT DEFAULT '📦', sort_order INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS equipment (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE NOT NULL, name TEXT NOT NULL, category_id INTEGER,
            status TEXT DEFAULT 'available', current_holder_id INTEGER,
            expected_return_date DATE, purchase_date DATE,
            notes TEXT DEFAULT '', nfc_tag TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (category_id) REFERENCES equipment_categories(id),
            FOREIGN KEY (current_holder_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL, description TEXT DEFAULT '', location TEXT DEFAULT '',
            start_date DATE NOT NULL, end_date DATE NOT NULL,
            start_time TEXT DEFAULT '09:00', end_time TEXT DEFAULT '18:00',
            status TEXT DEFAULT 'pending', created_by INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (created_by) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS task_assignments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
            status TEXT DEFAULT 'pending',
            FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE,
            FOREIGN KEY (user_id) REFERENCES users(id),
            UNIQUE(task_id, user_id)
        );
        CREATE TABLE IF NOT EXISTS equipment_borrows (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            equipment_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
            task_id INTEGER, borrow_date DATE NOT NULL,
            expected_return_date DATE NOT NULL, actual_return_date DATE,
            status TEXT DEFAULT 'pending', approved_by INTEGER,
            notes TEXT DEFAULT '', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (equipment_id) REFERENCES equipment(id),
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (task_id) REFERENCES tasks(id),
            FOREIGN KEY (approved_by) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL, title TEXT NOT NULL,
            content TEXT DEFAULT '', type TEXT DEFAULT 'system',
            related_id INTEGER, is_read INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );
        """)
        if not db.execute("SELECT id FROM users WHERE role='admin'").fetchone():
            db.execute("INSERT INTO users (name, phone, role, password_hash) VALUES (?, ?, ?, ?)",
                       ("管理员", "13800000000", "admin", hash_password("admin123")))
        if db.execute("SELECT COUNT(*) FROM equipment_categories").fetchone()[0] == 0:
            for n, i, o in [("相机","📷",1),("镜头","🔭",2),("灯光","💡",3),("音频","🎙️",4),("脚架稳定器","📐",5),("存储设备","💾",6),("布料背景","🎨",7),("电脑后期","💻",8),("配件","🔧",9)]:
                db.execute("INSERT INTO equipment_categories (name, icon, sort_order) VALUES (?, ?, ?)", (n, i, o))

init_database()
app = FastAPI(title="影视器材管理系统")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.mount("/static", StaticFiles(directory="static"), name="static")


class LoginRequest(BaseModel):
    name: str
    password: str

class UserCreate(BaseModel):
    name: str
    phone: str = ""
    role: str = "member"
    password: str = "123456"

class UserUpdate(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    role: Optional[str] = None
    password: Optional[str] = None
    is_active: Optional[int] = None

class EquipmentCreate(BaseModel):
    code: str
    name: str
    category_id: int
    purchase_date: Optional[str] = None
    notes: str = ""
    nfc_tag: str = ""

class EquipmentUpdate(BaseModel):
    code: Optional[str] = None
    name: Optional[str] = None
    category_id: Optional[int] = None
    status: Optional[str] = None
    notes: Optional[str] = None
    nfc_tag: Optional[str] = None

class TaskCreate(BaseModel):
    title: str
    description: str = ""
    location: str = ""
    start_date: str
    end_date: str
    start_time: str = "09:00"
    end_time: str = "18:00"
    assigned_user_ids: List[int] = []

class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    location: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    status: Optional[str] = None

class BorrowCreate(BaseModel):
    equipment_id: int
    task_id: Optional[int] = None
    borrow_date: str
    expected_return_date: str
    notes: str = ""

def create_token(uid, role):
    payload = {"sub": str(uid), "role": role, "exp": datetime.utcnow() + timedelta(hours=TOKEN_EXPIRE_HOURS)}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

def get_current_user(authorization: str = Header(None)):
    if not authorization:
        raise HTTPException(status_code=401, detail="未登录")
    try:
        payload = jwt.decode(authorization.replace("Bearer ", ""), SECRET_KEY, algorithms=[ALGORITHM])
        uid = int(payload["sub"])
    except Exception:
        raise HTTPException(status_code=401, detail="登录已过期")
    with get_db() as db:
        user = db.execute("SELECT * FROM users WHERE id=? AND is_active=1", (uid,)).fetchone()
    if not user:
        raise HTTPException(status_code=401, detail="用户不存在")
    return dict(user)

def require_admin(u):
    if u["role"] != "admin":
        raise HTTPException(status_code=403, detail="需要管理员权限")

def notify(db, uid, title, content, ntype="system", rid=None):
    db.execute("INSERT INTO notifications (user_id, title, content, type, related_id) VALUES (?, ?, ?, ?, ?)", (uid, title, content, ntype, rid))

def check_schedule(db, uid, sd, ed, exclude=None):
    q = "SELECT t.id, t.title, t.start_date, t.end_date FROM tasks t JOIN task_assignments ta ON t.id=ta.task_id WHERE ta.user_id=? AND t.status NOT IN ('cancelled','completed') AND t.start_date<=? AND t.end_date>=?"
    p = [uid, ed, sd]
    if exclude:
        q += " AND t.id!=?"
        p.append(exclude)
    return [dict(c) for c in db.execute(q, p).fetchall()]

def check_equip(db, eid, bd, rd, exclude=None):
    q = "SELECT eb.id, eb.borrow_date, eb.expected_return_date, u.name as borrower_name FROM equipment_borrows eb JOIN users u ON eb.user_id=u.id WHERE eb.equipment_id=? AND eb.status IN ('approved','borrowed') AND eb.borrow_date<=? AND eb.expected_return_date>=?"
    p = [eid, rd, bd]
    if exclude:
        q += " AND eb.id!=?"
        p.append(exclude)
    return [dict(c) for c in db.execute(q, p).fetchall()]

@app.get("/")
async def index():
    return FileResponse("static/index.html", media_type="text/html")

@app.post("/api/login")
def login(req: LoginRequest):
    with get_db() as db:
        u = db.execute("SELECT * FROM users WHERE name=? AND is_active=1", (req.name,)).fetchone()
        if not u or not verify_password(req.password, u["password_hash"]):
            raise HTTPException(status_code=401, detail="用户名或密码错误")
        return {"token": create_token(u["id"], u["role"]), "user": {"id": u["id"], "name": u["name"], "role": u["role"], "phone": u["phone"]}}

@app.get("/api/me")
def get_me(user: dict = Depends(get_current_user)):
    return {"id": user["id"], "name": user["name"], "role": user["role"], "phone": user["phone"]}

@app.get("/api/users")
def list_users(user: dict = Depends(get_current_user)):
    with get_db() as db:
        return [dict(r) for r in db.execute("SELECT id, name, phone, role, is_active, created_at FROM users ORDER BY id").fetchall()]

@app.post("/api/users")
def create_user(req: UserCreate, user: dict = Depends(get_current_user)):
    require_admin(user)
    with get_db() as db:
        if db.execute("SELECT id FROM users WHERE name=?", (req.name,)).fetchone():
            raise HTTPException(status_code=400, detail="用户名已存在")
        c = db.execute("INSERT INTO users (name, phone, role, password_hash) VALUES (?, ?, ?, ?)", (req.name, req.phone, req.role, hash_password(req.password)))
        return {"id": c.lastrowid, "message": "添加成功"}

@app.put("/api/users/{uid}")
def update_user(uid: int, req: UserUpdate, user: dict = Depends(get_current_user)):
    require_admin(user)
    with get_db() as db:
        f, v = [], []
        for field, val in [("name", req.name), ("phone", req.phone), ("role", req.role), ("is_active", req.is_active)]:
            if val is not None:
                f.append(f"{field}=?")
                v.append(val)
        if req.password is not None:
            f.append("password_hash=?")
            v.append(hash_password(req.password))
        if f:
            v.append(uid)
            db.execute(f"UPDATE users SET {','.join(f)} WHERE id=?", v)
        return {"message": "更新成功"}

@app.get("/api/categories")
def list_categories(user: dict = Depends(get_current_user)):
    with get_db() as db:
        return [dict(r) for r in db.execute("SELECT * FROM equipment_categories ORDER BY sort_order").fetchall()]

@app.get("/api/equipment")
def list_equipment(category_id: Optional[int] = None, status: Optional[str] = None, search: Optional[str] = None, user: dict = Depends(get_current_user)):
    with get_db() as db:
        q = "SELECT e.*, c.name as category_name, c.icon as category_icon, u.name as holder_name FROM equipment e LEFT JOIN equipment_categories c ON e.category_id=c.id LEFT JOIN users u ON e.current_holder_id=u.id WHERE 1=1"
        p = []
        if category_id:
            q += " AND e.category_id=?"
            p.append(category_id)
        if status:
            q += " AND e.status=?"
            p.append(status)
        if search:
            q += " AND (e.name LIKE ? OR e.code LIKE ?)"
            p.extend([f"%{search}%", f"%{search}%"])
        return [dict(r) for r in db.execute(q + " ORDER BY e.category_id, e.code", p).fetchall()]

@app.get("/api/equipment/{eid}")
def get_equipment(eid: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        r = db.execute("SELECT e.*, c.name as category_name, c.icon as category_icon, u.name as holder_name FROM equipment e LEFT JOIN equipment_categories c ON e.category_id=c.id LEFT JOIN users u ON e.current_holder_id=u.id WHERE e.id=?", (eid,)).fetchone()
        if not r:
            raise HTTPException(status_code=404, detail="设备不存在")
        res = dict(r)
        res["borrow_history"] = [dict(h) for h in db.execute("SELECT eb.*, u.name as user_name, a.name as approver_name FROM equipment_borrows eb JOIN users u ON eb.user_id=u.id LEFT JOIN users a ON eb.approved_by=a.id WHERE eb.equipment_id=? ORDER BY eb.created_at DESC LIMIT 20", (eid,)).fetchall()]
        return res

@app.post("/api/equipment")
def create_equipment(req: EquipmentCreate, user: dict = Depends(get_current_user)):
    require_admin(user)
    with get_db() as db:
        if db.execute("SELECT id FROM equipment WHERE code=?", (req.code,)).fetchone():
            raise HTTPException(status_code=400, detail=f"编号 {req.code} 已存在")
        c = db.execute("INSERT INTO equipment (code, name, category_id, purchase_date, notes, nfc_tag) VALUES (?, ?, ?, ?, ?, ?)", (req.code, req.name, req.category_id, req.purchase_date, req.notes, req.nfc_tag))
        return {"id": c.lastrowid, "message": "添加成功"}

@app.put("/api/equipment/{eid}")
def update_equipment(eid: int, req: EquipmentUpdate, user: dict = Depends(get_current_user)):
    require_admin(user)
    with get_db() as db:
        f, v = [], []
        for field in ["code", "name", "category_id", "status", "notes", "nfc_tag"]:
            val = getattr(req, field, None)
            if val is not None:
                f.append(f"{field}=?")
                v.append(val)
        if f:
            v.append(eid)
            db.execute(f"UPDATE equipment SET {','.join(f)} WHERE id=?", v)
        return {"message": "更新成功"}

@app.get("/api/equipment/by-code/{code}")
def get_by_code(code: str, user: dict = Depends(get_current_user)):
    with get_db() as db:
        r = db.execute("SELECT e.*, c.name as category_name, c.icon as category_icon, u.name as holder_name FROM equipment e LEFT JOIN equipment_categories c ON e.category_id=c.id LEFT JOIN users u ON e.current_holder_id=u.id WHERE e.code=? OR e.nfc_tag=?", (code, code)).fetchone()
        if not r:
            raise HTTPException(status_code=404, detail="未找到设备")
        return dict(r)

@app.get("/api/borrows")
def list_borrows(status: Optional[str] = None, user_id: Optional[int] = None, user: dict = Depends(get_current_user)):
    with get_db() as db:
        q = "SELECT eb.*, e.name as equipment_name, e.code as equipment_code, u.name as user_name, a.name as approver_name FROM equipment_borrows eb JOIN equipment e ON eb.equipment_id=e.id JOIN users u ON eb.user_id=u.id LEFT JOIN users a ON eb.approved_by=a.id WHERE 1=1"
        p = []
        if user["role"] != "admin":
            q += " AND eb.user_id=?"
            p.append(user["id"])
        elif user_id:
            q += " AND eb.user_id=?"
            p.append(user_id)
        if status:
            q += " AND eb.status=?"
            p.append(status)
        return [dict(r) for r in db.execute(q + " ORDER BY eb.created_at DESC", p).fetchall()]

@app.post("/api/borrows")
def create_borrow(req: BorrowCreate, user: dict = Depends(get_current_user)):
    with get_db() as db:
        eq = db.execute("SELECT * FROM equipment WHERE id=?", (req.equipment_id,)).fetchone()
        if not eq:
            raise HTTPException(status_code=404, detail="设备不存在")
        conf = check_equip(db, req.equipment_id, req.borrow_date, req.expected_return_date)
        if conf:
            c = conf[0]
            raise HTTPException(status_code=409, detail=f"设备冲突：{c['borrower_name']} 已借用 {c['borrow_date']} 至 {c['expected_return_date']}")
        cur = db.execute("INSERT INTO equipment_borrows (equipment_id, user_id, task_id, borrow_date, expected_return_date, notes) VALUES (?, ?, ?, ?, ?, ?)", (req.equipment_id, user["id"], req.task_id, req.borrow_date, req.expected_return_date, req.notes))
        for a in db.execute("SELECT id FROM users WHERE role='admin'").fetchall():
            notify(db, a["id"], "新的设备借用申请", f"{user['name']} 申请借用 {eq['name']}({eq['code']})", "borrow", cur.lastrowid)
        return {"id": cur.lastrowid, "message": "申请已提交"}

@app.put("/api/borrows/{bid}/approve")
def approve(bid: int, user: dict = Depends(get_current_user)):
    require_admin(user)
    with get_db() as db:
        b = db.execute("SELECT * FROM equipment_borrows WHERE id=?", (bid,)).fetchone()
        if not b:
            raise HTTPException(status_code=404, detail="记录不存在")
        if b["status"] != "pending":
            raise HTTPException(status_code=400, detail="已处理")
        db.execute("UPDATE equipment_borrows SET status='approved', approved_by=? WHERE id=?", (user["id"], bid))
        db.execute("UPDATE equipment SET status='borrowed', current_holder_id=?, expected_return_date=? WHERE id=?", (b["user_id"], b["expected_return_date"], b["equipment_id"]))
        eq = db.execute("SELECT name, code FROM equipment WHERE id=?", (b["equipment_id"],)).fetchone()
        notify(db, b["user_id"], "借用申请已通过", f"{eq['name']}({eq['code']}) 已审批通过", "borrow", bid)
        return {"message": "已通过"}

@app.put("/api/borrows/{bid}/reject")
def reject(bid: int, user: dict = Depends(get_current_user)):
    require_admin(user)
    with get_db() as db:
        b = db.execute("SELECT * FROM equipment_borrows WHERE id=?", (bid,)).fetchone()
        if not b:
            raise HTTPException(status_code=404, detail="记录不存在")
        db.execute("UPDATE equipment_borrows SET status='rejected', approved_by=? WHERE id=?", (user["id"], bid))
        eq = db.execute("SELECT name, code FROM equipment WHERE id=?", (b["equipment_id"],)).fetchone()
        notify(db, b["user_id"], "借用申请被驳回", f"{eq['name']}({eq['code']}) 未通过", "borrow", bid)
        return {"message": "已驳回"}

@app.put("/api/borrows/{bid}/return")
def return_eq(bid: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        b = db.execute("SELECT * FROM equipment_borrows WHERE id=?", (bid,)).fetchone()
        if not b:
            raise HTTPException(status_code=404, detail="记录不存在")
        if b["status"] not in ("approved", "borrowed"):
            raise HTTPException(status_code=400, detail="状态不允许归还")
        db.execute("UPDATE equipment_borrows SET status='returned', actual_return_date=? WHERE id=?", (date.today().isoformat(), bid))
        db.execute("UPDATE equipment SET status='available', current_holder_id=NULL, expected_return_date=NULL WHERE id=?", (b["equipment_id"],))
        return {"message": "归还成功"}

@app.get("/api/tasks")
def list_tasks(status: Optional[str] = None, start_date: Optional[str] = None, end_date: Optional[str] = None, user: dict = Depends(get_current_user)):
    with get_db() as db:
        q = "SELECT t.*, u.name as creator_name, GROUP_CONCAT(DISTINCT au.name) as assigned_names FROM tasks t LEFT JOIN users u ON t.created_by=u.id LEFT JOIN task_assignments ta ON t.id=ta.task_id LEFT JOIN users au ON ta.user_id=au.id WHERE 1=1"
        p = []
        if status:
            q += " AND t.status=?"
            p.append(status)
        if start_date:
            q += " AND t.end_date>=?"
            p.append(start_date)
        if end_date:
            q += " AND t.start_date<=?"
            p.append(end_date)
        if user["role"] != "admin":
            q += " AND t.id IN (SELECT task_id FROM task_assignments WHERE user_id=?)"
            p.append(user["id"])
        return [dict(r) for r in db.execute(q + " GROUP BY t.id ORDER BY t.start_date DESC", p).fetchall()]

@app.get("/api/tasks/{tid}")
def get_task(tid: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        t = db.execute("SELECT t.*, u.name as creator_name FROM tasks t LEFT JOIN users u ON t.created_by=u.id WHERE t.id=?", (tid,)).fetchone()
        if not t:
            raise HTTPException(status_code=404, detail="任务不存在")
        res = dict(t)
        res["assignments"] = [dict(a) for a in db.execute("SELECT ta.*, u.name as user_name FROM task_assignments ta JOIN users u ON ta.user_id=u.id WHERE ta.task_id=?", (tid,)).fetchall()]
        return res

@app.post("/api/tasks")
def create_task(req: TaskCreate, user: dict = Depends(get_current_user)):
    require_admin(user)
    with get_db() as db:
        conf = []
        for uid in req.assigned_user_ids:
            c = check_schedule(db, uid, req.start_date, req.end_date)
            if c:
                u = db.execute("SELECT name FROM users WHERE id=?", (uid,)).fetchone()
                conf.append({"user_id": uid, "user_name": u["name"], "conflicts": c})
        cur = db.execute("INSERT INTO tasks (title, description, location, start_date, end_date, start_time, end_time, created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (req.title, req.description, req.location, req.start_date, req.end_date, req.start_time, req.end_time, user["id"]))
        tid = cur.lastrowid
        for uid in req.assigned_user_ids:
            db.execute("INSERT INTO task_assignments (task_id, user_id) VALUES (?, ?)", (tid, uid))
            notify(db, uid, "新任务通知", f"新任务：{req.title}，{req.start_date} 至 {req.end_date}", "task", tid)
        return {"id": tid, "message": "创建成功", "conflicts": conf}

@app.put("/api/tasks/{tid}")
def update_task(tid: int, req: TaskUpdate, user: dict = Depends(get_current_user)):
    require_admin(user)
    with get_db() as db:
        f, v = [], []
        for field in ["title", "description", "location", "start_date", "end_date", "start_time", "end_time", "status"]:
            val = getattr(req, field, None)
            if val is not None:
                f.append(f"{field}=?")
                v.append(val)
        if f:
            v.append(tid)
            db.execute(f"UPDATE tasks SET {','.join(f)} WHERE id=?", v)
        return {"message": "更新成功"}

@app.delete("/api/tasks/{tid}")
def delete_task(tid: int, user: dict = Depends(get_current_user)):
    require_admin(user)
    with get_db() as db:
        db.execute("DELETE FROM task_assignments WHERE task_id=?", (tid,))
        db.execute("DELETE FROM tasks WHERE id=?", (tid,))
        return {"message": "删除成功"}

@app.get("/api/notifications")
def list_notif(unread_only: bool = False, user: dict = Depends(get_current_user)):
    with get_db() as db:
        q = "SELECT * FROM notifications WHERE user_id=?"
        p = [user["id"]]
        if unread_only:
            q += " AND is_read=0"
        return [dict(r) for r in db.execute(q + " ORDER BY created_at DESC LIMIT 50", p).fetchall()]

@app.get("/api/notifications/unread-count")
def unread_count(user: dict = Depends(get_current_user)):
    with get_db() as db:
        return {"count": db.execute("SELECT COUNT(*) FROM notifications WHERE user_id=? AND is_read=0", (user["id"],)).fetchone()[0]}

@app.put("/api/notifications/{nid}/read")
def mark_read(nid: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        db.execute("UPDATE notifications SET is_read=1 WHERE id=? AND user_id=?", (nid, user["id"]))
        return {"message": "ok"}

@app.put("/api/notifications/read-all")
def mark_all(user: dict = Depends(get_current_user)):
    with get_db() as db:
        db.execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (user["id"],))
        return {"message": "ok"}

@app.get("/api/dashboard")
def dashboard(user: dict = Depends(get_current_user)):
    with get_db() as db:
        td = date.today().isoformat()
        total = db.execute("SELECT COUNT(*) FROM equipment").fetchone()[0]
        avail = db.execute("SELECT COUNT(*) FROM equipment WHERE status='available'").fetchone()[0]
        borr = db.execute("SELECT COUNT(*) FROM equipment WHERE status='borrowed'").fetchone()[0]
        maint = db.execute("SELECT COUNT(*) FROM equipment WHERE status='maintenance'").fetchone()[0]
        if user["role"] == "admin":
            active = db.execute("SELECT COUNT(*) FROM tasks WHERE status IN ('pending','confirmed','in_progress') AND end_date>=?", (td,)).fetchone()[0]
        else:
            active = db.execute("SELECT COUNT(*) FROM tasks t JOIN task_assignments ta ON t.id=ta.task_id WHERE ta.user_id=? AND t.status IN ('pending','confirmed','in_progress') AND t.end_date>=?", (user["id"], td)).fetchone()[0]
        pb = db.execute("SELECT COUNT(*) FROM equipment_borrows WHERE status='pending'").fetchone()[0]
        tt = [dict(t) for t in db.execute("SELECT t.*, GROUP_CONCAT(au.name) as assigned_names FROM tasks t LEFT JOIN task_assignments ta ON t.id=ta.task_id LEFT JOIN users au ON ta.user_id=au.id WHERE t.start_date<=? AND t.end_date>=? AND t.status!='cancelled' GROUP BY t.id ORDER BY t.start_time", (td, td)).fetchall()]
        od = [dict(o) for o in db.execute("SELECT e.code, e.name, u.name as holder_name, e.expected_return_date FROM equipment e JOIN users u ON e.current_holder_id=u.id WHERE e.status='borrowed' AND e.expected_return_date<=?", (td,)).fetchall()]
        return {"equipment": {"total": total, "available": avail, "borrowed": borr, "maintenance": maint}, "tasks": {"active": active}, "pending_borrows": pb, "today_tasks": tt, "overdue_equipment": od}

@app.get("/api/schedule")
def schedule(start_date: str = Query(...), end_date: str = Query(...), user: dict = Depends(get_current_user)):
    with get_db() as db:
        return [dict(t) for t in db.execute("SELECT t.id, t.title, t.start_date, t.end_date, t.start_time, t.end_time, t.status, t.location, GROUP_CONCAT(DISTINCT au.name) as assigned_names FROM tasks t LEFT JOIN task_assignments ta ON t.id=ta.task_id LEFT JOIN users au ON ta.user_id=au.id WHERE t.start_date<=? AND t.end_date>=? AND t.status!='cancelled' GROUP BY t.id ORDER BY t.start_date, t.start_time", (end_date, start_date)).fetchall()]

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    print("\n" + "=" * 50)
    print("  影视器材管理系统已启动")
    print(f"  打开浏览器访问: http://localhost:{port}")
    print("  默认管理员: 管理员 / admin123")
    print("=" * 50 + "\n")
    uvicorn.run(app, host="0.0.0.0", port=port)
