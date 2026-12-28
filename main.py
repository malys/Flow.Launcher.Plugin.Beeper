"""Flow Launcher plugin `Beeper`: open a Beeper Desktop chat from Flow.
`beeper sylva` lists the chats whose title (group or person) or a participant name matches;
Enter opens the chat in Beeper, Tab autocompletes the chat title.
Uses the Beeper Desktop API (Settings > Developers in Beeper: enable the API, create a token).
Standard library only: Flow runs `main.py <JSON-RPC request>` and reads the JSON answer on stdout.
Self-check: `python main.py --selftest`."""
import json
import os
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import cache

DEFAULT_URL = "http://localhost:23373"
ICON = "icon.png"
LIMIT = 20
KEYWORD = "beeper"  # Tab completion writes the whole query, keyword included


def fold(text):
    """Case and accent insensitive form, for matching."""
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c))


def token(settings):
    """Token from the plugin settings, else the BEEPER_API_TOKEN environment variable (survives Flow resets)."""
    return (settings.get("token") or "").strip() or os.environ.get("BEEPER_API_TOKEN", "").strip()


def call(settings, method, path, body=None):
    url = urllib.parse.urlparse((settings.get("url") or "").strip())
    base = f"{url.scheme}://{url.netloc}" if url.netloc else DEFAULT_URL  # a pasted /v1/... path is ignored
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(base + path, data=data, method=method, headers={
        "Authorization": "Bearer " + token(settings), "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=3) as answer:
        return json.loads(answer.read() or b"null")


def search(text, settings):
    """Chats whose title or participant names match every word, most recent activity first."""
    def scope(name):
        params = urllib.parse.urlencode({"query": text, "scope": name, "limit": LIMIT})
        return call(settings, "GET", "/v1/chats/search?" + params).get("items") or []
    with ThreadPoolExecutor(2) as pool:
        titles, members = pool.map(scope, ("titles", "participants"))
    # The participant search also matches your own name in every chat: keep chats where someone else matches
    words = fold(text).split()
    found = titles + [c for c in members if any(all(w in fold(n) for w in words) for n in names(c))]
    chats = {}
    for chat in found:
        if not chat.get("mergedIntoChatID"):
            chats.setdefault(chat["id"], chat)
    return sorted(chats.values(), key=lambda c: c.get("lastActivity") or "", reverse=True)


def names(chat):
    items = (chat.get("participants") or {}).get("items") or []
    return [p.get("fullName") or p.get("username") or "" for p in items if not p.get("isSelf")]


def result(chat, text, rank, settings):
    kind = "Group" if chat.get("type") == "group" else "Chat"
    people = ", ".join(n for n in names(chat) if n)
    unread = f"{chat['unreadCount']} unread" if chat.get("unreadCount") else ""
    subtitle = " · ".join(s for s in (f"{kind} · {chat.get('network', '')}", unread,
                                      people if chat.get("type") == "group" else "") if s)
    score = (100 if fold(chat["title"]).startswith(fold(text)) else 50) - rank
    return {"Title": chat["title"], "SubTitle": subtitle, "IcoPath": ICON, "Score": score,
            "AutoCompleteText": KEYWORD + " " + chat["title"],
            # Flow sends the settings with queries only, not with actions: the action carries what it needs
            "JsonRPCAction": {"method": "focus", "parameters": [chat["id"], {k: settings.get(k) for k in ("token", "url")}]}}


def error(title, subtitle):
    return [{"Title": "Beeper: " + title, "SubTitle": subtitle, "IcoPath": ICON}]


def query(text, settings):
    text = text.strip()
    if len(text) < 2:
        return []
    if not token(settings):
        return error("set the API token in the plugin settings or BEEPER_API_TOKEN",
                     "Beeper > Settings > Developers: create a token, then Flow settings > Plugins > Beeper")
    try:
        chats = cache.cached("Beeper", f"{settings.get('url')}|{text}", lambda: search(text, settings), ttl=60)
    except urllib.error.HTTPError as exc:
        if b'"disabled"' in exc.read():
            return error("API disabled in Beeper", "Beeper > Settings > Developers: turn on Beeper Desktop API")
        return error(f"API answered {exc.code}", "Check the token in Flow settings > Plugins > Beeper")
    except (urllib.error.URLError, OSError) as exc:
        return error("Beeper Desktop API unreachable", f"Start Beeper and enable its API ({exc})")
    return [result(chat, text, rank, settings) for rank, chat in enumerate(chats)]


def selftest():
    cache.ROOT = None  # tests never touch the real cache
    chat = {"id": "!a", "title": "Sylvain Malnuit", "type": "single", "network": "WhatsApp", "unreadCount": 2,
            "participants": {"items": [{"fullName": "Sylvain Malnuit"}, {"fullName": "Me", "isSelf": True}]}}
    group = {"id": "!g", "title": "Équipe", "type": "group", "network": "Signal", "unreadCount": 0,
             "lastActivity": "2026-12-28T10:00:00Z",
             "participants": {"items": [{"fullName": "Sylvain Malnuit"}, {"fullName": "Éloïse"}]}}
    merged = dict(chat, id="!m", mergedIntoChatID="!a")
    mine = dict(group, id="!s", participants={"items": [{"fullName": "Sylvain Me", "isSelf": True}, {"fullName": "Bob"}]})
    answers = {"titles": [chat], "participants": [group, chat, merged, mine]}
    global call
    real, call = call, lambda s, m, path, b=None: {
        "items": answers[urllib.parse.parse_qs(urllib.parse.urlparse(path).query)["scope"][0]]}
    try:
        found = query("sylva", {"token": "t"})
    finally:
        call = real
    assert [r["Title"] for r in found] == ["Équipe", "Sylvain Malnuit"], found
    assert found[1]["Score"] > found[0]["Score"], found
    assert found[1]["AutoCompleteText"] == "beeper Sylvain Malnuit"
    assert found[1]["SubTitle"] == "Chat · WhatsApp · 2 unread", found[1]
    assert found[0]["SubTitle"] == "Group · Signal · Sylvain Malnuit, Éloïse", found[0]
    assert found[0]["JsonRPCAction"] == {"method": "focus", "parameters": ["!g", {"token": "t", "url": None}]}
    os.environ.pop("BEEPER_API_TOKEN", None)
    assert query("s", {"token": "t"}) == [] and "token" in query("sylva", {})[0]["Title"]
    os.environ["BEEPER_API_TOKEN"] = "env"
    assert token({}) == "env" and token({"token": " t "}) == "t"
    assert "token" not in query("sylva", {})[0]["Title"]  # the env token passes the settings check
    print("selftest ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
        sys.exit()
    request = json.loads(sys.argv[1])
    method, params = request.get("method"), request.get("parameters") or []
    settings = request.get("settings") or {}
    if method == "query":
        sys.stdout.buffer.write(json.dumps({"result": query(params[0], settings)}).encode("utf-8"))
    elif method == "focus":
        # An exception here reaches Flow as a fatal error that closes its window (e.g. HTTP 401 while
        # Beeper is locked after idle): bring Beeper to the front instead and say why.
        try:
            call(params[1] if len(params) > 1 else settings, "POST", "/v1/focus", {"chatID": params[0]})
        except (urllib.error.URLError, OSError) as exc:
            os.startfile("beeper://")
            reason = f"API answered {exc.code}" if isinstance(exc, urllib.error.HTTPError) else "API unreachable"
            sys.stdout.buffer.write(json.dumps({"method": "Flow.Launcher.ShowMsg", "parameters": [
                "Beeper: " + reason, "Beeper opened without the chat; check the token if it persists", ""]}).encode("utf-8"))
