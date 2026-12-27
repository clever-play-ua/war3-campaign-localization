"""Check a decompiled Forsaken Kingdom script against Blizzard's original bytecode (docs/KNOWLEDGE.md 7.1c).

    python tools/fk/check_lua.py all [--version V] [--maps ...] [--seeds 5] [--fix]        # the scripts of a version
    python tools/fk/check_lua.py structure <orig.luac> <decompiled.lua>
    python tools/fk/check_lua.py diff      <orig.luac> <decompiled.lua> [--seeds 3]
    python tools/fk/check_lua.py selftest  <decompiled.lua>                                # compares the source with itself

--fix: with the repairs of patch_paths.fix_decompiler, as in the build. Expected: 0 errors; UndeadRE01_04, UndeadRE02 and
UndeadRE02_01 show differences in the trace that are noise (KNOWLEDGE.md 7.1c). "all" ends with exit code 1 if a script has errors.
With --version only the maps are looked at that this version does not share with an older one.

Level 2 "structure": the decompiled source is compiled again with stock Lua 5.3 (lupa) and both function trees are
compared function by function (same order = source order): parameters, vararg, upvalue count and names, number of
nested functions, the constant set (numbers compared as float32 / int32 like Blizzard's build), and local variable
names. Code length and call counts are reported only as soft statistics (a decompiler may write the same logic with
other instructions).

Level 3 "diff": both scripts run in two separate stock Lua 5.3 states (Blizzard's bytecode is converted to the stock
format: int32 -> int64, float32 -> double). Every native of common.j and every function of Blizzard.j is a stub that
appends "name(args)" to a trace and returns a deterministic value derived from (seed, call number, name); handles are
proxy objects with ids; common.j/Blizzard.j constants are real values where they are literals. The run: chunk, config(),
main(), then every callback the script registered (trigger actions/conditions, timers, filters, ForGroup/ForForce
callbacks...) once, in registration order, including callbacks registered by callbacks. Each step has a budget of
native calls; the traces of the original and the decompiled script must be identical. Run with several seeds so that
branches on stub results go both ways.
"""
import argparse, json, os, re, struct, sys, time

import common

# ----------------------------------------------------------------------------- Lua 5.3 bytecode

LUA_SIG = b"\x1bLua"
LUAC_DATA = b"\x19\x93\r\n\x1a\n"


class Reader:
    def __init__(self, data):
        self.d, self.p = data, 0

    def take(self, n):
        b = self.d[self.p:self.p + n]
        if len(b) != n:
            raise ValueError("truncated bytecode at %d" % self.p)
        self.p += n
        return b

    def byte(self):
        return self.take(1)[0]


def parse(data):
    """-> dict(header=..., main=function tree). Works for any declared int/size_t/Instruction/Integer/Number widths."""
    r = Reader(data)
    if r.take(4) != LUA_SIG or r.byte() != 0x53 or r.byte() != 0 or r.take(6) != LUAC_DATA:
        raise ValueError("not a Lua 5.3 chunk")
    si, ss, sins, sint, snum = (r.byte() for _ in range(5))
    hdr = dict(int=si, size_t=ss, instr=sins, integer=sint, number=snum)
    ifmt = {4: "<i", 8: "<q"}[sint]
    nfmt = {4: "<f", 8: "<d"}[snum]
    r.take(sint)  # LUAC_INT
    r.take(snum)  # LUAC_NUM
    hdr["main_upvalues"] = r.byte()

    def cint():
        return struct.unpack({4: "<i", 8: "<q"}[si], r.take(si))[0]

    def size():
        return struct.unpack({4: "<I", 8: "<Q"}[ss], r.take(ss))[0]

    def string():
        n = r.byte()
        if n == 0xFF:
            n = size()
        if n == 0:
            return None
        return r.take(n - 1)

    def function(psource):
        f = {}
        src = string()
        f["source"] = src if src is not None else psource
        f["linedefined"], f["lastlinedefined"] = cint(), cint()
        f["numparams"], f["is_vararg"], f["maxstack"] = r.byte(), r.byte(), r.byte()
        n = cint()
        code = r.take(n * sins)
        f["code"] = [int.from_bytes(code[i:i + sins], "little") for i in range(0, len(code), sins)]
        consts = []
        for _ in range(cint()):
            t = r.byte()
            if t == 0:
                consts.append(("nil", None))
            elif t == 1:
                consts.append(("bool", bool(r.byte())))
            elif t == 3:
                consts.append(("float", struct.unpack(nfmt, r.take(snum))[0]))
            elif t == 0x13:
                consts.append(("int", struct.unpack(ifmt, r.take(sint))[0]))
            elif t in (4, 0x14):
                consts.append(("str", string()))
            else:
                raise ValueError("bad constant type %d" % t)
        f["consts"] = consts
        f["upvalues"] = [(r.byte(), r.byte()) for _ in range(cint())]
        f["protos"] = [function(f["source"]) for _ in range(cint())]
        f["lineinfo"] = [cint() for _ in range(cint())]
        f["locvars"] = [(string(), cint(), cint()) for _ in range(cint())]
        f["upnames"] = [string() for _ in range(cint())]
        return f

    main = function(None)
    if r.p != len(data):
        raise ValueError("%d trailing bytes" % (len(data) - r.p))
    return {"header": hdr, "main": main}


def to_stock(data):
    """Blizzard 4/4 chunk -> stock Lua 5.3 chunk (int 4, size_t 8, Instruction 4, Integer 8, Number 8)."""
    ch = parse(data)
    if ch["header"]["int"] != 4 or ch["header"]["instr"] != 4:
        raise ValueError("unexpected int/Instruction width")
    out = bytearray(LUA_SIG + b"\x53\x00" + LUAC_DATA + bytes([4, 8, 4, 8, 8]))
    out += struct.pack("<q", 0x5678) + struct.pack("<d", 370.5) + bytes([ch["header"]["main_upvalues"]])

    def string(s):
        if s is None:
            out.append(0)
            return
        n = len(s) + 1
        if n < 0xFF:
            out.append(n)
        else:
            out.append(0xFF)
            out.extend(struct.pack("<Q", n))
        out.extend(s)

    def function(f, psource):
        string(None if f["source"] == psource else f["source"])
        out.extend(struct.pack("<ii", f["linedefined"], f["lastlinedefined"]))
        out.extend(bytes([f["numparams"], f["is_vararg"], f["maxstack"]]))
        out.extend(struct.pack("<i", len(f["code"])))
        for ins in f["code"]:
            out.extend(struct.pack("<I", ins))
        out.extend(struct.pack("<i", len(f["consts"])))
        for t, v in f["consts"]:
            if t == "nil":
                out.append(0)
            elif t == "bool":
                out.extend(bytes([1, int(v)]))
            elif t == "float":
                out.append(3); out.extend(struct.pack("<d", v))
            elif t == "int":
                out.append(0x13); out.extend(struct.pack("<q", v))
            else:
                out.append(0x14 if len(v) > 40 else 4); string(v)
        out.extend(struct.pack("<i", len(f["upvalues"])))
        for a, b in f["upvalues"]:
            out.extend(bytes([a, b]))
        out.extend(struct.pack("<i", len(f["protos"])))
        for p in f["protos"]:
            function(p, f["source"])
        out.extend(struct.pack("<i", len(f["lineinfo"])))
        for li in f["lineinfo"]:
            out.extend(struct.pack("<i", li))
        out.extend(struct.pack("<i", len(f["locvars"])))
        for name, a, b in f["locvars"]:
            string(name); out.extend(struct.pack("<ii", a, b))
        out.extend(struct.pack("<i", len(f["upnames"])))
        for name in f["upnames"]:
            string(name)

    function(ch["main"], None)
    return bytes(out)


def f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]


def i32(x):
    return ((x + 2 ** 31) % 2 ** 32) - 2 ** 31


def norm_const(t, v):
    if t == "float":
        return ("num", f32(v)) if v == v else ("num", "nan")
    if t == "int":
        return ("int", i32(v))
    return (t, v)


OP_CALL, OP_TAILCALL = 36, 37  # Lua 5.3 opcodes
OPNAMES = ("MOVE LOADK LOADKX LOADBOOL LOADNIL GETUPVAL GETTABUP GETTABLE SETTABUP SETUPVAL SETTABLE NEWTABLE SELF "
           "ADD SUB MUL MOD POW DIV IDIV BAND BOR BXOR SHL SHR UNM BNOT NOT LEN CONCAT JMP EQ LT LE TEST TESTSET "
           "CALL TAILCALL RETURN FORLOOP FORPREP TFORCALL TFORLOOP SETLIST CLOSURE VARARG EXTRAARG").split()


def tokens(f):
    """Register-free view of a function's code: what is computed, compared, called, with which constants.
    Two compilations of equivalent source usually differ only in registers and jump lengths, which are dropped;
    a flipped comparison (EQ/LT/LE A flag, TEST/TESTSET C flag), a changed constant or a lost call is kept."""
    k = [norm_const(*c) for c in f["consts"]]
    rk = lambda x: ("K", k[x - 256]) if x >= 256 and x - 256 < len(k) else "R"
    out = []
    for ins in f["code"]:
        op = ins & 0x3F
        a, c, b, bx = (ins >> 6) & 0xFF, (ins >> 14) & 0x1FF, (ins >> 23) & 0x1FF, ins >> 14
        name = OPNAMES[op] if op < len(OPNAMES) else "OP%d" % op
        if name in ("MOVE", "JMP", "LOADNIL", "EXTRAARG"):
            continue  # register shuffles and jump distances are compiler details
        if name == "LOADK":
            out.append((name, k[bx] if bx < len(k) else None))
        elif name in ("EQ", "LT", "LE"):
            out.append((name, a, rk(b), rk(c)))
        elif name in ("TEST", "TESTSET"):
            out.append(("TEST", c))
        elif name in ("GETTABUP", "GETTABLE", "SELF"):
            out.append((name, rk(c)))
        elif name in ("SETTABUP", "SETTABLE"):
            out.append((name, rk(b), rk(c)))
        elif name in ("CALL", "TAILCALL"):
            out.append((name, b))
        elif name == "LOADBOOL":
            out.append((name, b))
        elif name in ("ADD", "SUB", "MUL", "MOD", "POW", "DIV", "IDIV", "BAND", "BOR", "BXOR", "SHL", "SHR"):
            out.append((name, rk(b), rk(c)))
        else:
            out.append((name,))
    return out


def flatten(f, path="0", out=None):
    out = [] if out is None else out
    out.append((path, f))
    for i, p in enumerate(f["protos"]):
        flatten(p, path + "." + str(i), out)
    return out


def compare_structure(orig, mine):
    """Both parsed chunks. -> dict with counts and a list of differences."""
    a, b = flatten(orig["main"]), flatten(mine["main"])
    rep = {"functions_orig": len(a), "functions_decompiled": len(b), "checks": 0, "errors": [], "soft": {}}
    if len(a) != len(b):
        rep["errors"].append("function count %d != %d" % (len(a), len(b)))
    soft = {"code_len_equal": 0, "code_len_diff": 0, "calls_equal": 0, "calls_diff": 0, "locals_equal": 0,
            "locals_diff": 0, "instructions_equal": 0, "instructions_diff": 0}
    rep["instruction_diffs"] = []
    for (pa, fa), (pb, fb) in zip(a, b):
        where = "fn %s (orig line %d)" % (pa, fa["linedefined"])
        checks = [
            ("path", pa, pb),
            ("numparams", fa["numparams"], fb["numparams"]),
            ("is_vararg", fa["is_vararg"], fb["is_vararg"]),
            ("upvalue count", len(fa["upvalues"]), len(fb["upvalues"])),
            ("upvalue names", fa["upnames"], fb["upnames"]),
            ("nested functions", len(fa["protos"]), len(fb["protos"])),
            ("constants", sorted(map(repr, {norm_const(*c) for c in fa["consts"]})),
             sorted(map(repr, {norm_const(*c) for c in fb["consts"]}))),
        ]
        for name, x, y in checks:
            rep["checks"] += 1
            if x != y:
                if name == "constants":
                    sx, sy = set(x), set(y)
                    rep["errors"].append("%s: constants only in original %s, only in decompiled %s"
                                         % (where, sorted(sx - sy)[:8], sorted(sy - sx)[:8]))
                else:
                    rep["errors"].append("%s: %s %r != %r" % (where, name, x, y))
        calls = lambda f: sum(1 for i in f["code"] if (i & 0x3F) in (OP_CALL, OP_TAILCALL))
        soft["code_len_equal" if len(fa["code"]) == len(fb["code"]) else "code_len_diff"] += 1
        soft["calls_equal" if calls(fa) == calls(fb) else "calls_diff"] += 1
        la = sorted(n for n, _, _ in fa["locvars"] if n and not n.startswith(b"("))
        lb = sorted(n for n, _, _ in fb["locvars"] if n and not n.startswith(b"("))
        soft["locals_equal" if la == lb else "locals_diff"] += 1
        ta, tb = tokens(fa), tokens(fb)
        if ta == tb:
            soft["instructions_equal"] += 1
        else:
            soft["instructions_diff"] += 1
            import difflib
            sm = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
            first = next((op for op in sm.get_opcodes() if op[0] != "equal"), None)
            rep["instruction_diffs"].append({
                "function": pa, "orig_line": fa["linedefined"], "similarity": round(sm.ratio(), 3),
                "first": None if not first else {"kind": first[0], "original": [str(x) for x in ta[first[1]:first[2]][:6]],
                                                 "decompiled": [str(x) for x in tb[first[3]:first[4]][:6]]}})
    rep["soft"] = soft
    return rep


# ----------------------------------------------------------------------------- Lua runtime (lupa)

def lua_runtime():
    try:
        import lupa.lua53 as lupa53
    except ImportError:
        raise SystemExit("needs lupa with Lua 5.3: pip install lupa")
    return lupa53.LuaRuntime(unpack_returned_tuples=True, register_eval=False, encoding=None)


def ex(L, code, *args):
    """execute with everything as bytes (encoding=None runtime): Lua strings come back as bytes."""
    b = lambda x: x.encode("utf-8") if isinstance(x, str) else x
    return L.execute(b(code), *[b(x) for x in args])


def compile_source(src):
    L = lua_runtime()
    dump = ex(L, "local src = ...; local f, e = load(src, '=decompiled', 't'); "
                     "if not f then return nil, e end; return string.dump(f)", src)
    if isinstance(dump, tuple) or dump is None:
        e = dump[1] if isinstance(dump, tuple) else dump
        raise SystemExit("decompiled source does not compile: %s" % (e.decode("utf-8", "replace") if isinstance(e, bytes) else e))
    return dump


# ----------------------------------------------------------------------------- API from common.j / Blizzard.j

JTYPES_INT = {"integer"}
JTYPES_REAL = {"real"}


def read_api(api_dir):
    """-> (functions {name: (params [(type, name)], ret)}, constants {name: (type, value-expr)})"""
    funcs, consts = {}, {}
    for fn in ("common.j", "Blizzard.j"):
        txt = open(os.path.join(api_dir, fn), encoding="utf-8", errors="replace").read()
        for m in re.finditer(r"^\s*(?:constant\s+)?(?:native|function)\s+(\w+)\s+takes\s+(.*?)\s+returns\s+(\w+)",
                             txt, re.M):
            params = [] if m.group(2).strip() == "nothing" else \
                [tuple(p.split()) for p in m.group(2).split(",")]
            funcs[m.group(1)] = (params, m.group(3))
        g = re.search(r"^globals(.*?)^endglobals", txt, re.M | re.S)
        if g:
            for line in g.group(1).splitlines():
                line = line.split("//")[0].strip()
                m = re.match(r"(?:constant\s+)?(\w+)\s+(array\s+)?(\w+)\s*(?:=\s*(.+))?$", line)
                if m:
                    t, arr, name, val = m.group(1), m.group(2), m.group(3), m.group(4)
                    consts[name] = (t, None if arr else (val.strip() if val else None), bool(arr))
    return funcs, consts


def jass_value(t, expr, consts, seen=()):
    """Literal JASS value -> Lua source, or None (then the constant becomes a handle proxy)."""
    if expr is None:
        return {"integer": "0", "real": "0.0", "boolean": "false", "string": "nil"}.get(t)
    e = expr.strip()
    if re.fullmatch(r"-?\d+", e):
        return e if t == "integer" else e + ".0"
    if re.fullmatch(r"-?\d*\.\d*", e):
        return e if e not in (".", "-.") else "0.0"
    if re.fullmatch(r"\$[0-9A-Fa-f]+|0x[0-9A-Fa-f]+", e):
        return str(int(e.replace("$", "0x"), 16))
    if re.fullmatch(r"'(.{4})'", e):
        return str(int.from_bytes(e[1:5].encode("latin-1"), "big"))
    if e in ("true", "false"):
        return e
    if e.startswith('"') and e.endswith('"'):
        return json.dumps(e[1:-1])
    if t in ("integer", "real") and re.fullmatch(r"[\w\s+\-*/().]+", e):
        # arithmetic of other constants: substitute recursively
        def sub(m):
            n = m.group(0)
            if n in consts and n not in seen:
                v = jass_value(consts[n][0], consts[n][1], consts, seen + (n,))
                return "(" + v + ")" if v is not None else "nil"
            return n
        out = re.sub(r"[A-Za-z_]\w*", sub, e)
        if "nil" not in out and not re.search(r"[A-Za-z_]", out):
            return out
    return None


PRELUDE = r"""
local SEED, NATIVE_BUDGET = ...
-- no garbage collection during a run: Lua 5.3 reuses cached closures until a GC clears the cache, which would make
-- function identity (and so the callback list) depend on allocation timing
collectgarbage("stop")
local S = {trace = {}, ntrace = 0, calls_in_step = 0, hid = 0, callbacks = {}, cbid = {}}
__FK = S
local HANDLE_MT = {}
S.HANDLE_MT = HANDLE_MT
function S.newhandle(kind)
  S.hid = S.hid + 1
  return setmetatable({__kind = kind, __id = S.hid}, HANDLE_MT)
end
HANDLE_MT.__tostring = function(h) return h.__kind .. "#" .. h.__id end
function S.regfn(f)
  local id = S.cbid[f]
  if not id then
    S.callbacks[#S.callbacks + 1] = f
    id = #S.callbacks
    S.cbid[f] = id
  end
  return id
end
function S.fmt(v)
  local t = type(v)
  if t == "number" then
    if math.type(v) == "integer" then return tostring(v) end
    if v ~= v then return "nan" end
    return string.format("%.5g", v)
  elseif t == "string" then
    if #v > 160 then v = v:sub(1, 160) .. "..." end
    return string.format("%q", v)
  elseif t == "table" then
    if getmetatable(v) == HANDLE_MT then return tostring(v) end
    return "table"
  elseif t == "function" then
    return "fn" .. S.regfn(v)
  end
  return tostring(v)
end
function S.log(s)
  S.ntrace = S.ntrace + 1
  S.trace[S.ntrace] = s
end
-- deterministic pseudo random in [0, 2^31) from seed, trace position and name
function S.prng(name)
  local h = (SEED * 2654435761 + S.ntrace * 40503) % 2147483647
  for i = 1, #name, 3 do h = (h * 31 + name:byte(i)) % 2147483647 end
  return h
end
function S.stub(name, ret)
  return function(...)
    S.calls_in_step = S.calls_in_step + 1
    if S.calls_in_step > NATIVE_BUDGET then error("__BUDGET__", 0) end
    local n = select("#", ...)
    local parts = {}
    for i = 1, n do parts[i] = S.fmt((select(i, ...))) end
    S.log(name .. "(" .. table.concat(parts, ",") .. ")")
    if ret == "nothing" then return end
    local r = S.prng(name)
    if ret == "integer" then return r % 4 end
    if ret == "real" then return (r % 100) / 10.0 end
    if ret == "boolean" then return r % 2 == 0 end
    if ret == "string" then return "s" .. (r % 3) end
    if ret == "code" then return nil end
    return S.newhandle(ret)
  end
end
"""

RUNNER = r"""
local env_chunk = ...
local S = __FK
__FK = nil
local function step(label, f)
  S.calls_in_step = 0
  S.log("== " .. label)
  local ok, err = pcall(f)
  if not ok then
    err = tostring(err)
    if err == "__BUDGET__" then S.log("!! budget")
    else S.log("!! error " .. (err:gsub("^[^:]*:%d+: ", ""))) end
  end
end
step("chunk", env_chunk)
if type(config) == "function" then step("config", config) end
if type(main) == "function" then step("main", main) end
-- the game calls MarkGameStarted from a timer that InitBlizzard starts; the maps' init library hooks it
if type(MarkGameStarted) == "function" then step("MarkGameStarted", MarkGameStarted) end
local i, MAXCB = 1, 4000
while i <= #S.callbacks and i <= MAXCB do
  step("callback " .. i, S.callbacks[i])
  i = i + 1
end
return table.concat(S.trace, "\n"), #S.callbacks
"""


def build_env(L, funcs, consts, seed, budget):
    ex(L, PRELUDE, seed, budget)
    g = L.globals()
    lines = []
    for name, (params, ret) in funcs.items():
        lines.append("%s = S.stub(%s, %s)" % (name, json.dumps(name), json.dumps(ret)))
    for name, (t, expr, arr) in consts.items():
        if arr:
            lines.append("%s = {}" % name)
            continue
        v = jass_value(t, expr, consts)
        lines.append("%s = %s" % (name, v if v is not None else "S.newhandle(%s)" % json.dumps(t + ":" + name)))
    # Reforged Lua helpers the game provides besides the JASS API
    lines.append(r"""
FourCC = function(s) return string.unpack(">I4", s) end
__jarray = function(default) return setmetatable({}, {__index = function() return default end}) end
print = function(...) local p = {} for i = 1, select("#", ...) do p[i] = S.fmt((select(i, ...))) end S.log("print(" .. table.concat(p, ",") .. ")") end
S.clk = 0
os = {clock = function() S.clk = S.clk + 0.25; return S.clk end, time = function() return 1700000000 end,
      date = function() return "2026-01-01" end}
io = nil; dofile = nil; loadfile = nil; require = nil
collectgarbage = function() return 0 end
""")
    # one big chunk would exceed the Lua local/constant limits: execute in slices
    for i in range(0, len(lines), 400):
        ex(L, "local S = __FK\n" + "\n".join(lines[i:i + 400]))


def run_script(chunk_bytes, mode, funcs, consts, seed, budget):
    L = lua_runtime()
    build_env(L, funcs, consts, seed, budget)
    f = ex(L, "local b, mode = ...; local f, e = load(b, '=map', mode); if not f then error(e) end; return f",
                  chunk_bytes, mode)
    tr, ncb = ex(L, RUNNER, f)
    return tr if isinstance(tr, str) else tr.decode("utf-8", "replace"), ncb


def diff_traces(a, b, label):
    la, lb = a.split("\n"), b.split("\n")
    rep = {"seed": label, "trace_lines": len(la), "steps": sum(1 for x in la if x.startswith("== ")),
           "errors_in_original": sum(1 for x in la if x.startswith("!! error")), "equal": la == lb}
    if not rep["equal"]:
        for i, (x, y) in enumerate(zip(la, lb)):
            if x != y:
                step = next((la[j] for j in range(i, -1, -1) if la[j].startswith("== ")), "?")
                rep["first_difference"] = {"line": i, "step": step, "original": la[max(0, i - 3):i + 3],
                                           "decompiled": lb[max(0, i - 3):i + 3]}
                break
        else:
            rep["first_difference"] = {"line": min(len(la), len(lb)), "note": "one trace is longer",
                                       "original_len": len(la), "decompiled_len": len(lb)}
        rep["differing_steps"] = count_step_diffs(la, lb)
    return rep


def split_steps(lines):
    steps, cur = {}, None
    for x in lines:
        if x.startswith("== "):
            cur = x
            steps[cur] = []
        elif cur:
            steps[cur].append(x)
    return steps


def count_step_diffs(la, lb):
    sa, sb = split_steps(la), split_steps(lb)
    return sum(1 for k in set(sa) | set(sb) if sa.get(k) != sb.get(k))


# ----------------------------------------------------------------------------- commands

def check_map(luac_path, lua_path, api, seeds, budget, do_diff=True, fix=False):
    orig_raw = open(luac_path, "rb").read()
    src = open(lua_path, encoding="utf-8").read()
    t0 = time.time()
    fixes = None
    if fix:  # check what the build ships: unluac output after patch_paths.fix_decompiler
        from patch_paths import fix_decompiler
        src, fixes = fix_decompiler(src)
    orig = parse(orig_raw)
    stock = to_stock(orig_raw) if orig["header"]["integer"] != 8 else orig_raw
    mine_raw = compile_source(src)
    rep = {"structure": compare_structure(orig, parse(mine_raw)), "header": orig["header"]}
    if do_diff:
        funcs, consts = api
        rep["diff"] = []
        for s in range(1, seeds + 1):
            ta, ncb = run_script(stock, "b", funcs, consts, s, budget)
            tb, _ = run_script(src, "t", funcs, consts, s, budget)
            d = diff_traces(ta, tb, s)
            d["callbacks"] = ncb
            rep["diff"].append(d)
    if fixes is not None:
        rep["decompiler_fixes"] = fixes
    rep["seconds"] = round(time.time() - t0, 1)
    return rep


def summary(name, rep):
    st = rep["structure"]
    so = st["soft"]
    line = "%-20s structure: %d functions, %d checks, %d errors; instructions equal in %d/%d functions" % (
        name, st["functions_orig"], st["checks"], len(st["errors"]), so["instructions_equal"],
        so["instructions_equal"] + so["instructions_diff"])
    for d in rep.get("diff", []):
        line += " | seed %d: %d steps, %d trace lines, %s" % (
            d["seed"], d["steps"], d["trace_lines"], "EQUAL" if d["equal"] else
            "DIFF in %d steps" % d["differing_steps"])
    return line


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["structure", "diff", "all", "selftest"])
    ap.add_argument("a", nargs="?")
    ap.add_argument("b", nargs="?")
    ap.add_argument("--version", help="which version of the game (default: config.json)")
    ap.add_argument("--api", help="folder with common.j and Blizzard.j (default: that of the version)")
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--budget", type=int, default=20000, help="native calls per step")
    ap.add_argument("--maps", nargs="*")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 4) // 2))
    ap.add_argument("--report")
    ap.add_argument("--fix", action="store_true", help="apply patch_paths.fix_decompiler before checking")
    a = ap.parse_args()
    v = common.Version(a.version)
    if a.cmd == "all" and not a.a:
        a.a, a.b = os.path.join(v.dir, "luac"), os.path.join(v.dir, "lua")
    elif not a.a or (a.cmd in ("structure", "diff") and not a.b):
        raise SystemExit(__doc__)
    api = read_api(a.api or v.api) if a.cmd != "structure" else None
    reports = {}
    if a.cmd == "selftest":
        src = open(a.a, encoding="utf-8").read()
        raw = compile_source(src)
        st = compare_structure(parse(raw), parse(raw))
        conv = parse(to_stock_roundtrip(raw))
        print("parser/converter round trip:", "OK" if compare_structure(parse(raw), conv)["errors"] == [] else "FAIL")
        print("structure self compare: %d functions, %d checks, %d errors" % (
            st["functions_orig"], st["checks"], len(st["errors"])))
        funcs, consts = api
        for s in range(1, a.seeds + 1):
            ta, ncb = run_script(raw, "b", funcs, consts, s, a.budget)
            tb, _ = run_script(src, "t", funcs, consts, s, a.budget)
            d = diff_traces(ta, tb, s)
            print("seed %d: %d steps, %d callbacks, %d trace lines, errors in run %d, %s" % (
                s, d["steps"], ncb, d["trace_lines"], d["errors_in_original"], "EQUAL" if d["equal"] else "DIFF"))
        return
    if a.cmd in ("structure", "diff"):
        rep = check_map(a.a, a.b, api, a.seeds, a.budget, do_diff=a.cmd == "diff", fix=a.fix)
        reports[os.path.basename(a.b)] = rep
        print(summary(os.path.basename(a.b), rep))
    else:
        import concurrent.futures
        names = a.maps or sorted(os.path.splitext(f)[0] for f in (os.listdir(a.b) if os.path.isdir(a.b) else ()) if f.endswith(".lua"))
        with concurrent.futures.ProcessPoolExecutor(a.jobs) as pool:
            run = {m: pool.submit(check_map, os.path.join(a.a, m + ".luac"), os.path.join(a.b, m + ".lua"), api, a.seeds, a.budget, fix=a.fix)
                   for m in names if os.path.exists(os.path.join(a.a, m + ".luac"))}
            for m in names:
                if m not in run:
                    print("%-20s no original bytecode" % m)
                    continue
                reports[m] = rep = run[m].result()
                print(summary(m, rep), "(%ss)" % rep["seconds"], flush=True)
    for m, rep in reports.items():
        for e in rep["structure"]["errors"][:10]:
            print("  %s structure: %s" % (m, e))
        for d in sorted(rep["structure"]["instruction_diffs"], key=lambda d: d["similarity"])[:5]:
            print("  %s instructions differ: %s" % (m, json.dumps(d, ensure_ascii=False)[:400]))
        for d in rep.get("diff", []):
            if not d["equal"]:
                print("  %s seed %d first difference: %s" % (m, d["seed"], json.dumps(d["first_difference"],
                                                                                     ensure_ascii=False)[:600]))
    if a.report:
        json.dump(reports, open(a.report, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return a.cmd == "all" and any(rep["structure"]["errors"] for rep in reports.values())


def to_stock_roundtrip(stock):
    """Self-test helper: stock chunk -> Blizzard-like 4/4 chunk -> stock again (only for chunks whose numbers fit)."""
    ch = parse(stock)
    # write as 4/4 by patching the header widths and re-encoding constants
    out = bytearray(LUA_SIG + b"\x53\x00" + LUAC_DATA + bytes([4, 8, 4, 4, 4]))
    out += struct.pack("<i", 0x5678) + struct.pack("<f", 370.5) + bytes([ch["header"]["main_upvalues"]])

    def string(s):
        if s is None:
            out.append(0); return
        n = len(s) + 1
        if n < 0xFF:
            out.append(n)
        else:
            out.append(0xFF); out.extend(struct.pack("<Q", n))
        out.extend(s)

    def function(f, psource):
        string(None if f["source"] == psource else f["source"])
        out.extend(struct.pack("<ii", f["linedefined"], f["lastlinedefined"]))
        out.extend(bytes([f["numparams"], f["is_vararg"], f["maxstack"]]))
        out.extend(struct.pack("<i", len(f["code"])))
        for ins in f["code"]:
            out.extend(struct.pack("<I", ins))
        out.extend(struct.pack("<i", len(f["consts"])))
        for t, v in f["consts"]:
            if t == "nil":
                out.append(0)
            elif t == "bool":
                out.extend(bytes([1, int(v)]))
            elif t == "float":
                out.append(3); out.extend(struct.pack("<f", v))
            elif t == "int":
                out.append(0x13); out.extend(struct.pack("<i", i32(v)))
            else:
                out.append(4); string(v)
        out.extend(struct.pack("<i", len(f["upvalues"])))
        for x, y in f["upvalues"]:
            out.extend(bytes([x, y]))
        out.extend(struct.pack("<i", len(f["protos"])))
        for p in f["protos"]:
            function(p, f["source"])
        out.extend(struct.pack("<i", len(f["lineinfo"])))
        for li in f["lineinfo"]:
            out.extend(struct.pack("<i", li))
        out.extend(struct.pack("<i", len(f["locvars"])))
        for name, x, y in f["locvars"]:
            string(name); out.extend(struct.pack("<ii", x, y))
        out.extend(struct.pack("<i", len(f["upnames"])))
        for name in f["upnames"]:
            string(name)

    function(ch["main"], None)
    return to_stock(bytes(out))


if __name__ == "__main__":
    sys.exit(main())
