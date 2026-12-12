import json, os, sys, urllib.request
T = os.environ["TG_TOKEN"].strip()
c = json.load(open(os.path.join(os.path.dirname(__file__), "config.json"), encoding="utf-8"))
def call(m, **p):
    r = urllib.request.Request(f"https://api.telegram.org/bot{T}/{m}", json.dumps(p).encode(), {"Content-Type": "application/json"})
    try:
        out = json.load(urllib.request.urlopen(r))
    except urllib.error.HTTPError as e:
        out = json.load(e)
    print(m, "ok" if out.get("ok") else out)
    return out.get("ok")
ok = all([
    call("setMyName", name=c["name"]),
    call("setMyShortDescription", short_description=c["short_description"]),
    call("setMyDescription", description=c["description"]),
    call("setMyCommands", commands=c["commands"]),
    call("setChatMenuButton", menu_button={"type": "web_app", "text": c["menu_button"]["text"], "web_app": {"url": c["menu_button"]["url"]}}),
])
sys.exit(0 if ok else 1)
