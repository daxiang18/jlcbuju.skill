"""Check prerequisites and launch the local EDA workflow on Windows."""
import argparse, json, os, shutil, subprocess, sys, time, urllib.request, webbrowser
from pathlib import Path

root = Path(__file__).resolve().parents[1]
home = Path.home()
# 3457 belongs to the easyeda-api web proxy. Keep in step with WEB_PORT in connect.mjs.
WEB_PORT = 9333
get = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def status(port, path):
    try:
        with get.open(f"http://127.0.0.1:{port}/{path}", timeout=.3) as r:
            return json.load(r)
    except (OSError, ValueError):
        return None


def spawn(args):
    return subprocess.Popen([str(x) for x in args], cwd=root,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def reply(text):
    """The CLI may print notice lines around its JSON reply. Use the last line that parses."""
    for line in reversed(text.splitlines()):
        if line.strip().startswith("{"):
            try:
                return json.loads(line)
            except ValueError:
                pass
    return json.loads(text)


def sessions_for(value, project):
    """Sessions whose project path is the given file. The CLI has no dependable status field."""
    items = value.get("sessions", []) if isinstance(value, dict) else value
    found = []
    for item in items if isinstance(items, list) else []:
        try:
            if isinstance(item, dict) and item.get("path") and Path(item["path"]).resolve() == project:
                found.append(item)
        except OSError:
            pass
    return found


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["web","desktop","offline","cli"])
    p.add_argument("--start", action="store_true", help="launch missing local programs")
    p.add_argument("--install", action="store_true", help="install missing dependencies")
    p.add_argument("--bridge", type=Path, help="trusted easyeda-api directory")
    p.add_argument("--app", type=Path, help="browser or EDA executable")
    p.add_argument("--wait", type=int, default=10)
    p.add_argument("--port", type=int, default=WEB_PORT, help="debugging port of the dedicated browser")
    p.add_argument("--project", type=Path, help="independent JLCBUJU-TEST-*.eprj3")
    args = p.parse_args()
    if args.mode == "offline":
        if args.install:
            subprocess.run([sys.executable, "-m", "pip", "install", "-r", str(root/"requirements.txt")],check=True)
        import numpy, skimage
        print("Offline OK",numpy.__version__,skimage.__version__)
        return
    node = shutil.which("node")
    if not node and args.install and shutil.which("winget"):
        subprocess.run(["winget","install","--id","OpenJS.NodeJS.LTS","--exact"],check=True)
        node = shutil.which("node") or str(Path(os.getenv("ProgramFiles",""))/"nodejs/node.exe")
    if not node or not Path(node).is_file():
        sys.exit("Install Node.js LTS from https://nodejs.org/ and reopen terminal")
    version = subprocess.check_output([node,"-p","process.versions.node"],text=True).strip()
    print("Node",version,flush=True)
    if tuple(map(int,version.split(".")[:2])) < (22,4):
        sys.exit("Upgrade Node.js to 22.4+")
    local = Path(os.getenv("LOCALAPPDATA",home))
    if args.mode == "cli":
        from os import environ
        paths=[args.app] if args.app else [Path(exe) for exe in
              [environ.get("JLCEDA_CLI"),shutil.which("lceda-pro"),shutil.which("easyeda-pro"),
               local/"Programs/lceda-pro/lceda-pro.exe",Path(os.getenv("ProgramFiles",""))/"lceda-pro/lceda-pro.exe"] if exe]
        app=next((x.resolve() for x in paths if x.is_file()),None)
        if not app:
            sys.exit("Supply --app PATH to lceda-pro.exe (easyeda-pro.exe for the overseas edition)")
        def call(*cmd):
            try:
                done=subprocess.run([str(app),*cmd],timeout=180,capture_output=True,text=True,encoding="utf8",
                                    errors="replace",creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
                obj=reply(done.stdout)
            except subprocess.TimeoutExpired:
                sys.exit("CLI did not answer in time. Open the client once and try again")
            except (OSError,ValueError):
                sys.exit("CLI unavailable. Check the path and the client version")
            if not obj.get("ok"):
                sys.exit("CLI error "+json.dumps(obj.get("error"),ensure_ascii=False)[:400])
            return obj.get("value")
        if not args.project:
            listed=call("session","list")
            listed=listed.get("sessions",[]) if isinstance(listed,dict) else listed
            print("CLI detected",app,"sessions",len(listed or []))
            return
        f=args.project.resolve(strict=True)
        if f.suffix!=".eprj3" or not f.stem.startswith("JLCBUJU-TEST-"):
            sys.exit("Only an independently imported JLCBUJU-TEST-*.eprj3 is supported")
        sessions=sessions_for(call("session","list"),f)
        if not sessions and args.start:
            sessions=[call("open","--path",str(f))]
        if len(sessions)!=1:
            sys.exit("Need one matching session, use --start for a new session")
        sid=sessions[0].get("sessionId") or sessions[0].get("id")
        if not sid:
            sys.exit("Session id missing in the CLI reply. Check the client version")
        if args.start:
            js="""const p=await eda.dmt_Project.getCurrentProjectInfo();
if(p?.friendlyName!==__CLI__.args.name)throw Error('Wrong project');
const docs=await eda.dmt_Pcb.getAllPcbsInfo();
if(docs.length!==1) throw Error('Expected one PCB');
await eda.dmt_EditorControl.openDocument(docs[0].uuid);
if(eda.dmt_EditorControl.waitForDocumentReady)await eda.dmt_EditorControl.waitForDocumentReady(docs[0].uuid);
return true;"""
            call("invoke","--session",sid,"--code",js,"--args",json.dumps({"name":f.stem}))
        environ.update(JLCEDA_CLI=str(app),JLCEDA_SESSION=sid)
        print("Set JLCEDA_CLI to",app,"and JLCEDA_SESSION to",sid,flush=True)
        sys.exit(subprocess.call([node,str(root/"scripts/practice.mjs"),"cli",f.stem,"drc"]))
    if args.mode == "desktop":
        def find():
            for port in range(49620,49630):
                info = status(port,"health")
                if isinstance(info,dict) and info.get("service")=="easyeda-bridge":
                    yield port,info
        found = list(find())
        if not found and args.start:
            paths = [args.bridge] if args.bridge else [home/d/"skills/easyeda-api" for d in
                     (".agents",".claude",".codex",".workbuddy",".codebuddy")]
            base = next((d for d in paths if (d/"scripts/bridge-server.mjs").is_file()),None)
            if not base:
                if args.install:
                    webbrowser.open("https://clawhub.ai/yanranxiaoxi/skills/easyeda-api")
                sys.exit("Install easyeda-api then supply --bridge DIRECTORY")
            if not (base/"node_modules/ws").is_dir():
                if not args.install:
                    sys.exit("Missing bridge dependencies. Run with --install --start")
                subprocess.run([shutil.which("npm.cmd") or "npm","install","--ignore-scripts","--no-audit"],cwd=base,check=True)
            proc = spawn([node,base/"scripts/bridge-server.mjs"])
            print("Bridge PID",proc.pid,flush=True)
            time.sleep(2)
            found = list(find())
        if args.start and os.name=="nt" and "lceda-pro.exe" not in subprocess.check_output(
                ["tasklist","/FI","IMAGENAME eq lceda-pro.exe"],text=True,errors="ignore").lower():
            choices = [args.app] if args.app else [local/"Programs/lceda-pro/lceda-pro.exe", Path(os.getenv("ProgramFiles",""))/"lceda-pro/lceda-pro.exe"]
            app = next((d for d in choices if d.is_file()),None)
            if app:
                spawn([app])
            else:
                print("Open EDA or provide --app EXE")
        print("Detected bridges",[(p,v.get("edaWindowCount")) for p,v in found],flush=True)
        if args.install and not any(i.get("edaConnected") for _,i in found):
            webbrowser.open("https://jlc-ext.com/item/oshwhub/run-api-gateway")
    else:
        if args.start and status(args.port,"json/list") is None:
            choices = [args.app] if args.app else [Path(os.getenv("ProgramFiles(x86)",""))/"Microsoft/Edge/Application/msedge.exe",
                  Path(os.getenv("ProgramFiles",""))/"Google/Chrome/Application/chrome.exe"]
            browser = next((d for d in choices if d.is_file()),None)
            if not browser:
                sys.exit("Specify a trusted browser with --app EXE")
            spawn([browser,"--remote-debugging-address=127.0.0.1","--remote-debugging-port="+str(args.port),
                   "--user-data-dir="+str(local/"jlcbuju-edge"),"https://pro.lceda.cn/"])
    end = time.monotonic()+max(0,args.wait)
    while True:
        if args.mode=="web":
            tabs = status(args.port,"json/list")
            ports = [args.port] if isinstance(tabs,list) and any(x.get("url","").startswith(("https://pro.lceda.cn/","https://pro.easyeda.com/")) for x in tabs) else []
        else:
            ports = [i for i,h in find() if h.get("edaConnected")]
        if len(ports)>1:
            sys.exit("More than one connected bridge. Stop extra bridges first.")
        if ports:
            print("Port",ports[0],flush=True)
            sys.exit(subprocess.call([node,str(root/"scripts/connect.mjs"),args.mode,str(ports[0])]))
        if time.monotonic()>=end:
            sys.exit("Open one practice PCB and enable Run API Gateway" if args.mode=="desktop" else "Sign in and open one PCB in the dedicated browser")
        time.sleep(2)


if __name__=="__main__":
    main()
