# Statische Prüfung einer Power-Automate-definition.json (Kopie aus claude.ai-Projekt claude/tools/validate_flow.py)
# Aufruf: python3 -I validate_flow.py <definition.json>
import json, re, sys

def walk(acts, parent, path, out):
    for n, a in acts.items():
        out.append((n, a, parent, path))
        t = a.get("type")
        if t in ("Scope", "Until", "Foreach"):
            walk(a.get("actions", {}), n, path + [(n, t, "actions")], out)
        elif t == "If":
            walk(a.get("actions", {}), n + "#yes", path + [(n, t, "yes")], out)
            walk(a.get("else", {}).get("actions", {}), n + "#no", path + [(n, t, "no")], out)

def check(fn):
    d = json.load(open(fn, encoding="utf-8"))
    df = d["properties"]["definition"]
    errs, warns = [], []
    allacts = []
    walk(df["actions"], "ROOT", [], allacts)
    byname = {}
    for n, a, parent, path in allacts:
        if n in byname:
            errs.append(f"Name doppelt: {n}")
        byname[n] = (a, parent, path)
        if len(n) > 80:
            errs.append(f"Name >80: {n}")
    for n_, a_, parent_, path_ in allacts:
        if len(path_) > 8:
            errs.append(f"Verschachtelung {len(path_)} > 8: {n_}")
    if len(allacts) > 500:
        errs.append(f"Mehr als 500 Aktionen: {len(allacts)}")
    def _strs(o):
        if isinstance(o, str): yield o
        elif isinstance(o, dict):
            for v in o.values(): yield from _strs(v)
        elif isinstance(o, list):
            for v in o: yield from _strs(v)
    for st in _strs(df):
        if st.startswith("@") and len(st) > 8192:
            errs.append(f"Ausdruck länger als 8192 Zeichen: {st[:60]}")
    trig = list(df["triggers"].keys())
    siblings = {}
    for n, a, parent, path in allacts:
        siblings.setdefault(parent, set()).add(n)
    for n, a, parent, path in allacts:
        for ra, st in (a.get("runAfter") or {}).items():
            if ra not in siblings[parent]:
                errs.append(f"runAfter fremd: {n} -> {ra}")
            for s in st:
                if s not in ("Succeeded", "Failed", "Skipped", "TimedOut"):
                    errs.append(f"runAfter-Status ungültig: {n} {s}")
    for parent, sib in siblings.items():
        graph = {n: list((byname[n][0].get("runAfter") or {}).keys()) for n in sib}
        seen, stack = set(), set()
        def dfs(x):
            if x in stack:
                errs.append(f"Zyklus bei {x}"); return
            if x in seen: return
            stack.add(x)
            for y in graph.get(x, []):
                if y in graph: dfs(y)
            stack.discard(x); seen.add(x)
        for x in graph: dfs(x)
    def preds(n):
        res = set()
        a, parent, path = byname[n]
        todo = list((a.get("runAfter") or {}).keys())
        while todo:
            x = todo.pop()
            if x in res: continue
            res.add(x)
            if x in byname:
                todo += list((byname[x][0].get("runAfter") or {}).keys())
        for x in list(res):
            if x in byname:
                res |= set(desc(x))
        for (cn, ct, br) in path:
            res.add(cn)
            res |= preds_container(cn)
        return res
    def desc(x):
        a = byname[x][0]
        out = []
        for sub in (a.get("actions", {}), a.get("else", {}).get("actions", {})):
            for k in sub:
                out.append(k); out += desc(k)
        return out
    memo = {}
    def preds_container(cn):
        if cn not in memo:
            memo[cn] = set()
            memo[cn] = preds(cn) - {cn}
        return memo[cn]
    refre = re.compile(r"(actions|body|outputs|items|result)\('([^']+)'\)")
    varre = re.compile(r"variables\('([^']+)'\)")
    inits = {}
    for n, a, parent, path in allacts:
        if a.get("type") == "InitializeVariable":
            if parent != "ROOT":
                errs.append(f"Init nicht auf oberster Ebene: {n}")
            for v in a["inputs"]["variables"]:
                inits[v["name"]] = v["type"]
    for n, a, parent, path in allacts:
        own = {k: v for k, v in a.items() if k not in ("actions", "else")}
        s = json.dumps(own, ensure_ascii=False)
        p = None
        for kind, ref in refre.findall(s):
            if ref in trig and kind in ("body", "outputs"):
                continue
            if ref not in byname:
                errs.append(f"Referenz unbekannt: {n} -> {kind}('{ref}')"); continue
            if kind == "items":
                if byname[ref][0].get("type") != "Foreach" or ref not in [c for c, _, _ in path]:
                    errs.append(f"items() außerhalb Foreach: {n} -> {ref}")
                continue
            if p is None:
                p = preds(n)
            if ref not in p:
                errs.append(f"Referenz nicht sicher vorher gelaufen: {n} -> {kind}('{ref}')")
        for v in varre.findall(s):
            if v not in inits:
                errs.append(f"Variable nicht initialisiert: {n} -> {v}")
        t = a.get("type")
        if t in ("SetVariable", "IncrementVariable", "AppendToArrayVariable"):
            v = a["inputs"]["name"]
            if v not in inits:
                errs.append(f"Set auf unbekannte Variable: {n} -> {v}")
        if t == "Terminate":
            for (cn, ct, br) in path:
                if ct in ("Until", "Foreach"):
                    errs.append(f"Terminate in Schleife: {n} in {cn}")
        if t in ("SetVariable", "IncrementVariable", "AppendToArrayVariable"):
            for (cn, ct, br) in path:
                if ct == "Foreach":
                    rc = byname[cn][0].get("runtimeConfiguration", {}).get("concurrency", {}).get("repetitions")
                    if rc != 1:
                        errs.append(f"Variable in paralleler Foreach: {n}")
        def strs(o):
            if isinstance(o, str): yield o
            elif isinstance(o, dict):
                for v in o.values(): yield from strs(v)
            elif isinstance(o, list):
                for v in o: yield from strs(v)
        for st in strs(own):
            for ex in extract_exprs(st):
                if not balanced(ex):
                    errs.append(f"Ausdruck unbalanciert in {n}: {ex[:120]}")
                if "@{" in ex:
                    errs.append(f"@{{…}} innerhalb eines Ausdrucks (nicht erlaubt) in {n}: {ex[:120]}")
    return errs, warns, len(allacts)

def extract_exprs(s):
    out = []
    if s.startswith("@") and not s.startswith("@{") and not s.startswith("@@"):
        out.append(s[1:])
        return out
    i = 0
    while True:
        j = s.find("@{", i)
        if j < 0: break
        k, depth, q = j + 2, 1, False
        while k < len(s) and depth:
            c = s[k]
            if c == "'":
                q = not q
            elif not q:
                if c == "{": depth += 1
                elif c == "}": depth -= 1
            k += 1
        out.append(s[j + 2:k - 1])
        i = k
    return out

def balanced(ex):
    depth, q = 0, False
    for c in ex:
        if c == "'":
            q = not q
        elif not q:
            if c in "([": depth += 1
            elif c in ")]": depth -= 1
            if depth < 0: return False
    return depth == 0 and not q

if __name__ == "__main__":
    e, w, n = check(sys.argv[1])
    print(f"{sys.argv[1]}: {n} Aktionen, {len(e)} Fehler, {len(w)} Hinweise")
    for x in e: print("FEHLER", x)
    for x in w: print("HINWEIS", x)
    sys.exit(1 if e else 0)
