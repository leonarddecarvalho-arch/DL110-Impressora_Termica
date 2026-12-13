"""GF-MAC v0.3.9 — lotes experimentais, acionamento exclusivamente local."""
import re, sys, tempfile, asyncio, datetime, hashlib, json, os, queue, shutil, threading, uuid
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import GF_MAC_Transport_v039 as base

ROOT=Path(__file__).resolve().parent
HOME=Path(os.environ.get("LOCALAPPDATA",str(Path.home())))/"DL110-Impressora_Termica"/"LabelStudio"
DEFAULT={"x":0.5,"y":0.1}
MAX_BATCH=20
def now(): return datetime.datetime.now().astimezone().isoformat(timespec="seconds")
def load_settings(home=HOME):
    p=home/"settings.json"
    if not p.exists():return DEFAULT.copy()
    d=json.loads(p.read_text(encoding="utf-8"))
    x,y=float(d["x"]),float(d["y"])
    if not (-5<=x<=5 and -5<=y<=5):raise ValueError("Configuração inválida")
    return {"x":x,"y":y}
def save_settings(d,home=HOME):
    home.mkdir(parents=True,exist_ok=True); p=home/"settings.json"; t=p.with_suffix(".tmp")
    t.write_text(json.dumps(d),encoding="utf-8"); t.replace(p)
def history(event,home=HOME):
    home.mkdir(parents=True,exist_ok=True)
    with (home/"history.jsonl").open("a",encoding="utf-8") as f:
        f.write(json.dumps(dict(time=now(),**event),ensure_ascii=False)+"\n")
        f.flush(); os.fsync(f.fileno())
def raster(path,settings):
    with Image.open(path) as im: return base.shift(base.render(im),settings["x"],settings["y"])
def jobs(items,settings):
    out=[]
    for path,n in items:
        if not isinstance(n,int) or not 1<=n<=MAX_BATCH:raise ValueError("Quantidade inválida")
        data=raster(path,settings)
        out.extend((path.name,data) for _ in range(n))
        if len(out)>MAX_BATCH:raise ValueError("Máximo experimental: 20 etiquetas por lote")
    if not out:raise ValueError("Fila vazia")
    return tuple(out)
async def run_batch(batch,send,stop,record,approve_next):
    """Never auto-retry; require operator confirmation between physical labels."""
    bid=uuid.uuid4().hex
    record({"batch":bid,"state":"started","total":len(batch)})
    for i,(name,data) in enumerate(batch):
        if stop.is_set():
            record({"batch":bid,"state":"stopped","remaining":len(batch)-i});return
        entry={"batch":bid,"index":i+1,"label":name,"sha256":base.digest(data)}
        record(dict(entry,state="attempting"))
        try:await send(data)
        except Exception as e:
            record(dict(entry,state="uncertain_failure",error=str(e)));return
        record(dict(entry,state="sent_unverified"))
        accepted=await approve_next(name,i+1,len(batch))
        record(dict(entry,state="operator_confirmed" if accepted else "operator_unconfirmed"))
        if not accepted:
            record({"batch":bid,"state":"stopped","remaining":len(batch)-i-1});return
    record({"batch":bid,"state":"finished"})
def font(size):
    for name in ["arial.ttf","DejaVuSans.ttf"]:
        try:return ImageFont.truetype(name,size)
        except OSError:pass
    return ImageFont.load_default(size=size)
def editor_image(kind,title,subtitle):
    im=Image.new("RGB",(320,96),"white"); d=ImageDraw.Draw(im)
    d.rectangle((9,8,310,87),outline="black",width=2)
    # New editor symbols, not replacements for original catalogue artwork.
    d.line((20,48,35,48),fill="black",width=2);d.line((65,48,85,48),fill="black",width=2)
    if kind in ("Capacitor","Eletrolítico"):
        for x in (43,56):d.line((x,26,x,70),fill="black",width=3)
        if kind=="Eletrolítico":d.text((29,15),"+",font=font(15),fill="black")
        d.line((35,48,43,48),fill="black",width=2);d.line((56,48,65,48),fill="black",width=2)
    elif kind in ("Resistor","Fusível"):
        d.rectangle((35,38,65,58),outline="black",width=2)
        if kind=="Fusível":d.line((35,48,65,48),fill="black",width=2)
    elif kind=="LED":
        d.polygon([(35,32),(35,64),(56,48)],outline="black",width=2);d.line((56,32,56,64),fill="black",width=2)
        d.line((48,33,68,16),fill="black",width=2);d.line((68,16,61,17),fill="black",width=2)
        d.line((56,36,76,19),fill="black",width=2);d.line((76,19,69,20),fill="black",width=2)
    elif kind=="CI":
        d.rectangle((35,25,65,71),outline="black",width=2)
        for y in (30,40,50,60):d.line((27,y,35,y),fill="black",width=2);d.line((65,y,73,y),fill="black",width=2)
    else:d.rectangle((35,32,65,64),outline="black",width=2)
    for txt,yy,maxsize in [(title,33,27),(subtitle,68,19)]:
        for size in range(maxsize,9,-1):
            f=font(size)
            if d.textlength(txt,font=f)<=210:break
        else:raise ValueError("Texto longo demais")
        d.text((197,yy),txt,anchor="mm",font=f,fill="black")
    return im
def ensure_demo_catalog(folder):
    """Only generic artwork created by this app; never copy private catalog assets."""
    if any(folder.glob("*.png")):return
    folder.mkdir(parents=True,exist_ok=True)
    for kind,title,sub,name in [("Resistor","10 kΩ","1/4 W","DEMO_Resistor.png"),("Capacitor","100 nF","Ceramic","DEMO_Capacitor.png"),("LED","LED","5 mm","DEMO_LED.png")]:
        editor_image(kind,title,sub).save(folder/name)

def gui(smoke=False):
    import tkinter as tk
    from tkinter import ttk,messagebox,filedialog
    from PIL import ImageTk
    root=tk.Tk();root.title("GF-MAC Label Studio v0.3.9 — lotes em homologação");root.geometry("1120x760");root.minsize(940,650)
    style=ttk.Style(root);style.theme_use("clam");style.configure("TFrame",background="#f2f5f9");style.configure("TLabel",background="#f2f5f9",foreground="#20334b");style.configure("TButton",padding=5);style.configure("Accent.TButton",foreground="white",background="#245f9c");style.map("Accent.TButton",background=[("active","#3477bc")]);root.configure(bg="#f2f5f9")
    HOME.mkdir(parents=True,exist_ok=True); usercat=HOME/"catalog";usercat.mkdir(exist_ok=True)
    try: cfg=load_settings(HOME)
    except Exception as e:messagebox.showerror("Configuração",str(e));cfg=DEFAULT.copy()
    x=tk.StringVar(value=str(cfg["x"]));y=tk.StringVar(value=str(cfg["y"]))
    effective=tk.StringVar(value="")
    address=tk.StringVar(value="")
    targets={}
    battery=tk.StringVar(value="Bateria: não consultada")
    level=tk.DoubleVar(value=0)
    def set_battery(result):
        battery.set("Bateria: "+result)
        match=re.match(r"^(\d{1,3})%",result)
        level.set(int(match[1]) if match and int(match[1])<=100 else 0)
    ble_busy=False
    qty=tk.StringVar(value="1");status=tk.StringVar(value="Selecione etiquetas. Sem transmissão automática.")
    events=queue.Queue();stop=threading.Event();busy=False; photo=None; paths=[];pending=[]
    wrap=ttk.Frame(root,padding=12);wrap.pack(fill="both",expand=True)
    header=ttk.Frame(wrap);header.pack(fill="x")
    identity=ttk.Frame(header);identity.pack(side="left",fill="x",expand=True)
    ttk.Label(identity,text="GF-MAC | Label Studio v0.3.9",font=("Segoe UI",22,"bold")).pack(anchor="w")
    printer_photo=ttk.Label(header,text="D110 • foto própria não adicionada",anchor="center",width=32);printer_photo.pack(side="right")
    def load_photo():
        path=HOME/"printer_photo.png"
        if path.exists():
            with Image.open(path) as im:
                thumb=im.convert("RGB");thumb.thumbnail((150,75))
            printer_photo.image=ImageTk.PhotoImage(thumb);printer_photo.configure(image=printer_photo.image,text="")
    def import_photo():
        fn=filedialog.askopenfilename(filetypes=[("Imagem","*.png *.jpg *.jpeg")])
        if fn:
            try:
                with Image.open(fn) as im:
                    thumb=im.convert("RGB");thumb.thumbnail((600,300));thumb.save(HOME/"printer_photo.png")
                load_photo()
            except Exception as e:messagebox.showerror("Foto",str(e))
    ttk.Button(identity,text="Adicionar foto local da D110",command=import_photo).pack(anchor="w")
    try:load_photo()
    except Exception:pass
    ttk.Label(wrap,text="D110 40×15 mm • 203 dpi • 2 ms • lote experimental, confirmação por etiqueta").pack(anchor="w")
    bar=ttk.Frame(wrap);bar.pack(fill="x",pady=8)
    for label,var in [("X mm",x),("Y mm",y),("Cópias",qty)]:
        ttk.Label(bar,text=label).pack(side="left");ttk.Entry(bar,textvariable=var,width=7).pack(side="left",padx=5)
    calibration=ttk.Frame(wrap);calibration.pack(fill="x")
    ttk.Label(calibration,textvariable=effective).pack(side="right")
    ttk.Label(calibration,text="Impressora D110").pack(side="left")
    printer_box=ttk.Combobox(calibration,textvariable=address,width=30,state="readonly")
    printer_box.pack(side="left",padx=4)
    def scan_devices():
        nonlocal ble_busy
        if busy or ble_busy:return
        ble_busy=True
        set_battery("não consultada")
        scanbtn.configure(state="disabled")
        status.set("Buscando impressoras D110 próximas; nenhuma impressão será iniciada.")
        def work():
            try:events.put(("scan",asyncio.run(base.discover_d110())))
            except Exception as exc:events.put(("scan_error",str(exc)))
        threading.Thread(target=work,daemon=True).start()
    scanbtn=ttk.Button(calibration,text="Buscar D110",command=scan_devices)
    scanbtn.pack(side="left")
    battery_row=ttk.Frame(wrap);battery_row.pack(fill="x")
    ttk.Label(battery_row,textvariable=battery).pack(side="left")
    ttk.Progressbar(battery_row,variable=level,maximum=100,length=120).pack(side="left",padx=8)
    def read_battery():
        nonlocal ble_busy
        if busy or ble_busy:return
        target=targets.get(address.get())
        if not target:return
        ble_busy=True
        set_battery("consultando…")
        def work():
            try:events.put(("battery",(target,asyncio.run(base.local_battery(target)))))
            except Exception as exc:events.put(("battery",(target,"erro de comunicação ("+type(exc).__name__+")")))
        threading.Thread(target=work,daemon=True).start()
    ttk.Button(battery_row,text="Atualizar bateria",command=read_battery).pack(side="left",padx=8)
    address.trace_add("write",lambda *_:set_battery("não consultada"))
    actions=ttk.Frame(wrap);actions.pack(fill="x",pady=4)
    panes=ttk.Panedwindow(wrap,orient="horizontal");panes.pack(fill="both",expand=True)
    left=ttk.Frame(panes);right=ttk.Frame(panes);panes.add(left,weight=1);panes.add(right,weight=2)
    ttk.Label(left,text="Catálogo (Ctrl/Shift para múltipla seleção)").pack(anchor="w")
    lb=tk.Listbox(left,selectmode="extended",exportselection=False);lb.pack(fill="both",expand=True)
    ttk.Label(right,text="Prévia calibrada").pack(anchor="w")
    canvas=tk.Canvas(right,height=180,bg="white",highlightthickness=1,highlightbackground="#ccd6e2");canvas.pack(fill="x",pady=8)
    preview_data=None
    def draw_preview(*_):
        nonlocal photo
        canvas.delete("all")
        if preview_data is None:return
        w,h=max(1,canvas.winfo_width()-16),max(1,canvas.winfo_height()-16)
        scale=min(w/320,h/96)
        photo=ImageTk.PhotoImage(base.preview(preview_data).resize((max(1,round(320*scale)),max(1,round(96*scale))),Image.Resampling.NEAREST))
        canvas.create_image(canvas.winfo_width()/2,canvas.winfo_height()/2,image=photo)
    canvas.bind("<Configure>",draw_preview)
    qlist=tk.Listbox(right);qlist.pack(fill="both",expand=True)
    def settings():
        d={"x":float(x.get().replace(",",".")),"y":float(y.get().replace(",","."))}
        if not all(-5<=v<=5 for v in d.values()):raise ValueError("Ajuste inválido")
        return d
    def refresh():
        paths[:]=sorted((ROOT/"catalog").glob("*.png"))+sorted(usercat.glob("*.png"))
        lb.delete(0,"end")
        for p in paths:lb.insert("end",p.stem.removeprefix("GF_MAC_"))
    def show(*_):
        nonlocal preview_data
        try:
            cfg=settings()
            dx,dy=(round(cfg[k]*203/25.4) for k in ("x","y"))
            effective.set(f"X {dx:+d} px ({dx*25.4/203:+.3f} mm) | Y {dy:+d} px ({dy*25.4/203:+.3f} mm)")
            if not lb.curselection():preview_data=None;draw_preview();return
            data=raster(paths[lb.curselection()[0]],cfg)
            preview_data=data;draw_preview()
            status.set("SHA-256 "+base.digest(data))
        except Exception as e:preview_data=None;draw_preview();effective.set("Ajuste inválido");status.set(str(e))
    def step(var,delta):
        if busy:return
        try:
            px=round(float(var.get().replace(",","."))*203/25.4)+delta
            if abs(px*25.4/203)<=5:var.set(f"{px*25.4/203:.6f}")
        except ValueError:status.set("Informe um número válido")
    def restore():
        if busy:return
        x.set(str(DEFAULT["x"]));y.set(str(DEFAULT["y"]))
        save_settings(DEFAULT,HOME)
        status.set("Calibração padrão restaurada e salva.")
    def save_calibration():
        if busy:return
        try:save_settings(settings(),HOME);status.set("Calibração salva")
        except Exception as e:messagebox.showerror("Calibração",str(e))
    for label,var,delta in [("←",x,-1),("→",x,1),("↑",y,-1),("↓",y,1)]:
        ttk.Button(calibration,text=label,width=3,command=lambda v=var,d=delta:step(v,d)).pack(side="left")
    ttk.Button(calibration,text="Salvar",command=save_calibration).pack(side="left")
    ttk.Button(calibration,text="Restaurar",command=restore).pack(side="left")
    x.trace_add("write",show);y.trace_add("write",show)
    lb.bind("<<ListboxSelect>>",show)
    def add():
        if busy:return
        try:
            n=int(qty.get()); new=[(paths[i],n) for i in lb.curselection()]
            jobs(pending+new,settings());pending.extend(new)
            qlist.delete(0,"end")
            for p,n in pending:qlist.insert("end",f"{n} × {p.stem}")
        except Exception as e:messagebox.showerror("Fila",str(e))
    def clear():
        if not busy:pending.clear();qlist.delete(0,"end")
    def import_png():
        if busy:return
        for fn in filedialog.askopenfilenames(filetypes=[("PNG","*.png")]):
            p=Path(fn)
            try:
                with Image.open(p) as im:im.verify()
                dest=usercat/p.name
                if dest.exists() and dest.read_bytes()!=p.read_bytes():dest=usercat/(p.stem+"_"+uuid.uuid4().hex[:8]+".png")
                if not dest.exists():shutil.copyfile(p,dest)
            except Exception as e:messagebox.showerror("Importação",str(e))
        refresh()
    def edit():
        if busy:return
        w=tk.Toplevel(root);w.title("Nova etiqueta — não altera os originais")
        k=tk.StringVar(value="Capacitor");a=tk.StringVar();b=tk.StringVar()
        ttk.Combobox(w,textvariable=k,values=["Capacitor","Eletrolítico","Resistor","Fusível","LED","CI","Diversos"],state="readonly").pack()
        for label,var in [("Valor / nome",a),("Subtítulo",b)]:
            ttk.Label(w,text=label).pack();ttk.Entry(w,textvariable=var).pack()
        def save():
            try:
                if not a.get().strip():raise ValueError("Informe nome")
                im=editor_image(k.get(),a.get(),b.get()); p=usercat/("Nova_"+uuid.uuid4().hex[:8]+".png");im.save(p);refresh();w.destroy()
            except Exception as e:messagebox.showerror("Editor",str(e))
        ttk.Button(w,text="Salvar nova etiqueta",command=save).pack()
    def start():
        nonlocal busy
        if busy or ble_busy:return
        try:batch=jobs(pending,settings());save_settings(settings(),HOME)
        except Exception as e:messagebox.showerror("Fila",str(e));return
        target=targets.get(address.get())
        if not target:messagebox.showerror("Bluetooth","Busque e selecione uma D110 antes de imprimir.");return
        if not messagebox.askyesno("Autorização local",f"Autoriza até {len(batch)} etiquetas? Confirme visualmente cada impressão antes de continuar.",default="no"):return
        busy=True;stop.clear();status.set("Lote iniciado")
        async def approve(name,i,total):
            answer=queue.Queue();events.put(("approve",(name,i,total,answer)))
            return await asyncio.to_thread(answer.get)
        def record(e):history(e,HOME);events.put(("status",str(e)))
        async def send(data):await base.local_print(data,lambda fmt,*args:history({"state":"ble","message":fmt%args},HOME),target)
        def work():
            try:asyncio.run(run_batch(batch,send,stop,record,approve))
            except Exception as e:events.put(("status","Falha: "+str(e)))
            finally:events.put(("done",None))
        threading.Thread(target=work,daemon=False).start()
    def poll():
        nonlocal busy,ble_busy
        try:
            while True:
                kind,value=events.get_nowait()
                if kind=="approve":
                    name,i,total,answer=value
                    answer.put(messagebox.askyesno("Verificação física",f"{i}/{total}: {name}\nA etiqueta saiu corretamente?",default="no"))
                elif kind=="battery":
                    ble_busy=False
                    target,result=value
                    if targets.get(address.get())==target:set_battery(result)
                elif kind=="scan":
                    ble_busy=False
                    targets.clear()
                    targets.update({f"{name} | {addr}":addr for name,addr in value})
                    printer_box.configure(values=tuple(targets))
                    address.set("")
                    scanbtn.configure(state="normal")
                    status.set(f"{len(targets)} impressora(s) D110 localizada(s); selecione a correta.")
                elif kind=="scan_error":
                    ble_busy=False
                    scanbtn.configure(state="normal")
                    status.set("Falha na busca BLE: "+value)
                elif kind=="done":busy=False;clear();status.set("Lote encerrado. Consulte histórico; sem repetição automática.")
                else:status.set(value)
        except queue.Empty:pass
        root.after(100,poll)
    def close():
        if busy:stop.set();messagebox.showinfo("Encerramento","Aguarde finalização da etiqueta atual e confirme o resultado.");return
        root.destroy()
    for label,fn in [("Importar PNG",import_png),("Nova etiqueta",edit),("Prévia",show),("Adicionar à fila",add),("Limpar",clear),("Confirmar lote",start),("Parar após atual",stop.set),("Histórico",lambda:os.startfile(HOME) if hasattr(os,"startfile") else status.set(str(HOME)))]:
        ttk.Button(actions,text=label,command=fn,style="Accent.TButton" if label=="Confirmar lote" else "TButton").pack(side="left",padx=2)
    ttk.Label(wrap,textvariable=status,wraplength=940).pack(anchor="w")
    root.protocol("WM_DELETE_WINDOW",close);ensure_demo_catalog(usercat);refresh();show();poll()
    if smoke:
        root.update();lb.selection_set(0);show();root.update();assert canvas.find_all() and preview_data is not None
        old=photo.width();root.geometry("1500x800");root.update();assert canvas.find_all() and photo.width()>=old
        set_battery("99% (D110) — alimentação externa provável (02)");assert level.get()==99
        set_battery("resposta 01 58");assert level.get()==0
        add();assert qlist.size()==1;clear();assert qlist.size()==0
        root.destroy();print("PASS GUI offline: prévia, bateria, fila")
    else:root.mainloop()
if __name__=="__main__":
    if "--smoke-test" in sys.argv:
        with tempfile.TemporaryDirectory() as tmp:
            HOME=Path(tmp);gui(smoke=True)
    else:gui()

