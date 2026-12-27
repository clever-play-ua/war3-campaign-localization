"""One Excel table with every spoken line of both campaigns, for casting and for the actors: the biggest role first.

    python tools/fk/voice_table.py                    # -> <work>/voiceover/FK_repliky_dlia_aktoriv.xlsx
    python tools/fk/voice_table.py --out FILE.xlsx

Sheet "Ролі": every role with the number of its lines, sorted from most to fewest, a place for the actor's name, and a link to the role's lines.
Sheet "Усі репліки": the lines, role after role in the same order, inside a role in the order of the game; the filter of the column
"Роль" leaves one actor's lines. A role that speaks in both campaigns (Garek, Landen, ...) is one role. Lines with the same words of one role are
one row. For one role alone, as a page to read from: voice_script.py. The recordings come back through voice_import.py, named as in "Файл".
"""
import argparse, collections, os, subprocess

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

import common, patch_go, patch_texts, voice_script, voice_takes
from voice_plan import lines_of, voices

CAMPS = (("prologue", "Пролог"), ("main", "Основна"))
WOMEN = {"anya", "sylvanas", "whitemane", "banshees", "rangers", "citizen_f", "alicia"}
# roles of several small characters: the speaker is named in every line
GROUPS = {"ras", "dark", "cult", "soldier", "dwarf", "citizen_m", "citizen_f", "monsters", "lords", "scarlet", "silver", "people", "banshees", "rangers"}
ROLE = {"cult": "Культ Проклятих", "dark": "Темні сили: Артас та інші", "ras": "Рас Морозний Шепіт і Арадж", "soldier": "Солдати Лордерону", "ilastar": "Іластар Піснесвіт"}
SPEAKER = {"Ras Frostwhisper": "Рас Морозний Шепіт", "Lorthiras": "Лортірас", "Grimthane": "Ґрімтейн", "Peasant": "Селянин", "Militia": "Ополченець",
           "Mortar Team": "Мінометний загін", "Sorceress": "Чаклунка", "Garek": "Ґарек"}
# where the map names somebody else than the one who speaks, or nobody
LINE = {"HRE01-M015-060-TERENAS": "Король Теренас", "HRE04-T470-CIVILIANF": "Містянка", "HRE04-T270-CIVILIANF": "Містянка",
        "HRE04-T290-CIVILIANF": "Містянка", "HRE01-T490-NECROMANCER": "Некромант", "HRE02-T130-PRISONERM": "Полонений стрілець"}
HEAD, BAND = PatternFill("solid", fgColor="2F2A3D"), PatternFill("solid", fgColor="F3F0F8")
FILL_IN = PatternFill("solid", fgColor="FFF7CC")
THIN = Border(bottom=Side(style="thin", color="D9D4E3"))


def font(**k):
    return Font(name="Arial", size=k.pop("size", 10), **k)


def speakers():
    """{English name: Ukrainian name} from the texts of the maps"""
    out, version = {}, common.Version()
    for c in common.CAMPAIGNS.values():
        corrections = patch_texts.corrections(c)
        for m in c["maps"]:
            files = version.files(m)
            en, uk = common.wts_strings(files), patch_texts.translation(m, files, corrections)[0]
            for k, t in uk.items():
                if k in en and len(en[k]) < 40:
                    out.setdefault(en[k].strip(), t.strip())
    out.update(SPEAKER)
    return out


def place(camp, m):
    """Act and place of a map in Ukrainian"""
    for act, (names, own) in patch_go.ZONES.items():
        if m in own:
            return "%s. %s" % (camp["menu"]["UndeadRE0%d" % act][0], names[own[m]])
    return ". ".join(camp["menu"][m])


def collect():
    """[(role key, name, [row])], the role with most lines first"""
    names, roles, title = speakers(), collections.OrderedDict(), {}
    for key, label in CAMPS:
        camp = common.campaign(key)
        V, who = voices(camp), {ln["id"]: ln for ln in lines_of(camp)}
        for role, rows in voice_script.rows_of(camp, voice_takes.load(camp), False).items():
            title[role] = ROLE.get(role, V[role]["role"])
            for r in rows:
                en = (who[r["id"]].get("speaker") or "").strip()
                r["who"] = LINE.get(r["id"]) or (names.get(en, title[role]) if role in GROUPS else title[role])
                r["campaign"], r["place"] = label, place(camp, r["map"])
                roles.setdefault(role, []).append(r)
    return sorted(((k, title[k], x) for k, x in roles.items()), key=lambda r: (-len(r[2]), -sum(len(x["text"]) for x in r[2])))


def header(ws, row, titles, widths):
    for i, (t, w) in enumerate(zip(titles, widths), 1):
        c = ws.cell(row, i, t)
        c.font, c.fill, c.alignment = font(bold=True, color="FFFFFF"), HEAD, Alignment(wrap_text=True, vertical="center", horizontal="left")
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.row_dimensions[row].height = 32


def height(*cells):
    """Row height for texts wrapped in columns of a width: [(text, width)]"""
    return max(15, 13.5 * max(-(-len(t) * 1.08 // w) for t, w in cells) + 3)


def calculate(path):
    """Lets Excel work out the sums and store them: without that a phone shows empty cells. False if there is no Excel."""
    ps = ("$x = New-Object -ComObject Excel.Application; try { $x.DisplayAlerts = $false; $b = $x.Workbooks.Open($env:FK_TABLE); "
          "$x.CalculateFull(); $b.Save(); $b.Close($false) } finally { $x.Quit() }")
    try:
        return subprocess.run(["powershell", "-NoProfile", "-Command", "$ErrorActionPreference='Stop'; " + ps], capture_output=True, timeout=120,
                              env=dict(os.environ, FK_TABLE=os.path.abspath(path))).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=common.work("voiceover", "FK_repliky_dlia_aktoriv.xlsx"))
    a = ap.parse_args()
    roles = collect()
    wb = Workbook()
    ws, wl = wb.active, wb.create_sheet("Усі репліки")
    ws.title = "Ролі"
    # ---- the lines
    cols = ["№", "Роль", "Персонаж", "Репліка", "Емоція", "Перед цим звучить", "Кампанія", "Місце в грі", "Англійською", "Довжина, с", "Файл", "Звучить ще, разів"]
    wide = [6, 20, 20, 62, 15, 44, 11, 26, 50, 10, 30, 10]
    header(wl, 1, cols, wide)
    n, first = 1, {}
    for i, (key, name, rows) in enumerate(roles):
        first[key] = n + 1
        for r in rows:
            n += 1
            for c, v in enumerate([n - 1, name, r["who"], r["text"], r["emotion"], r["before"], r["campaign"], r["place"], r["en"],
                                   round(r["sec"], 1) if r["sec"] else None, r["id"] + ".wav", len(r["also"]) or None], 1):
                x = wl.cell(n, c, v)
                x.font, x.border = font(size=11, bold=True) if c == 4 else font(color="6B6478" if c in (6, 9, 11) else "000000"), THIN
                x.alignment = Alignment(wrap_text=True, vertical="top", horizontal="center" if c in (1, 10, 12) else "left")
                if i % 2 == 0:
                    x.fill = BAND
            wl.cell(n, 10).number_format = "0.0"
            wl.row_dimensions[n].height = height((r["text"], 54), (r["before"], 44), (r["en"], 50), (r["place"], 26))
    wl.freeze_panes, wl.auto_filter.ref = "E2", "A1:%s%d" % (get_column_letter(len(cols)), n)
    # ---- the roles
    ws["A1"], ws["A1"].font = "Forsaken Kingdom українською: репліки для акторів", font(size=14, bold=True)
    notes = ["Ролі йдуть від найбільшої до найменшої. Натисніть на назву ролі, щоб перейти до її реплік, або оберіть роль у фільтрі на аркуші «Усі репліки».",
             "Запис: WAV, 44,1 або 48 кГц, моно, без музики, ефектів та обробки; пів секунди тиші на початку й у кінці. Ефекти голосу додаються потім.",
             "Кожна репліка – окремий файл з назвою зі стовпця «Файл». Ще один дубль: та сама назва з «_t2» у кінці. "
             "«Довжина» – час англійського запису: це орієнтир, а не межа.",
             "Однакові репліки однієї ролі записані одним рядком. Жовтий стовпець «Актор» – для ваших позначок."]
    for i, t in enumerate(notes, 2):
        ws.cell(i, 1, t).font = font(color="4A4458")
        ws.merge_cells(start_row=i, start_column=1, end_row=i, end_column=9)
        ws.cell(i, 1).alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[i].height = 16 if len(t) < 150 else 28
    top = len(notes) + 3
    header(ws, top, ["№", "Роль", "Голос", "Реплік", "з них у пролозі", "з них в основній", "Знаків тексту", "Хвилин в оригіналі", "Хто говорить (реплік)", "Актор"],
           [6, 34, 12, 10, 11, 12, 11, 13, 64, 24])
    L, end = "'Усі репліки'!", n
    rng = lambda c: "%s$%s$2:$%s$%d" % (L, c, c, end)
    for i, (key, name, rows) in enumerate(roles, 1):
        r = top + i
        who = collections.Counter(x["who"] for x in rows).most_common()
        same = 'SUMPRODUCT((%s=B%d)*LEN(%s))' % (rng("B"), r, rng("D"))
        for c, v in enumerate([i, name, "жіночий" if key in WOMEN else "чоловічий", "=COUNTIF(%s,B%d)" % (rng("B"), r),
                               '=COUNTIFS(%s,B%d,%s,"Пролог")' % (rng("B"), r, rng("G")), '=COUNTIFS(%s,B%d,%s,"Основна")' % (rng("B"), r, rng("G")),
                               "=" + same, "=SUMIF(%s,B%d,%s)/60" % (rng("B"), r, rng("J")),
                               ", ".join("%s (%d)" % w for w in who) if len(who) > 1 else "", None], 1):
            x = ws.cell(r, c, v)
            x.font, x.border = font(), THIN
            x.alignment = Alignment(wrap_text=True, vertical="top", horizontal="center" if c == 1 or 3 < c < 9 else "left")
        ws.cell(r, 2).hyperlink = "#%sB%d" % (L, first[key])
        ws.cell(r, 2).font = font(bold=True, color="3B2F8F", underline="single")
        ws.cell(r, 4).font = font(bold=True)
        ws.cell(r, 7).number_format, ws.cell(r, 8).number_format, ws.cell(r, 10).fill = "#,##0", "0.0", FILL_IN
        ws.row_dimensions[r].height = height((ws.cell(r, 9).value, 58), (name, 30))
    r = top + len(roles) + 1
    ws.cell(r, 2, "Разом")
    for c in range(4, 9):
        k = get_column_letter(c)
        ws.cell(r, c, "=SUM(%s%d:%s%d)" % (k, top + 1, k, r - 1)).number_format = "#,##0" if c < 8 else "0.0"
    for c in range(1, 11):
        ws.cell(r, c).font, ws.cell(r, c).border = font(bold=True), Border(top=Side(style="medium", color="2F2A3D"))
        ws.cell(r, c).alignment = Alignment(horizontal="left" if c == 2 else "center")
    ws.freeze_panes = ws.cell(top + 1, 3)
    for s, across in ((ws, 1), (wl, 1)):
        s.page_setup.orientation, s.page_setup.paperSize, s.page_setup.fitToWidth, s.page_setup.fitToHeight = "landscape", 9, across, 0
        s.sheet_properties.pageSetUpPr.fitToPage = True
        s.print_title_rows = "%d:%d" % ((top, top) if s is ws else (1, 1))
    wb.save(a.out)
    done = calculate(a.out)
    for key, name, rows in roles:
        print("%4d  %s" % (len(rows), name))
    print("%d roles, %d lines -> %s" % (len(roles), n - 1, a.out))
    if not done:
        print("no Excel here: the sums appear when the file is opened in Excel or Google Sheets, a preview on a phone may show them empty")


if __name__ == "__main__":
    main()
