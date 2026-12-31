"""Public workspace URLs plus narrow, exact aliases for existing clients."""
WORKSPACES = ("data", "assets", "research", "funds", "monitor", "lab", "strategies", "review")
# These are stable aliases, not a sequence derived from the current workspace order.
LEGACY_API = {"r1": "data", "r2": "assets", "r3": "research", "r4": "funds",
              "r5": "monitor", "r6": "lab", "r7": "strategies", "r8": "review"}


def canonical_api(path):
    parts = path.split("/", 3)
    if len(parts) == 4 and parts[:2] == ["", "api"] and parts[2] in LEGACY_API:
        return "/api/" + LEGACY_API[parts[2]] + "/" + parts[3]
    return path


STATIC = {
    "/": "index.html", "/index.html": "index.html", "/InvestPilot.html": "InvestPilot.html",
    "/app.js": "app.js", "/app.css": "app.css", "/THIRD_PARTY_NOTICES.txt": "THIRD_PARTY_NOTICES.txt",
    "/templates/evidence.json": "evidence.json", "/templates/holdings.csv": "holdings.csv",
    "/manifest.webmanifest": "manifest.webmanifest", "/investpilot-icon.svg": "investpilot-icon.svg",
}
for name in WORKSPACES:
    STATIC["/" + name] = STATIC["/" + name + "/"] = name + ".html"
    for ext in (".css", ".js"):
        STATIC["/static/" + name + ext] = name + ext
# Older cached pages and bookmarked template links must still work.
for legacy, name in LEGACY_API.items():
    for ext in (".css", ".js"):
        STATIC["/" + legacy + ext] = name + ext
STATIC.update({"/r1-format.json": "evidence.json", "/r2-template.csv": "holdings.csv"})
