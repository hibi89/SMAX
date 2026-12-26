"""Owner utility. Wrangler must be logged in to the SMAX account."""
from pathlib import Path
import hashlib, os, secrets, shutil, subprocess, webbrowser
root=Path(__file__).resolve().parent
def issue(office=1):
    key=secrets.token_hex(12)
    digest=hashlib.sha256(key.encode()).hexdigest()
    sql=f"DELETE FROM access_keys WHERE expires<=unixepoch() OR (office_id={office} AND length(digest)=65); INSERT INTO access_keys VALUES('P{digest}',unixepoch()+300,{office});"
    cached=Path(os.environ.get("LOCALAPPDATA","."))/"npm-cache/_npx/c943b712072b77c4/node_modules/.bin/wrangler.cmd"
    exe=shutil.which("wrangler") or (str(cached) if cached.is_absolute() and cached.is_file() else shutil.which("npx"))
    if not exe: raise RuntimeError("Install Wrangler or Node first.")
    cmd=[exe]+(["--offline","--yes","wrangler@4.177.0"] if "npx" in Path(exe).stem else [])
    subprocess.run(cmd+["d1","execute","smax-square-moa","--remote","--command",sql],cwd=root,check=True,stdout=subprocess.DEVNULL,env=dict(os.environ,WRANGLER_HIDE_BANNER="true"),timeout=90)
    return key
if __name__=="__main__":
    import tkinter as tk
    from tkinter import ttk
    key=issue()
    win=tk.Tk()
    win.title("SMAX² · Cloud")
    ttk.Label(win,text="대표용 일회용 코드   /   유효 시간 5분",padding=16).pack()
    entry=ttk.Entry(win,width=32,font=("Consolas",16))
    entry.insert(0,key)
    entry.configure(state="readonly")
    entry.pack(padx=20)
    ttk.Label(win,text="Ctrl+C로 복사한 뒤 로그인 화면에서 Ctrl+V를 누르세요.\n코드를 다른 사람에게 공유하지 마세요.",padding=16).pack()
    entry.selection_range(0,tk.END)
    entry.focus_set()
    win.after(300000,win.destroy)
    webbrowser.open("https://smax-square.pages.dev/")
    win.mainloop()
