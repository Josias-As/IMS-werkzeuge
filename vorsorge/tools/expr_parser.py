# Strenger Parser für Power-Automate-/Logic-Apps-Ausdrücke (Grammatik der Workflow Definition Language)
import re, json, sys
class PE(Exception): pass
TOK = re.compile(r"\s*(?:(?P<str>'(?:[^']|'')*')|(?P<num>-?\d+(?:\.\d+)?)|(?P<id>[A-Za-z_][A-Za-z0-9_]*)|(?P<sym>\?\[|\?\.|[()\[\],.]))")
def tokens(s):
    i, out = 0, []
    while i < len(s):
        if s[i:].strip() == "": break
        m = TOK.match(s, i)
        if not m or m.end() == i: raise PE(f"unerwartetes Zeichen bei {i}: {s[i:i+30]!r}")
        k = m.lastgroup; out.append((k, m.group(k))); i = m.end()
    return out
def parse(s):
    t = tokens(s); p = [0]
    def peek(): return t[p[0]] if p[0] < len(t) else (None, None)
    def eat(v=None, k=None):
        tk = peek()
        if tk[0] is None or (v and tk[1] != v) or (k and tk[0] != k): raise PE(f"erwartet {v or k}, gefunden {tk[1]!r} (Token {p[0]})")
        p[0] += 1; return tk
    def expr():
        k, v = peek()
        if k == "str" or k == "num": eat()
        elif k == "id":
            eat()
            if peek()[1] == "(":
                eat("(")
                if peek()[1] != ")":
                    expr()
                    while peek()[1] == ",": eat(","); expr()
                eat(")")
            elif v not in ("true", "false", "null"): raise PE(f"Bezeichner ohne Klammer: {v}")
        else: raise PE(f"unerwartet {v!r}")
        while peek()[1] in ("[", "?[", ".", "?."):
            s_ = eat()[1]
            if s_ in ("[", "?["): expr(); eat("]")
            else: eat(k="id")
    expr()
    if p[0] != len(t): raise PE(f"Rest nach Ausdruck: {t[p[0]][1]!r}")
def exprs(s):
    if s.startswith("@@"): return []
    if s.startswith("@") and not s.startswith("@{"): return [s[1:]]
    out, i = [], 0
    while True:
        j = s.find("@{", i)
        if j < 0: return out
        k, d, q = j + 2, 1, False
        while k < len(s) and d:
            c = s[k]
            if c == "'": q = not q
            elif not q:
                if c == "{": d += 1
                elif c == "}": d -= 1
            k += 1
        out.append(s[j + 2:k - 1]); i = k
def strs(o, path=""):
    if isinstance(o, str): yield path, o
    elif isinstance(o, dict):
        for kk, v in o.items(): yield from strs(v, path + "/" + kk)
    elif isinstance(o, list):
        for n, v in enumerate(o): yield from strs(v, path + f"/{n}")
if __name__ == "__main__":
    d = json.load(open(sys.argv[1], encoding="utf-8"))["properties"]["definition"]
    n = fehler = 0
    for path, s in strs(d):
        for e in exprs(s):
            n += 1
            try: parse(e)
            except PE as x:
                fehler += 1; print("FEHLER", path[-90:], "|", x, "|", e[:150])
    print(f"{sys.argv[1]}: {n} Ausdrücke geparst, {fehler} Fehler"); sys.exit(1 if fehler else 0)
