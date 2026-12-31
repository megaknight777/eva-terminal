#!/usr/bin/env python3
"""Eva: личный ассистент в терминале. Всё хранится на этом компьютере.
Установка:  python3 eva.py install      Запуск:  eva      Удаление:  eva uninstall"""
import base64, contextlib, datetime as dt, difflib, email.utils, fcntl, getpass, html, io, ipaddress, json, os, random, re, shutil, subprocess, sys, textwrap, threading, time, unicodedata, urllib.error, urllib.request, zlib
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
try: import readline
except ImportError: readline = None

HOME = os.path.expanduser('~')
DATA = os.path.join(os.environ.get('XDG_DATA_HOME', HOME + '/.local/share'), 'eva')
CONF = os.path.join(os.environ.get('XDG_CONFIG_HOME', HOME + '/.config'), 'eva')
CFG, FILE, TGF, SENT = CONF + '/config.json', DATA + '/data.json', CONF + '/telegram.json', DATA + '/sent.json'
OLLAMA = os.environ.get('EVA_OLLAMA', 'http://127.0.0.1:11434')
TGAPI = os.environ.get('EVA_TG', 'https://api.telegram.org')
MODEL = 'qwen3.5:4b'
now, today = dt.datetime.now, dt.date.today

# ---------- вид ----------
TTY = sys.stdout.isatty() and 'NO_COLOR' not in os.environ or 'EVA_COLOR' in os.environ
def rgb(c, s, bold=False):
    if not TTY: return s
    return f"\033[{'1;' if bold else ''}38;2;{c[0]};{c[1]};{c[2]}m{s}\033[0m"
SUN, INK, DIM, CORAL, SEA = (255, 184, 77), (255, 241, 226), (176, 150, 144), (255, 138, 102), (111, 211, 201)
sun = lambda s, b=False: rgb(SUN, s, b)
dim = lambda s: rgb(DIM, s)
ink = lambda s, b=False: rgb(INK, s, b)
coral = lambda s: rgb(CORAL, s)
sea = lambda s: rgb(SEA, s)
width = lambda: min(88, max(40, shutil.get_terminal_size((88, 30)).columns - 1))
def clean(s):  # чужой текст не должен управлять терминалом
    s = re.sub(r'\x1b(?:\[[0-9;?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)?|.)', '', str(s))
    return ''.join(c for c in s if c in '\n\t' or unicodedata.category(c)[0] != 'C').replace('\t', ' ')
def wrap(s, pad='  ', color=ink):
    for p in clean(s).split('\n'):
        for l in textwrap.wrap(p, width() - len(pad)) or ['']: print(pad + color(l))
def head(s): print('\n' + sun(s, True))
def bar(p, n=30):
    k = round(max(0, min(1, p)) * n)
    return sun('━' * k) + dim('─' * (n - k))
def half(px, w, h):  # пиксели половинками блоков
    out = []
    for y in range(0, h - 1, 2):
        l = ''
        for x in range(w):
            a, b = px[y * w + x], px[(y + 1) * w + x]
            l += f'\033[38;2;{a[0]};{a[1]};{a[2]};48;2;{b[0]};{b[1]};{b[2]}m▀'
        out.append(l + '\033[0m')
    return out
mix = lambda a, b, t: tuple(round(a[i] + (b[i] - a[i]) * max(0, min(1, t))) for i in range(3))
def pl(n, a, b, c):
    x, y = n % 100, n % 10
    return f"{n} {c if 10 < x < 20 else a if y == 1 else b if 1 < y < 5 else c}"
money = lambda n: f'{round(n):,}'.replace(',', ' ') + (' ' + C['currency'] if C['currency'] else '')

# ---------- данные ----------
# Всё, что стоит менять под себя, лежит в ~/.config/eva/config.json. Мастер: /настройка
C0 = dict(assistant='Ева', about='', currency='', workout_days=[0, 2, 4], help_lines='112 или местная служба экстренной помощи', watch=[],
          feeds={'айти': ['https://www.opennet.ru/opennews/opennews_all_utf.rss', 'https://habr.com/ru/rss/news/'], 'ии': ['https://habr.com/ru/rss/hubs/artificial_intelligence/articles/'], 'железо': ['https://habr.com/ru/rss/hubs/cpu/articles/']})
C = dict(C0)
def fresh():
    return dict(v=1, tasks=[], goals=[], goal=0, body={}, days={}, cfg=dict(model=MODEL, voice=False, screen=False))
D = {}
@contextlib.contextmanager
def lock():
    os.makedirs(DATA, exist_ok=True)
    with open(DATA + '/lock', 'w') as f:
        fcntl.flock(f, fcntl.LOCK_EX); yield
def write(path, obj, mode=0o600):
    os.makedirs(os.path.dirname(path), exist_ok=True); tmp = path + f'.{os.getpid()}'
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode), 'w', encoding='utf-8') as f: json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
def read(path, default):
    try:
        with open(path, encoding='utf-8') as f: return json.load(f)
    except FileNotFoundError: return default
    except (json.JSONDecodeError, UnicodeDecodeError):
        bad = path + '.broken-' + now().strftime('%Y%m%d-%H%M%S'); os.replace(path, bad)
        print(coral(f'Файл данных повреждён, отложила его сюда: {bad}')); return default
def load():
    global D
    C.clear(); C.update({**C0, **read(CFG, {})})
    D = read(FILE, None)
    if D is None: D = fresh(); write(FILE, D)
    return D
def edit(fn):  # всегда поверх свежих данных: пишут и окно, и напоминания
    global D
    with lock():
        cur = load(); write(DATA + '/undo.json', (read(DATA + '/undo.json', []) + [cur])[-15:])
        r = fn(cur); write(FILE, cur)
    return r
key = lambda d=None: (d or today()).isoformat()
def daylog(d): return d['days'].setdefault(key(), dict(mood=[], focus=0))

def due(t):
    if not t['date']: return None
    h, m = map(int, (t['time'] or '23:59').split(':'))
    return dt.datetime.combine(dt.date.fromisoformat(t['date']), dt.time(h, m))
def opened(): return sorted((t for t in D['tasks'] if not t['done']), key=lambda t: (due(t) or dt.datetime.max, t['created']))
WD = ['пн', 'вт', 'ср', 'чт', 'пт', 'сб', 'вс']
MON = ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня', 'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря']
def when(t):
    if not t['date']: return 'без срока'
    d = dt.date.fromisoformat(t['date']); n = (d - today()).days
    s = {0: 'сегодня', 1: 'завтра', 2: 'послезавтра', -1: 'вчера'}.get(n) or f'{WD[d.weekday()]}, {d.day} {MON[d.month - 1]}'
    return s + (f" в {t['time']}" if t['time'] else '') + (' ↻' if t.get('rep') else '')
def left(td):
    m = max(0, int(td.total_seconds() // 60)); d, h, i = m // 1440, m % 1440 // 60, m % 60
    if d: return pl(d, 'день', 'дня', 'дней') + (f' {h} ч' if h else '')
    return (f'{h} ч ' if h else '') + f'{i} мин'
late = lambda: now().hour >= 22 or now().hour < 6

# ---------- понимание дат ----------
DAYW = {'понедельник': 0, 'вторник': 1, 'сред': 2, 'четверг': 3, 'пятниц': 4, 'суббот': 5, 'воскресен': 6}
DW = r'(?:понедельник\w*|вторник\w*|сред[уаеыо]\w*|четверг\w*|пятниц\w*|суббот\w*|воскресен\w*|пн|вт|ср|чт|пт|сб|вс)'
def dnum(w):
    w = w.lower()
    return WD.index(w) if w in WD else next(v for k, v in DAYW.items() if w.startswith(k))
def parse(text):
    """'сдать лабу завтра в 10' -> (что, дата, время, повтор)"""
    s, date, tm, rep = ' ' + text.strip() + ' ', None, '', []
    def take(rx):
        nonlocal s
        m = re.search(rx, s, re.I)
        if m: s = s[:m.start()] + ' ' + s[m.end():]
        return m
    n = now()
    if take(r'(?<!\w)(?:каждый день|ежедневно)(?!\w)'): rep = list(range(7))
    elif take(r'(?<!\w)(?:по будням|каждый будний день)(?!\w)'): rep = list(range(5))
    elif take(r'(?<!\w)по выходным(?!\w)'): rep = [5, 6]
    else:
        m = take(rf'(?<!\w)(?:кажд\w+|по)\s+({DW}(?:\s*(?:,|и|\s)\s*{DW})*)(?!\w)')
        if m: rep = sorted({dnum(w) for w in re.findall(DW, m[1], re.I)})
    if m := take(r'(?<![\d.])(\d{4})-(\d\d)-(\d\d)(?!\d)'): date = mkdate(int(m[3]), int(m[2]), int(m[1]))
    elif m := take(rf'(?<!\w)(?:до |к |на )?(\d{{1,2}})\s+({"|".join(MON)})(?:\s+(\d{{4}}))?(?!\w)'): date = mkdate(int(m[1]), MON.index(m[2].lower()) + 1, int(m[3]) if m[3] else None)
    elif m := take(r'(?<![\d.:/])(?:(?<=\s)до |(?<=\s)к |(?<=\s)на )?(\d{1,2})\.(0[1-9]|1[0-2])(?:\.(\d{4}))?(?![\d./:])'): date = mkdate(int(m[1]), int(m[2]), int(m[3]) if m[3] else None)
    elif take(r'(?<!\w)(?:до |к |на )?послезавтра(?!\w)'): date = today() + dt.timedelta(2)
    elif take(r'(?<!\w)(?:до |к |на )?завтра(?!\w)'): date = today() + dt.timedelta(1)
    elif take(r'(?<!\w)(?:до |к |на )?сегодня(?!\w)'): date = today()
    elif m := take(r'(?<!\w)через\s+(?:(\d+)\s+)?(минут\w*|час\w*|дн\w+|день|недел\w+|месяц\w*)(?!\w)'):
        k, u = int(m[1] or 1), m[2].lower()
        if u[0] in 'мч' and not u.startswith('мес'):
            x = n + (dt.timedelta(minutes=k) if u[0] == 'м' else dt.timedelta(hours=k)); date, tm = x.date(), x.strftime('%H:%M')
        else: date = today() + dt.timedelta(k * (7 if u.startswith('нед') else 30 if u.startswith('мес') else 1))
    if not tm:
        if m := take(r'(?<![\d.])(?:(?<=\s)(?:в|во|к|до|на) )?([01]?\d|2[0-3]):([0-5]\d)(?!\d)'): tm = f'{int(m[1]):02}:{m[2]}'
        elif m := take(r'(?<!\w)(?:в|к|до)\s+(\d{1,2})(?:\s*(?:час\w*|ч))?(?:\s+(утра|дня|вечера|ночи))?(?=\s*(?:$|[,.;!]|\s(?!\w*\d)))'):
            h = int(m[1])
            if h > 23: s = s[:0] + ' ' + text + ' '
            else:
                if m[2] in ('дня', 'вечера') and h < 12: h += 12
                if m[2] == 'ночи' and h == 12: h = 0
                tm = f'{h:02}:00'
    past = lambda: tm and dt.time(*map(int, tm.split(':'))) <= n.time()
    if not date and not rep and (m := take(rf'(?<!\w)(?:в|во|к|до|на)\s+(?:следующ\w+\s+)?({DW})(?!\w)')):
        k = (dnum(m[1]) - today().weekday()) % 7
        date = today() + dt.timedelta(k or (0 if tm and not past() else 7))
    if rep and not date: date = nextrep(rep, today() - dt.timedelta(0 if past() else 1))
    if tm and not date: date = today() + dt.timedelta(1 if past() else 0)
    return re.sub(r'\s+([,.;!?])', r'\1', re.sub(r'\s{2,}', ' ', s)).strip(' ,;-'), key(date) if date else '', tm, rep
def mkdate(d, m, y=None):
    try: x = dt.date(y or today().year, m, d)
    except ValueError: raise Oops('Такой даты в календаре нет.')
    return x if y or x >= today() else dt.date(x.year + 1, m, min(d, 28) if m == 2 else d)
def nextrep(rep, after): return next(after + dt.timedelta(i) for i in range(1, 9) if (after + dt.timedelta(i)).weekday() in rep)
def cash(s):
    m = re.search(r'(\d[\d\s]*(?:[.,]\d+)?)\s*(млн|м|тыс|к|k)?', s, re.I)
    if not m: return 0
    return round(float(re.sub(r'\s', '', m[1]).replace(',', '.')) * {'млн': 1e6, 'м': 1e6, 'тыс': 1e3, 'к': 1e3, 'k': 1e3}.get((m[2] or '').lower(), 1))

# ---------- главный экран ----------
def progress():
    a = b = 0
    for t in D['tasks']:
        dn = t['done'] and str(t.get('doneAt', '')).startswith(key())
        if t['done'] and not dn or not t['done'] and t['date'] and due(t) > now() + dt.timedelta(7): continue
        n = 1 + len(t['steps']); b += n; a += n if t['done'] else sum(s[1] for s in t['steps'])
    return a / b if b else 0
def hero(lines):
    w, h = width(), 20
    if not TTY: print('\n'.join(l for l, _ in lines)); return
    p, sx, hz = progress(), int(w * .76), 13; sy = 12.5 - p * 6.5; px = []
    for y in range(h):
        for x in range(w):
            c = mix((92, 24, 54), (214, 82, 58), y / 8) if y < 8 else mix((214, 82, 58), (255, 206, 128), (y - 8) / 5)
            d = ((x - sx) / 1.0) ** 2 + ((y - sy) * 1.0) ** 2
            if y < hz: c = (255, 240, 176) if d < 22 else mix((255, 214, 130), c, (d - 22) / 130)
            else:
                c = mix((108, 190, 182), (24, 84, 98), (y - hz) / 6)
                if abs(x - sx) < 6 - (y - hz) and y % 2: c = (255, 226, 160)
            if y >= h - 2 - (x > w * .5) - (x > w * .85): c = (74, 22, 44)
            c = mix(c, (52, 14, 38), max(0, .72 - x / w * 1.25)); px.append(c)
    def dot(x, y, c=(48, 14, 32)):
        if 0 <= x < w and 0 <= y < h: px[y * w + x] = c
    for bx, k in ((int(w * .88), 1), (int(w * .98), -1)):   # пальмы и гамак
        for y in range(7, 18): dot(bx + k * (17 - y) // 6, y)
        tx = bx + k * 10 // 6
        for i in range(1, 6):
            for sgn in (-1, 1): dot(tx + sgn * i, 6 + (i * i) // 9, (150, 38, 60)); dot(tx + sgn * i, 5 + i // 3, (190, 52, 62))
    out = half(px, w, h); y0 = 2
    for i, (s, b) in enumerate(lines[:6]):
        s = s[:int(w * .66)]; row = ''; yy = (y0 + i) * 2
        for j, ch in enumerate(s):
            bg = mix(px[yy * w + j + 2], (40, 12, 30), .35); f = SUN if b == 2 else INK
            row += f"\033[{'1' if b else '22'};38;2;{f[0]};{f[1]};{f[2]};48;2;{bg[0]};{bg[1]};{bg[2]}m{ch}"
        cells = out[y0 + i].split('▀'); out[y0 + i] = '▀'.join(cells[:2]) + '▀' + row + '\033[22m' + '▀'.join(cells[2 + len(s):])
    print('\n'.join(out))
def coach():
    o = opened()
    if today().month == 12 and today().day == 31 and now().hour >= 18: return 'Год закрываем. С наступающим! Отдых сегодня тоже в плане.'
    if today().month == 1 and today().day == 1: return 'С Новым годом. Первый маленький шаг сделаем спокойно.'
    if not o: return 'Список чистый. Отдыхай по-настоящему.'
    t = o[0]; d = due(t); l = sum(not s[1] for s in t['steps'])
    if d and d < now(): return 'Есть просроченное. Закрой или перенеси: /вечер'
    if late(): return 'Поздно. Запиши, с чего начать утром, и ложись.'
    if d and d - now() < dt.timedelta(hours=1): return 'Меньше часа. Только самое нужное.'
    if not d: return 'У первого дела нет срока. Назначь: /срок 1 завтра'
    return f"Первый шаг, 25 минут: /фокус" if l else 'Одно дело за раз. Начни с первого.'
def hello():
    h = now().hour; return 'Доброй ночи' if h < 5 else 'Доброе утро' if h < 12 else 'Добрый день' if h < 18 else 'Добрый вечер'
def goalline():
    if not D['goals']: return '  ' + dim('Пока нет. Поставь: /цель новая Ноутбук')
    g = D['goals'][D['goal']]
    if g['target']:
        p = min(1, g['saved'] / g['target'])
        return f"  {ink(clean(g['n']), True)}  {bar(p)}  {sun(f'{p * 100:.1f}%'.replace('.', ','))}\n  " + dim(f"собрано {money(g['saved'])} из {money(g['target'])}")
    return f"  {ink(clean(g['n']), True)}  {dim('цены пока нет: /цель цена 500 тыс')}" + (dim(f". Собрано {money(g['saved'])}") if g['saved'] else '')
def row(i, t, full=False):
    d = due(t); hot = d and d - now() < dt.timedelta(1); w = when(t); l = sum(not s[1] for s in t['steps'])
    extra = '' if not d or d.date() > today() + dt.timedelta(2) else (', осталось ' + left(d - now()) if d > now() else ', срок прошёл')
    if t['time'] == '' and d and d > now(): extra = ''
    print(f"  {sun(str(i).rjust(2))}  {ink(clean(t['t']), True)}\n      " + (coral if hot else dim)(w + extra) + (dim(f" · {pl(l, 'шаг', 'шага', 'шагов')}") if l and not full else ''))
    if full:
        for n, s in enumerate(t['steps'], 1): print('      ' + (dim(f'✓ {i}.{n} {clean(s[0])}') if s[1] else sea(f'○ {i}.{n} ') + ink(clean(s[0]))))
PLAN = lambda d=None: (d or today()).weekday() in C['workout_days']
def home(a=''):
    o = opened(); t = next((x for x in o if due(x) and due(x) > now()), None)
    hero([(f"{hello()}. {C['assistant']} на связи.", 1), (f"{WD[today().weekday()]}, {today().day} {MON[today().month - 1]}, {now():%H:%M}", 0), ('', 0),
          (('Ближайшее через ' + left(due(t) - now())) if t else 'Дедлайнов нет', 2), (coach(), 0)])
    head('Цель'); print(goalline())
    head('Планы и дедлайны')
    for i, x in enumerate(o[:5], 1): row(i, x, i == 1)
    if not o: print('  ' + dim('Пусто. Напиши: добавь сдать лабу в пятницу в 18:00'))
    if len(o) > 5: print('  ' + dim(f'и ещё {len(o) - 5}: /план все'))
    if PLAN() and key() not in D['body']: print('\n  ' + sea('Сегодня тренировка: ') + ink(wk()['n']) + dim('  /тренировка'))
    print('\n  ' + dim('Пиши как есть или набери / и Tab. Все команды: /помощь'))

# ---------- планы ----------
def pick(a, d=None):
    m = re.match(r'\s*(\d+)(?:\.(\d+))?\s*(.*)', a, re.S)
    if not m: raise Oops('Нужен номер из /план, например: 1')
    o = opened(); i = int(m[1])
    if not 1 <= i <= len(o): raise Oops(f'Дела номер {i} нет. Посмотри /план')
    return o[i - 1], int(m[2]) if m[2] else None, m[3].strip()
class Oops(Exception): pass
find = lambda d, id: next(t for t in d['tasks'] if t['id'] == id)
def plan(a=''):
    a = a.lower().strip(); o = opened()
    f = (lambda t: t['date'] and t['date'] <= key()) if a.startswith('сег') else (lambda t: True) if a.startswith('вс') else (lambda t: not t['date'] or t['date'] <= key(today() + dt.timedelta(7)))
    if a.startswith('гот'):
        head('Сделано'); L = sorted((t for t in D['tasks'] if t['done']), key=lambda t: str(t.get('doneAt')), reverse=True)[:15]
        for t in L: print('  ' + sea('✓ ') + ink(clean(t['t'])) + dim('  ' + str(t.get('doneAt', ''))[:10]))
        if not L: print('  ' + dim('Пока ничего.'))
        return
    head('Сегодня' if a.startswith('сег') else 'Все дела' if a.startswith('вс') else 'Ближайшая неделя'); k = 0
    for i, t in enumerate(o, 1):
        if f(t): row(i, t, True); k += 1
    if not k: print('  ' + dim('Пусто.'))
def add(a):
    a = re.sub(r'^(?:мне|пожалуйста|что|о том,? что)\s+', '', a.strip(), flags=re.I)
    if not a: raise Oops('Что добавить? Например: добавь сдать лабу в пятницу в 18:00')
    title, date, tm, rep = parse(a)
    t = dict(id=os.urandom(4).hex(), t=(title or a)[:200], date=date, time=tm, rep=rep, steps=[], done=False, created=int(time.time()))
    edit(lambda d: d['tasks'].append(t)); i = [x['id'] for x in opened()].index(t['id']) + 1
    print('  ' + sea('Записала. ') + ink(clean(t['t'])) + dim(f' · {when(t)} · номер {i}'))
    if rep: print('  ' + dim('Повтор: ' + ', '.join(WD[x] for x in rep)))
    if not date: print('  ' + dim(f'Срока нет. Назначить: /срок {i} завтра в 18:00'))
def done(a):
    t, st, _ = pick(a)
    if st:
        if not 1 <= st <= len(t['steps']): raise Oops('Такого шага нет.')
        def f(d): s = find(d, t['id'])['steps'][st - 1]; s[1] = not s[1]
        edit(f); t = find(D, t['id']); l = sum(not s[1] for s in t['steps'])
        print('  ' + sea('✓ ' if t['steps'][st - 1][1] else '○ ') + ink(clean(t['steps'][st - 1][0])) + dim(f". Осталось {pl(l, 'шаг', 'шага', 'шагов')}" if l else '. Все шаги закрыты, отметь само дело.')); return
    def f(d):
        x = find(d, t['id'])
        if x.get('rep'):
            log = dict(x, id=os.urandom(4).hex(), rep=[], done=True, doneAt=now().isoformat(timespec='minutes')); d['tasks'].append(log)
            x['date'] = key(nextrep(x['rep'], max(today(), dt.date.fromisoformat(x['date'])))); x['steps'] = [[s[0], False] for s in x['steps']]
        else: x['done'] = True; x['doneAt'] = now().isoformat(timespec='minutes')
        old = [y for y in d['tasks'] if y['done']]
        if len(old) > 300: drop = {y['id'] for y in sorted(old, key=lambda y: str(y.get('doneAt')))[:len(old) - 300]}; d['tasks'] = [y for y in d['tasks'] if y['id'] not in drop]
    edit(f); o = opened()
    print('  ' + sea('✓ Закрыто: ') + ink(clean(t['t'])) + (dim('. Следующий раз: ' + when(find(D, t['id']))) if t.get('rep') else ''))
    print('  ' + dim(f"Выдохни. Дальше: {clean(o[0]['t'])}" if o else 'Список чистый. Это твоя работа.')); say('Закрыто. Так держать.')
def redate(a):
    t, _, r = pick(a); _, date, tm, rep = parse(r)
    if not date and not re.match(r'(нет|убрать|без)', r): raise Oops('Не поняла срок. Например: /срок 1 завтра в 18:00')
    edit(lambda d: find(d, t['id']).update(date=date, time=tm, rep=rep)); print('  ' + sea('Срок: ') + ink(clean(t['t'])) + dim(' · ' + when(find(D, t['id']))))
def rename(a):
    t, _, r = pick(a)
    if not r: raise Oops('Например: /назови 1 Сдать лабу по VLAN')
    edit(lambda d: find(d, t['id']).update(t=r[:200])); print('  ' + sea('Теперь: ') + ink(clean(r)))
def rm(a):
    t, st, _ = pick(a)
    if st:
        if not 1 <= st <= len(t['steps']): raise Oops('Такого шага нет.')
        edit(lambda d: find(d, t['id'])['steps'].pop(st - 1))
    else: edit(lambda d: d.update(tasks=[x for x in d['tasks'] if x['id'] != t['id']]))
    print('  ' + sea('Удалила: ') + ink(clean(t['steps'][st - 1][0] if st else t['t'])) + dim('. Вернуть: /отмена'))
def undo(a=''):
    with lock():
        U = read(DATA + '/undo.json', [])
        if not U: raise Oops('Отменять нечего.')
        write(FILE, U.pop()); write(DATA + '/undo.json', U)
    load(); print('  ' + sea('Вернула как было.'))
def steps(a):
    t, _, r = pick(a)
    if r: new = [x.strip() for x in re.split(r'[;\n]', r) if x.strip()]
    else:
        txt = ai([dict(role='user', content=f"Разбей задачу на 3-5 коротких конкретных шагов по 15-30 минут. По-русски, каждый до 60 знаков. Не выдумывай требований. Задача: {t['t']}. Уже есть: {'; '.join(s[0] for s in t['steps']) or 'ничего'}.")],
                 fmt=dict(type='object', properties=dict(steps=dict(type='array', items=dict(type='string'), minItems=2, maxItems=5)), required=['steps']), show=False)
        try: new = [clean(x)[:120] for x in json.loads(txt)['steps'] if str(x).strip()]
        except (ValueError, KeyError, TypeError): raise Oops('Модель ответила невнятно. Попробуй ещё раз или впиши сама: /шаги 1 первый; второй')
    edit(lambda d: find(d, t['id'])['steps'].extend([x, False] for x in new[:12])); print(); row(opened().index(find(D, t['id'])) + 1, find(D, t['id']), True); print('  ' + dim('Лишний шаг: /удали 1.2. Всё назад: /отмена'))
def nowdo(a=''):
    o = opened()
    if not o: print('  ' + ink('Дел нет. Если хочется пользы: /тренировка или /тест')); return
    t = o[0]; s = next((x for x in t['steps'] if not x[1]), None); i = t['steps'].index(s) + 1 if s else 0
    head('Прямо сейчас'); print('  ' + ink(clean(s[0] if s else t['t']), True)); print('  ' + dim((clean(t['t']) + ' · ' if s else '') + when(t)))
    print('\n  ' + dim(f"Начать: /фокус    Закрыть: /готово 1{'.' + str(i) if i else ''}" + ('' if s or t['steps'] else '    Разбить: /шаги 1')))
def focus(a=''):
    m = re.search(r'\d+', a); n = max(1, min(180, int(m[0]) if m else 25)); end = time.time() + n * 60; o = opened()
    print('  ' + sun(f'Фокус {n} минут. ', True) + ink(clean(o[0]['t']) if o else 'Одна задача, телефон экраном вниз.') + dim('  Ctrl+C остановит'))
    try:
        while (r := end - time.time()) > 0:
            print(f"\r  {bar(1 - r / n / 60)}  {sun(f'{int(r) // 60:02}:{int(r) % 60:02}', True)} ", end='', flush=True); time.sleep(min(1, r))
    except KeyboardInterrupt: print('\n  ' + dim('Остановили. Не страшно, вернёшься позже.')); return
    edit(lambda d: daylog(d).update(focus=daylog(d)['focus'] + 1)); print('\a\n  ' + sea('Готово. ') + ink(f"Сегодня {pl(D['days'][key()]['focus'], 'сессия', 'сессии', 'сессий')}. Вода, плечи, пять минут без экрана.")); say('Сессия закрыта. Отдохни пять минут.')
def morning(a=''):
    home(); head('Коротко о мире')
    try: news('', 1)
    except Oops as e: print('  ' + dim(str(e)))
def evening(a=''):
    L = [t for t in opened() if t['date'] and t['date'] <= key()]; dn = [t for t in D['tasks'] if t['done'] and str(t.get('doneAt', '')).startswith(key())]
    head('Итог дня'); print('  ' + ink(f"Закрыто: {len(dn)}. Сессий фокуса: {D['days'].get(key(), {}).get('focus', 0)}." + (' Тренировка была.' if key() in D['body'] else '')))
    for t in L:
        print('\n  ' + ink(clean(t['t']), True) + dim(' · ' + when(t))); r = ask('готово / завтра / оставить', 'о').lower()
        if r[:1] == 'г': done(str(opened().index(find(D, t['id'])) + 1))
        elif r[:1] == 'з': edit(lambda d: find(d, t['id']).update(date=key(today() + dt.timedelta(1)))); print('  ' + sea('Перенесла на завтра.'))
    print('\n  ' + ink('Что ещё сделать завтра? Пустая строка закончит.'))
    while r := ask('завтра', ''): add(r if parse(r)[1] else r + ' завтра')
    T = [t for t in opened() if t['date'] == key(today() + dt.timedelta(1))]
    print('\n  ' + (sea('Утром начни с этого: ') + ink(clean(T[0]['t'])) if T else ink('Завтра свободно.'))); print('  ' + dim('День закрыт. Остальное подождёт.'))
def ask(q, default):
    try: return input('  ' + (dim(q + ': '))).strip() or default
    except (EOFError, KeyboardInterrupt): print(); return default

# ---------- цель, мотивация, тело ----------
def photo(g):
    if not g.get('img') or not TTY or width() < 73: return
    r = zlib.decompress(base64.b85decode(g['img'])); w, h = r[0], r[1]; px = [tuple(r[2 + i * 3:5 + i * 3]) for i in range(w * h)]
    print('\n'.join('  ' + l for l in half(px, w, h)))
def pixels(path):
    try: from PIL import Image, ImageOps
    except ImportError: raise Oops('Для фото нужен Pillow: sudo apt install python3-pil')
    try: im = ImageOps.fit(ImageOps.exif_transpose(Image.open(os.path.expanduser(path.strip('"\'')))).convert('RGB'), (72, 36))
    except (OSError, ValueError): raise Oops('Не открыла картинку. Например: /цель фото ~/Pictures/car.jpg')
    return base64.b85encode(zlib.compress(bytes([72, 36]) + im.tobytes(), 9)).decode()
def goal(a=''):
    a = a.strip(); i = D['goal']; G = D['goals']
    m = re.match(r'(\w+)\s*(.*)', a); w, r = (m[1].lower(), m[2]) if m else ('', '')
    if w.startswith('нов'):
        if not r: raise Oops('Например: /цель новая Ноутбук')
        edit(lambda d: (d['goals'].append(dict(n=r[:60], img='', target=0, saved=0, month=0)), d.update(goal=len(d['goals']) - 1)))
    elif not G: print(goalline()); return
    elif re.match(r'[+\-−]\s*\d', a):
        v = cash(a[1:]) * (1 if a[0] == '+' else -1); edit(lambda d: d['goals'][i].update(saved=max(0, d['goals'][i]['saved'] + v)))
        print('  ' + sea(('Отложено ' if v > 0 else 'Снято ') + money(abs(v))) + dim('. Ошибка? /отмена')); print(goalline()); return
    elif w.startswith('цен'): v = cash(r); edit(lambda d: d['goals'][i].update(target=v)); print(goalline()); return
    elif w.startswith('мес'): v = cash(r); edit(lambda d: d['goals'][i].update(month=v))
    elif w == 'фото': v = pixels(r); edit(lambda d: d['goals'][i].update(img=v))
    elif w.startswith('удал'): edit(lambda d: (d['goals'].pop(i), d.update(goal=0))); print('  ' + sea('Цель удалена.') + dim(' Вернуть: /отмена')); return
    elif a.isdigit():
        if not 1 <= int(a) <= len(G): raise Oops('Такой цели нет.')
        edit(lambda d: d.update(goal=int(a) - 1))
    elif a: raise Oops('Можно так: /цель 2, /цель цена 500 тыс, /цель +50к, /цель месяц 100к, /цель фото ~/car.jpg, /цель новая Ноутбук')
    g = D['goals'][D['goal']]; print(); photo(g); print(); print(goalline())
    if g['target'] and g['month'] and g['saved'] < g['target']: print('  ' + ink(f"По {money(g['month'])} в месяц: ещё {pl(-(-(g['target'] - g['saved']) // g['month']), 'месяц', 'месяца', 'месяцев')}."))
    print('\n  ' + '   '.join((sun if k == D['goal'] else dim)(f"{k + 1} {clean(x['n'])}") for k, x in enumerate(D['goals']))); print('  ' + dim('Выбрать: /цель 1    Отложить: /цель +50к    Картинка: /цель фото ~/car.jpg'))
WK = [dict(n='Тяга и жим', e=[('Подтягивания прямым хватом', '5 подходов, 1-2 повтора в запасе'), ('Отжимания', '4 по 8-15'), ('Подтягивания обратным хватом', '3 подхода'), ('Подъём коленей в висе', '3 по 10')]),
      dict(n='Ноги и корпус', e=[('Приседания', '4 по 15-20'), ('Выпады', '3 по 10 на ногу'), ('Подъём на носки', '3 по 20'), ('Планка', '3 по 40 секунд')]),
      dict(n='Всё тело по кругу', e=[('Подтягивания', 'половина максимума'), ('Отжимания', '10-15'), ('Приседания с паузой', '15'), ('Вис на турнике', '20-30 секунд')])]
wk = lambda: WK[(len(D['body']) - (key() in D['body'])) % 3]
def dragon(p):
    if not DRAGON: return
    r = zlib.decompress(base64.b85decode(DRAGON)); w, h = r[0], r[1]; bit = lambda x, y: r[2 + (y * w + x) // 8] >> ((y * w + x) % 8) & 1; H = h // 4
    for cy in range(H):
        l = ''.join(chr(0x2800 + sum(bit(cx * 2 + dx, cy * 4 + dy) << b for dx, dy, b in ((0, 0, 0), (0, 1, 1), (0, 2, 2), (1, 0, 3), (1, 1, 4), (1, 2, 5), (0, 3, 6), (1, 3, 7)))) for cx in range(w // 2)).rstrip('\u2800')
        print('  ' + (rgb((255, 150, 90), l) if cy >= H - round(p * H) else rgb((92, 70, 78), l)))
def body(a=''):
    if a.lower().startswith(('гот', 'сдел', 'есть', 'был')):
        if key() in D['body']: print('  ' + ink('Уже отмечена. Отдыхай.')); return
        n = wk()['n']; edit(lambda d: d['body'].update({key(): n})); k = len(D['body']); dragon(min(1, k / 36)); print('\n  ' + sea('Засчитано. ') + ink(f'Дракон: {k} из 36.' if k < 36 else 'Дракон готов. 36 тренировок позади.')); say('Тренировка засчитана.'); return
    k = len(D['body']); head('На сегодня сделано' if key() in D['body'] else 'Сегодня тренировка' if PLAN() else 'Сегодня отдых. Следующая:'); print('  ' + ink(wk()['n'], True) + dim('  около 30 минут, сначала разминка 5 минут'))
    for x, y in wk()['e']: print('  ' + ink(x.ljust(32)) + sun(y))
    print('  ' + dim('Боль в суставе это стоп. Мороз или гололёд: дома, вместо турника тяга рюкзака к поясу.')); print(); dragon(min(1, k / 36)); print('  ' + dim(f'Дракон: {k} из 36. Отметить: /тренировка готово'))
TIPS = dict(отвлекаюсь=['Наушники, одна задача, 25 минут: /фокус', 'Смени место: другая комната, библиотека, кафе.'],
    устал=['Сначала вода и еда, потом решай, есть ли силы.', 'Сделай самое маленькое: открой файл и напиши одну строку. Не пойдёт, отдыхай без вины.'],
    тревожно=['Вдох на четыре счёта, выдох на шесть. Пять раз. Потом один маленький шаг: /сейчас', 'Выпиши всё, что крутится, прямо сюда. Разделим на «сегодня» и «подождёт».'],
    злюсь=['Пятнадцать минут на улице. Разговор и ответы подождут.', 'Направь это в одну сессию: /фокус'],
    нормально=['Отлично. Пока голова ясная, бери самое сложное: /сейчас', 'Отдых такой же пункт плана: добавь прогулка в субботу'])
def mood(a=''):
    k = next((x for x in TIPS if a.strip() and x[:3] == a.lower().strip()[:3]), 'устал' if 'сил' in a.lower() else None)
    if not k: print('  ' + ink('Как ты сейчас?') + '  ' + '  '.join(sun('/как ' + x) for x in TIPS)); return
    edit(lambda d: daylog(d)['mood'].append(k)); t = random.choice(TIPS[k]); wrap(t); say(t)
def motiv(a=''):
    g = D['goals'][D['goal']] if D['goals'] else None; L = []; dn = sum(t['done'] and str(t.get('doneAt', '')) >= key(today() - dt.timedelta(7)) for t in D['tasks'])
    if dn: L.append(f"За неделю закрыто: {pl(dn, 'дело', 'дела', 'дел')}. Это уже не планы, это факты.")
    if D['body']: L.append(f"{pl(len(D['body']), 'тренировка', 'тренировки', 'тренировок')} за спиной.")
    if g and g['target'] > g['saved']: L.append(f"До цели «{clean(g['n'])}» осталось {money(g['target'] - g['saved'])}. Каждая отложенная сумма её приближает.")
    L += ['Не нужно хотеть. Нужно открыть файл и поставить 25 минут.', 'Маленький шаг сегодня лучше большого плана на завтра.']
    t = random.choice(L); wrap(t); say(t)

# ---------- новости ----------
LINKS, CACHE = [], {}
def get(url, data=None, timeout=10, cap=4_000_000, headers=None):
    q = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None, headers={'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) eva-terminal', 'Content-Type': 'application/json', **(headers or {})})
    with urllib.request.urlopen(q, timeout=timeout) as r: return r.read(cap)
def feed(url):
    if url in CACHE and time.time() - CACHE[url][0] < 900: return CACHE[url][1]
    raw = get(url)
    if b'<!ENTITY' in raw[:5000]: raise ValueError('странный файл')
    raw = re.sub(rb'[\x00-\x08\x0b\x0c\x0e-\x1f]', b'', raw); L = []
    for e in ET.fromstring(raw).iter('item'):
        g = lambda k: (e.findtext(k) or '').strip()
        try: at = email.utils.parsedate_to_datetime(g('pubDate')); at = at if at.tzinfo else at.replace(tzinfo=dt.timezone.utc)
        except (ValueError, TypeError): at = dt.datetime.fromtimestamp(0, dt.timezone.utc)
        L.append((at, clean(html.unescape(g('title'))).replace('\n', ' '), g('link'), re.sub(r'\s+', ' ', clean(html.unescape(re.sub(r'<[^>]+>', ' ', html.unescape(g('description')))))).strip()))
    CACHE[url] = (time.time(), L); return L
def news(a='', per=2):
    a = a.lower().strip(); F = C['feeds']; names = list(F) + (['слежу'] if C['watch'] else [])
    T = next((n for n in names if a and n.lower().startswith(a[:3])), None)
    if not F: raise Oops('Лент пока нет. Добавь их в ' + CFG)
    if a and not T: raise Oops('Темы: ' + ', '.join(names))
    want = {T: F[T]} if T in F else F; urls = [u for v in want.values() for u in v]; res = {}
    def one(u):
        try: res[u] = feed(u)
        except Exception as e: res[u] = e
    with ThreadPoolExecutor(8) as ex: list(ex.map(one, urls))
    if all(isinstance(v, Exception) for v in res.values()): raise Oops('Новости не открылись. Проверь интернет.')
    LINKS.clear(); ok = lambda L: [x for u in L if not isinstance(res[u], Exception) for x in res[u]]
    groups = {'слежу': [x for x in ok(urls) if any(w.lower() in (x[1] + x[3]).lower() for w in C['watch'])]} if T == 'слежу' else {k: ok(v) for k, v in want.items()}
    for k, L in groups.items():
        L = sorted(L, key=lambda x: x[0], reverse=True)[:per if not T else 8]; print('\n  ' + sun(k.upper() if len(k) < 4 else k.capitalize(), True))
        if not L: print('  ' + dim('Свежего нет.' if k == 'слежу' else 'Источник сейчас не ответил.'))
        for at, t, u, desc in L:
            LINKS.append(u); print(f'  {sea(str(len(LINKS)).rjust(2))}  ' + '\n      '.join(ink(z) for z in textwrap.wrap(t, width() - 8)))
            if T and desc and desc != t: print('      ' + '\n      '.join(dim(z) for z in textwrap.wrap(desc, width() - 8)[:2]))
    print('\n  ' + dim('Открыть: /открой 1    Одна тема: /новости ' + names[0]))
def openl(a):
    m = re.search(r'\d+', a)
    if not m or not 1 <= int(m[0]) <= len(LINKS): raise Oops('Сначала /новости, потом номер: /открой 1')
    u = LINKS[int(m[0]) - 1]
    if not re.match(r'https?://', u): raise Oops('У этой новости нет ссылки.')
    print('  ' + sea(clean(u)))
    if shutil.which('xdg-open') and (os.environ.get('WAYLAND_DISPLAY') or os.environ.get('DISPLAY')): subprocess.Popen(['xdg-open', u], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
# ---------- сети: точный счёт без ИИ ----------
def subnet(a):
    p = a.replace(',', ' ').split()
    try: i = ipaddress.ip_interface(p[0]); n = i.network; k = int(p[1]) if len(p) > 1 else 0
    except (ValueError, IndexError): raise Oops('Например: /сеть 192.168.1.0/24 4  или  /сеть 10.0.5.130/26')
    if n.version != 4: raise Oops('Пока считаю только IPv4.')
    def show(x):
        h = x.num_addresses - 2 if x.prefixlen < 31 else x.num_addresses
        print('  ' + sun(str(x), True) + dim(f'  маска {x.netmask}  хостов {h}')); print('      ' + ink(f'{x[1] if x.prefixlen < 31 else x[0]} … {x[-2] if x.prefixlen < 31 else x[-1]}') + dim(f'  broadcast {x.broadcast_address}' if x.prefixlen < 31 else ''))
    if k < 2: show(n); return
    b = (k - 1).bit_length()
    if n.prefixlen + b > 30: raise Oops('Столько подсетей сюда не поместится.')
    print('  ' + ink(f'Занимаем {pl(b, "бит", "бита", "бит")} у хостов: 2^{b} = {pl(2 ** b, "подсеть", "подсети", "подсетей")}, новая маска /{n.prefixlen + b}'))
    for j, x in enumerate(n.subnets(prefixlen_diff=b)):
        if j == 16: print('  ' + dim('и так далее')); break
        show(x)
VLAN = [('Какой порт несёт кадры нескольких VLAN: access или trunk?', 'trunk', 'Trunk помечает кадры тегом, access принадлежит одному VLAN.'), ('Какой стандарт IEEE описывает теги VLAN?', '802.1q', 'IEEE 802.1Q.'), ('Сколько байт добавляет тег 802.1Q к кадру?', '4', 'Четыре байта.'), ('Сколько бит занимает номер VLAN в теге?', '12', '12 бит, номера от 1 до 4094.'), ('Устройство какого уровня OSI нужно для связи между VLAN? Номер уровня.', '3', 'Третий: маршрутизатор или L3-коммутатор.')]
def quiz(a=''):
    m = re.search(r'\d+', a); n = min(20, int(m[0]) if m else 5); ok = 0; print('  ' + ink(f'{pl(n, "вопрос", "вопроса", "вопросов")}. Пустой ответ пропустит, Ctrl+C закончит.'))
    for q in range(n):
        p = random.randint(17, 30); x = ipaddress.ip_interface(f'{random.choice(["10." + str(random.randint(0, 255)), "172.16", "192.168"])}.{random.randint(0, 255)}.{random.randint(1, 254)}/{p}'); N = x.network; h = 2 ** (32 - p) - 2; w = random.randint(5, 900)
        need = 32 - (w + 1).bit_length()
        Q, A, E = random.choice([(f'Сколько хостов в /{p}?', str(h), f'2^{32 - p} - 2 = {h}'), (f'Адрес сети для {x}?', str(N.network_address), f'Маска {N.netmask}, сеть {N}'), (f'Broadcast для {x}?', str(N.broadcast_address), f'Сеть {N}, последний адрес'), (f'Маска для /{p} в точечном виде?', str(N.netmask), 'единичных бит подряд: ' + str(p)), (f'Нужно {w} хостов. Самый маленький подходящий префикс?', str(need), f'/{need} даёт {2 ** (32 - need) - 2} хостов'), random.choice(VLAN)])
        try: r = input(f'\n  {sun(str(q + 1))}  {ink(Q)}\n  {sea("ответ: ")}').strip().lower().lstrip('/').replace('ieee', '').strip()
        except (KeyboardInterrupt, EOFError): print(); break
        if r == A: ok += 1; print('  ' + sea('Верно. ') + dim(E))
        else: print('  ' + coral(f'Правильно: {A}. ') + dim(E))
    print('\n  ' + ink(f'Верно {ok}.', True))

# ---------- ИИ ----------
CHAT, CARE = [], [False]
BASE = """Ты Ева, помощница в терминале. Пиши по-русски, на «ты», о себе в женском роде. Пол собеседника неизвестен: избегай форм вроде «сделал» и «готов».
Отвечай только на то, что спросили, 1-4 коротких предложения, без разметки и эмодзи. Тон спокойный, тёплый, по делу.
По учёбе объясняй точно и просто. Не уверена, так и скажи. Не выдумывай фактов, новостей и дел.
Если человеку плохо: сначала назови его чувство, не дави планами и не ставь диагнозов.
Записывать и закрывать дела ты не умеешь, для этого есть команды: «добавь ...» и «готово 1»."""
def system():
    s = BASE.replace('Ева', C['assistant'], 1)
    if CARE[0]: s += '\nВ этом разговоре человек говорил о мыслях о смерти или самоповреждении. Без шуток и тренерского тона. Мягко спрашивай, в безопасности ли он, предлагай обратиться за помощью: ' + C['help_lines'] + ', и не оставаться одному. Никаких способов не упоминай.'
    return s
def facts(a):  # справка только по теме вопроса, чтобы маленькая модель не путалась
    a = a.lower(); L = []; g = D['goals'][D['goal']] if D['goals'] else None; has = lambda rx: re.search(r'(?<!\w)(?:' + rx + ')', a)
    if has(r'план|дел[аоу]?(?!\w)|дедлайн|срок|успе|сегодня|завтра|недел|задач|чем заняться|с чего начать|что делать'):
        L.append(f'Сейчас {WD[today().weekday()]}, {today().day} {MON[today().month - 1]}, {now():%H:%M}.')
        L.append('Список дел: ' + ('; '.join(f"{i}) {t['t']}, {when(t)}" for i, t in enumerate(opened()[:6], 1)) or 'пуст') + '.')
    if g and has(r'цел[ьи]|коплю|накоп|деньг|денег|' + re.escape(g['n'].lower().split()[0])):
        L.append(f"Копит на {g['n']}: собрано {money(g['saved'])}" + (f" из {money(g['target'])}" if g['target'] else ', цена не задана') + '.')
    if has(r'трен|турник|подтяг|мышц|спорт'): L.append(f"Тренировок отмечено: {len(D['body'])}.")
    if C['about'] and has(r'я(?!\w)|мне|меня|мой|моя|устал|тяжело|груст|тревож|злюсь|плохо|скучно|отдохн|сосредоточ'): L.append('Человек рассказал о себе: ' + clean(C['about'])[:600])
    return ' '.join(L)
HI = ('привет', 'приветик', 'здравствуй', 'здравствуйте', 'салам', 'хай', 'ку', 'здарова', 'йо', 'hello', 'hi')
def small(a):  # на короткие слова отвечаем сразу, без модели
    w = re.sub(r'[^\w\s]', '', a.lower()).split()
    if w and w[-1] in ('ева', C['assistant'].lower()): w = w[:-1]
    if len(w) == 1 and (w[0] in HI or len(w[0]) > 4 and difflib.get_close_matches(w[0], HI[:4], 1, .8)) or w[:1] == ['добрый'] and len(w) == 2 or w == ['доброе', 'утро']:
        o = opened(); return random.choice(['Привет! Рада тебя видеть.', f'{hello()}! Я тут.', 'Привет! Как ты?']) + (f" Ближайшее: {o[0]['t']}, {when(o[0])}." if o and o[0]['date'] else ' Горящих дел нет.')
    if w in (['как', 'дела'], ['как', 'ты'], ['как', 'жизнь'], ['как', 'твои', 'дела']): return 'У меня всё ровно. А ты как? Можешь просто выговориться, я слушаю.'
    if w and w[0] in ('спасибо', 'спс', 'благодарю') and len(w) < 3: return 'Всегда рада. Я рядом.'
    if w in (['спокойной', 'ночи'], ['доброй', 'ночи']): return 'Спокойной ночи. Всё остальное подождёт до утра.'
def memfree():
    try: return int(re.search(r'MemAvailable:\s+(\d+)', open('/proc/meminfo').read())[1]) / 1048576
    except (OSError, TypeError): return 99
def loaded(m):
    try: return any(x.get('name', '').startswith(m) for x in json.loads(get(OLLAMA + '/api/ps', timeout=2))['models'])
    except Exception: return False
class Flow:  # печать по словам с переносом
    def __init__(s): s.col = 0; s.buf = ''; print('  ', end='')
    def put(s, t):
        s.buf += clean(t).replace('**', '').replace('`', '')
        while m := re.match(r'(\s*\S+)(?=\s)|(\n+)', s.buf): s.word(m[0]); s.buf = s.buf[m.end():]
    def word(s, w):
        for part in re.split(r'(\n+)', w):
            if '\n' in part: print('\n' * min(2, len(part)) + '  ', end=''); s.col = 0; continue
            if not part: continue
            x = part.strip()
            if s.col + len(part) > width() - 3: print('\n  ', end=''); s.col = 0
            y = part if s.col else x; print(ink(y), end='', flush=True); s.col += len(y)
    def end(s): s.word(s.buf); s.buf = ''; print()
def ai(msgs, fmt=None, show=True):
    m = D['cfg']['model']
    if not loaded(m) and (f := memfree()) < 4.5: print('  ' + dim(f'Свободно {f:.1f} ГБ памяти. Если отвечаю долго, закрой лишние вкладки.'))
    q = dict(model=m, messages=msgs, stream=True, think=False, keep_alive='15m', options=dict(num_ctx=4096, temperature=.2 if fmt else .5, num_predict=400))
    if fmt: q['format'] = fmt
    stop, out, fl = threading.Event(), '', None
    def spin():
        i = 0
        while not stop.wait(.12):
            if TTY: print('\r  ' + sun('⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏'[i % 10]) + dim(' думаю '), end='', flush=True)
            i += 1
    th = threading.Thread(target=spin, daemon=True); th.start()
    def quiet():
        if not stop.is_set(): stop.set(); th.join(); print('\r' + ' ' * 14 + '\r' if TTY else '', end='')
    try:
        r = urllib.request.Request(OLLAMA + '/api/chat', data=json.dumps(q).encode(), headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(r, timeout=600) as f:
            for l in f:
                j = json.loads(l)
                if j.get('error'): raise Oops('Модель: ' + clean(j['error']))
                c = j.get('message', {}).get('content', '')
                if c:
                    if show and not fl: c = c.lstrip(); quiet(); fl = Flow()
                    out += c
                    if show: fl.put(c)
                if j.get('done') and j.get('eval_duration'): SPEED[0] = j.get('eval_count', 0) / (j['eval_duration'] / 1e9)
    except urllib.error.HTTPError as e:
        quiet(); t = e.read(500).decode('utf-8', 'replace')
        raise Oops(f'Модели {m} ещё нет. В другом окне: ollama pull {m}' if e.code == 404 else f'Ollama ответила ошибкой {e.code}: {clean(t)[:160]}')
    except KeyboardInterrupt:
        quiet(); print('\n  ' + dim('Остановила.'))
        if not show: raise Oops('Отменено.')
        return out
    except (urllib.error.URLError, OSError):
        quiet(); raise Oops('ИИ не отвечает: Ollama не запущена. Проверь: systemctl status ollama. Всё остальное работает и без неё.' if shutil.which('ollama') else 'Для разговоров нужна Ollama. Поставь: curl -fsSL https://ollama.com/install.sh | sh   потом: ollama pull ' + m + '. Планы, цели и новости работают и без неё.')
    finally: quiet()
    if fl: fl.end()
    if not out.strip(): raise Oops('Пустой ответ. Попробуй ещё раз.')
    return out
SPEED = [0]
CRIS = re.compile(r'суицид|самоуб|покончить с собой|убить себя|не хочу жить|жить не хочу|хочу умереть|хочу сдохнуть|лучше бы меня не было|причинить себе|режу себя|порезать себя|нет смысла жить|уйти из жизни', re.I)
def talk(a):
    if CRIS.search(a):
        CARE[0] = True; CHAT.append(dict(role='user', content=a[:3000])); r = 'Мне важно то, что ты сейчас пишешь. Спрошу прямо: есть ли у тебя мысли о самоубийстве прямо сейчас? В безопасности ли ты?\nЯ программа на ноутбуке и могу ошибаться, а тебе сейчас нужен живой человек. Обратись, пожалуйста: ' + C['help_lines'] + '. Если есть опасность для жизни, звони прямо сейчас.\nПобудь рядом с кем-то, кому доверяешь, даже если просто молча. Если хочешь, помогу написать этому человеку: «Мне очень плохо, побудь со мной».'
        wrap(r); CHAT.append(dict(role='assistant', content=r)); return
    if not CARE[0] and (q := small(a)): wrap(q); say(q); return
    CHAT.append(dict(role='user', content=a[:3000])); del CHAT[:-7]
    f = facts(a); msgs = CHAT[:-1] + [dict(role='user', content=(f'Справка о человеке, используй только если нужно для ответа: {f}\n\nСообщение: ' if f else '') + a[:3000])]
    try: r = ai([dict(role='system', content=system())] + msgs)
    except Oops: CHAT.pop(); raise
    if r: CHAT.append(dict(role='assistant', content=r))
    else: CHAT.pop()
    if CARE[0]: print('  ' + dim('Живая помощь: ' + C['help_lines'] + '.'))
    say(r)
def model(a=''):
    if a.strip(): edit(lambda d: d['cfg'].update(model=a.strip())); print('  ' + sea('Модель: ') + ink(clean(a.strip()))); return
    print('  ' + ink('Сейчас: ' + D['cfg']['model']) + (dim(f'  последняя скорость {SPEED[0]:.1f} токена в секунду') if SPEED[0] else ''))
    try: L = [x['name'] for x in json.loads(get(OLLAMA + '/api/tags', timeout=3))['models']]; print('  ' + dim('Скачаны: ' + (', '.join(map(clean, L)) or 'ни одной')))
    except Exception: print('  ' + dim('Ollama не запущена.'))
    print('  ' + dim('Сменить: /модель gemma4:e2b'))
def say(t):
    if D.get('cfg', {}).get('voice') and shutil.which('spd-say'):
        try: subprocess.Popen(['spd-say', '-l', 'ru', '-t', 'female1', '--', clean(t)[:900]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError: pass
def voice(a=''):
    v = not D['cfg']['voice'] if not a else a.lower().startswith('вкл')
    if v and not shutil.which('spd-say'): raise Oops('Нужен синтезатор: sudo apt install speech-dispatcher espeak-ng')
    if not v and shutil.which('spd-say'): subprocess.run(['spd-say', '-S'], stderr=subprocess.DEVNULL)
    edit(lambda d: d['cfg'].update(voice=v)); print('  ' + sea('Голос включён.' if v else 'Голос выключен.')); say('Я на связи.')

# ---------- напоминания ----------
UNIT = HOME + '/.config/systemd/user/eva'
def timer(on):
    if not shutil.which('systemctl'): raise Oops('Нет systemd, напоминания в фоне не включить.')
    exe = os.path.join(HOME, '.local/bin/eva')
    if on:
        if not os.path.exists(exe): raise Oops('Сначала установи: python3 eva.py install')
        os.makedirs(os.path.dirname(UNIT), exist_ok=True)
        with open(UNIT + '.service', 'w') as f: f.write(f'[Unit]\nDescription=Eva reminders\n[Service]\nType=oneshot\nExecStart=%h/.local/bin/eva remind\n')
        with open(UNIT + '.timer', 'w') as f: f.write('[Unit]\nDescription=Eva reminders every minute\n[Timer]\nOnCalendar=minutely\nAccuracySec=10s\n[Install]\nWantedBy=timers.target\n')
        subprocess.run(['systemctl', '--user', 'daemon-reload'], check=False)
    r = subprocess.run(['systemctl', '--user', 'enable' if on else 'disable', '--now', 'eva.timer'], capture_output=True, text=True)
    if on and r.returncode: raise Oops('systemd не принял таймер: ' + clean(r.stderr)[:200])
def remindcmd(a=''):
    a = a.lower().strip()
    if a.startswith('экран'): edit(lambda d: d['cfg'].update(screen=True)); timer(True); print('  ' + sea('Напоминания на экране включены.')); return
    if a.startswith('выкл'): edit(lambda d: d['cfg'].update(screen=False)); timer(False); print('  ' + sea('Напоминания выключены.')); return
    on = subprocess.run(['systemctl', '--user', 'is-active', 'eva.timer'], capture_output=True, text=True).stdout.strip() == 'active' if shutil.which('systemctl') else False
    print('  ' + ink('Напоминания: ' + ('работают' if on else 'выключены')) + dim(f"  Telegram: {'да' if os.path.exists(TGF) else 'нет'}, экран: {'да' if D['cfg']['screen'] else 'нет'}")); print('  ' + dim('/телеграм подключит бота    /напоминания экран    /напоминания выкл'))
def tg(method, tok, **kw):
    try: r = json.loads(get(f'{TGAPI}/bot{tok}/{method}', kw, timeout=15))
    except urllib.error.HTTPError as e: raise Oops('Telegram не принял ключ.' if e.code in (401, 404) else f'Telegram ответил ошибкой {e.code}.')
    except (urllib.error.URLError, OSError, ValueError): raise Oops('Telegram не отвечает. Проверь интернет.')
    return r['result']
def telegram(a=''):
    if a.lower().startswith('выкл'):
        if os.path.exists(TGF): os.remove(TGF)
        if not D['cfg']['screen']: timer(False)
        print('  ' + sea('Telegram отключён, ключ с диска удалён.')); return
    wrap('1. В Telegram открой @BotFather, отправь /newbot и придумай имя.\n2. Он пришлёт ключ. Вставь его сюда. На экране ключ не появится, это нормально.\nКлюч хранится только на этом ноутбуке. Никому его не показывай.')
    try: tok = getpass.getpass('  Ключ: ').strip()
    except (EOFError, KeyboardInterrupt): print(); return
    if not re.fullmatch(r'\d+:[\w-]{30,}', tok): raise Oops('Это не похоже на ключ бота. Попробуй /телеграм ещё раз.')
    b = tg('getMe', tok); code = str(random.SystemRandom().randint(1000, 9999)); print('  ' + ink(f"Теперь открой @{clean(b['username'])} и отправь ему число ") + sun(code, True) + dim('  жду две минуты')); end, off = time.time() + 120, 0
    while time.time() < end:
        for u in tg('getUpdates', tok, offset=off, timeout=5):
            off = u['update_id'] + 1; m = u.get('message') or {}
            if m.get('text', '').strip() == code and m['chat']['type'] == 'private':
                write(TGF, dict(token=tok, chat=m['chat']['id'], off=off)); tg('sendMessage', tok, chat_id=m['chat']['id'], text='Я на связи. Пиши мне дела обычными словами: «сдать лабу в пятницу в 18:00». Ещё понимаю: план, сейчас, готово 1, цель, тренировка готово. Отвечаю в течение минуты, пока ноутбук включён.')
                timer(True); print('  ' + sea('Подключено. Напоминания пойдут в Telegram.')); return
        time.sleep(1)
    raise Oops('Число не пришло. Попробуй /телеграм ещё раз.')
def capture(f, *a):
    global TTY
    old, TTY, b = TTY, False, io.StringIO()
    try:
        with contextlib.redirect_stdout(b): f(*a)
    except Oops as e: b.write(str(e))
    finally: TTY = old
    return re.sub(r'\n{3,}', '\n\n', textwrap.dedent(b.getvalue())).strip()[:3900]
PHONE = ('plan', 'add', 'done', 'nowdo', 'goal', 'body', 'news', 'redate', 'mood', 'motiv')
def phone(text):
    w, _, r = text.strip().lstrip('/').partition(' '); f = CMD.get(w.lower())
    if f and f.__name__ in PHONE: return capture(f, r)
    if CRIS.search(text): return 'Мне важно то, что ты пишешь. Я программа, а тебе сейчас нужен живой человек. Есть ли у тебя мысли о самоубийстве? Обратись, пожалуйста: ' + C['help_lines'] + '. И напиши тому, кому доверяешь.'
    if w.lower() in ('start', 'помощь', 'help', 'привет'): return 'Пиши дело обычными словами, я запишу. Ещё: план, сейчас, готово 1, цель, тренировка готово, новости.'
    return capture(add, re.sub(r'^(?:добавь|запиши|напомни)(?: мне)?\s+', '', text.strip(), flags=re.I))
def alerts():
    n = now(); L = []; win = dt.timedelta(minutes=20)
    def put(k, at, s, born=0):
        if at <= n < at + win and born <= at.timestamp(): L.append((k, s))
    for t in opened():
        d = due(t)
        if not d: continue
        if t['time']:
            for m, w in ((180, 'через 3 часа'), (60, 'через час'), (15, 'через 15 минут'), (0, 'сейчас')): put(f"{t['id']}{d}{m}", d - dt.timedelta(minutes=m), f"{t['t']}: {w}" + (f" ({t['time']})" if m else ''), t['created'])
    at = lambda h, m=0: n.replace(hour=h, minute=m, second=0, microsecond=0)
    T = [t for t in opened() if t['date'] and t['date'] <= key()]
    if T: put(f'day{key()}', at(9), 'На сегодня:\n' + '\n'.join('• ' + t['t'] + (f" в {t['time']}" if t['time'] else '') for t in T[:8]))
    if PLAN() and key() not in D['body']: put(f'gym{key()}', at(14), f"Сегодня тренировка: {wk()['n']}. Реши, во сколько выйдешь."); put(f'gym2{key()}', at(19), 'Если тренировки ещё не было, самое время. Нет сил или болит, отдых тоже решение.')
    if T: put(f'eve{key()}', at(21), f"Осталось открытым: {pl(len(T), 'дело', 'дела', 'дел')}. Закрой или перенеси: eva вечер")
    return L
def remind():
    load(); c = read(TGF, None)
    if c:
        try:
            for u in tg('getUpdates', c['token'], offset=c.get('off', 0), timeout=0):
                c['off'] = u['update_id'] + 1; write(TGF, c); m = u.get('message') or {}   # сначала сдвиг, чтобы не записать дважды
                if m.get('chat', {}).get('id') == c['chat'] and m.get('text'): tg('sendMessage', c['token'], chat_id=c['chat'], text=phone(m['text']) or 'Готово.')
        except Oops as e: print(e, file=sys.stderr)
    sent = read(SENT, {}); load()
    for k, s in alerts():
        if k in sent: continue
        ok = False
        if c:
            try: tg('sendMessage', c['token'], chat_id=c['chat'], text=s); ok = True
            except Oops as e: print(e, file=sys.stderr)
        if D['cfg']['screen'] and shutil.which('notify-send'): ok = subprocess.run(['notify-send', '-a', 'Ева', 'Ева', clean(s)]).returncode == 0 or ok
        if ok: sent[k] = time.time()
    write(SENT, {k: v for k, v in sent.items() if time.time() - v < 5e6})

def setup(a=''):
    wrap('Пара вопросов. Enter оставит как есть, всё можно поменять потом.'); c = dict(C)
    c['assistant'] = clean(ask(f"Как меня зовут [{c['assistant']}]", c['assistant']))[:24]
    c['currency'] = clean(ask(f"Валюта, например ₸, ₽, $ [{c['currency'] or 'нет'}]", c['currency']))[:5]
    d = ask('Дни тренировок, например: пн ср пт. Или нет [' + (' '.join(WD[x] for x in c['workout_days']) or 'нет') + ']', '').lower()
    if d: c['workout_days'] = sorted({WD.index(x) for x in re.findall('|'.join(WD), d)})
    print('  ' + dim('Можно рассказать о себе в двух словах. Это увидит только модель на твоём компьютере.')); c['about'] = clean(ask('О себе', c['about']))[:600]
    print('  ' + dim('Куда обратиться, если станет совсем тяжело: телефон доверия твоей страны.')); c['help_lines'] = clean(ask(f"Помощь [{c['help_lines']}]", c['help_lines']))[:200]
    write(CFG, c); load()
    if not D['goals'] and (g := ask('Главная цель, например: Ноутбук', '')):
        p = cash(ask('Сколько стоит', '0')); edit(lambda d: d['goals'].append(dict(n=g[:60], img='', target=p, saved=0, month=0)))
    print('  ' + sea('Готово. ') + dim('Ленты новостей и слова для слежки: ' + CFG))

# ---------- команды ----------
def helpme(a=''):
    for h, L in HELP:
        print('\n' + sun(h, True))
        for c, d in L: print('  ' + sea(c.ljust(34)) + ink(d))
    print('\n  ' + dim('Косая черта не обязательна: «план», «готово 1». Любой другой текст уходит в разговор с ИИ.'))
HELP = [('Планы', [('добавь лаба в пт в 18:00', 'записать дело, сроки понимаю словами'), ('добавь пара каждый вт в 9', 'повторяющееся дело'), ('/план  сегодня  все  готово', 'список дел'), ('/готово 1   /готово 1.2', 'закрыть дело или шаг'), ('/срок 1 завтра в 10', 'перенести'), ('/шаги 1', 'ИИ разобьёт на шаги. Или сами: /шаги 1 раз; два'), ('/назови 1 ...  /удали 1  /отмена', 'поправить, удалить, вернуть')]),
        ('День', [('/сейчас', 'что делать прямо сейчас'), ('/фокус 25', 'таймер на одну задачу'), ('/утро   /вечер', 'сводка дня и разбор хвостов'), ('/как устал', 'подсказка под состояние'), ('/мотивация', 'когда не хочется')]),
        ('Цель и тело', [('/цель новая Ноутбук   /цель 2', 'поставить цель, выбрать'), ('/цель +50к   /цель цена 500 тыс', 'отложить, задать цену'), ('/цель фото ~/car.jpg', 'картинка цели прямо в терминале'), ('/тренировка   готово', 'программа и дракон')]),
        ('Мир и учёба', [('/новости   /новости ии', 'темы и ленты задаёшь в настройках'), ('/открой 1', 'открыть новость в браузере'), ('/сеть 192.168.1.0/24 4', 'точный расчёт подсетей'), ('/тест 5', 'вопросы по подсетям и VLAN')]),
        ('Настройка', [('/настройка', 'имя, цель, дни тренировок'), ('/телеграм', 'напоминания и запись дел с телефона'), ('/напоминания', 'состояние, экран, выкл'), ('/модель   /голос', 'ИИ и озвучка'), ('/дом   /выход', 'главный экран, выйти')])]
CMD = {}
def bye(a=''): raise EOFError
for f, names in [(home, 'дом home главная'), (plan, 'план планы дела plan дедлайны'), (add, 'добавь запиши напомни добавить add'), (done, 'готово сделано закрыть done'), (redate, 'срок перенеси'), (rename, 'назови'), (rm, 'удали удалить rm'), (undo, 'отмена undo'), (steps, 'шаги steps'), (nowdo, 'сейчас now'),
    (focus, 'фокус focus'), (morning, 'утро'), (evening, 'вечер'), (goal, 'цель цели goal'), (motiv, 'мотивация'), (body, 'тренировка тело gym'), (mood, 'как настроение'), (news, 'новости news'), (openl, 'открой open'), (subnet, 'сеть подсети net'), (quiz, 'тест quiz'),
    (model, 'модель model'), (voice, 'голос voice'), (telegram, 'телеграм telegram'), (remindcmd, 'напоминания'), (setup, 'настройка настройки setup'), (helpme, 'помощь help ?'), (bye, 'выход выйти exit quit')]:
    for x in names.split(): CMD[x] = f
FREE = {'как', 'дом', 'цель', 'сеть', 'тест', 'тело', 'голос', 'модель', 'утро', 'вечер', 'срок', 'сейчас', 'шаги', 'план', 'открой', 'now', 'net', 'open', 'готово', 'сделано', 'новости', 'тренировка', 'настроение', 'дела', 'планы', 'цели', 'главная', 'фокус', 'мотивация', 'назови', 'помощь', 'закрыть', 'удали', 'отмена', 'телеграм', 'напоминания', 'дедлайны'}
def bare(w, r):  # без косой черты слово может быть началом обычной фразы
    if w in ('добавь', 'запиши', 'напомни', 'добавить', 'перенеси'): return True
    if not r or w not in FREE: return not r or w not in FREE and w in CMD
    if w == 'как': return any(r.lower().startswith(x[:4]) and len(r.split()) == 1 for x in TIPS)
    return bool(re.match(r'[\d+\-−]|(сегодня|вс[её]|готово|сделано|был|цена|месяц|новая|фото|вкл|выкл|экран)\b', r, re.I)) or w == 'новости' and any(n[:3] == r.lower()[:3] for n in [*C['feeds'], 'слежу'])
def run(line):
    line = line.strip()
    if not line: return
    sl = line[0] == '/'; w, _, r = line.lstrip('/').partition(' '); w = w.lower().rstrip(':'); load()
    if w in CMD and (sl or bare(w, r.strip())): CMD[w](r.strip()); return
    if sl:
        n = difflib.get_close_matches(w, CMD, 1, .5); raise Oops(f"Нет команды /{clean(w)}." + (f' Может, /{n[0]}?' if n else ' Все команды: /помощь'))
    talk(line)
def repl():
    load()
    if not os.path.exists(CFG) and sys.stdin.isatty(): setup()
    print('\033[2J\033[H' if TTY else '', end=''); home()
    if readline:
        names = sorted('/' + v.split()[0] for v in {f: ' '.join(k for k in CMD if CMD[k] is f) for f in CMD.values()}.values())
        readline.set_completer_delims(' '); readline.set_completer(lambda s, i: ([n + ' ' for n in names if n.startswith(s if s.startswith('/') else '/' + s)] + [None])[i] if readline.get_begidx() == 0 else None); readline.parse_and_bind('bind ^I rl_complete' if 'libedit' in (readline.__doc__ or '') else 'tab: complete'); readline.parse_and_bind('set show-all-if-ambiguous on')
    c = lambda s: '\001' + s + '\002' if TTY and readline else s if TTY else ''
    while True:
        try: s = input('\n' + c('\033[1;38;2;255;184;77m') + '❯ ' + c('\033[0m'))
        except KeyboardInterrupt: print('\n  ' + dim('Выйти: /выход или Ctrl+D')); continue
        except EOFError: break
        try: run(s)
        except Oops as e: wrap(str(e), color=coral)
        except KeyboardInterrupt: print()
        except EOFError: break
        except Exception as e: print('  ' + coral(f'Что-то сломалось: {type(e).__name__}: {clean(e)}. Данные целы.'))
    print('  ' + dim('До встречи. Планы сохранены.'))
def install():
    d = HOME + '/.local/bin'; os.makedirs(d, exist_ok=True); src = os.path.abspath(__file__); dst = d + '/eva'
    if src != dst: shutil.copyfile(src, dst + '.new'); os.chmod(dst + '.new', 0o755); os.replace(dst + '.new', dst)
    load(); print(sea('Готово. ') + ink('Команда eva установлена. Твои данные: ' + FILE))
    if d not in os.environ.get('PATH', '').split(':'): print(coral('Выйди из системы и войди снова, чтобы команда нашлась. Пока можно так: ~/.local/bin/eva'))
    if not shutil.which('ollama'): print(ink('Для разговоров с ИИ:\n  curl -fsSL https://ollama.com/install.sh | sh\n  ollama pull ' + MODEL))
def uninstall():
    try: timer(False)
    except Oops: pass
    for p in (UNIT + '.service', UNIT + '.timer', TGF, HOME + '/.local/bin/eva'):
        if os.path.exists(p): os.remove(p)
    print('Удалила программу и ключ Telegram. Планы остались здесь: ' + DATA)
def main():
    a = sys.argv[1:]
    if not a: return repl()
    import signal; signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    if a[0] in ('install', 'uninstall', 'remind'): return dict(install=install, uninstall=uninstall, remind=remind)[a[0]]()
    if a[0] in ('-h', '--help'): load(); return helpme()
    load()
    try: run(' '.join(a))
    except Oops as e: print(str(e)); sys.exit(1)
    except (KeyboardInterrupt, EOFError): print()
DRAGON = 'c-pm<O-NKx6vxk-_tYs12MshD^fd)8S}1Lju$%~5v{d_WA-*=c>O%(6$n=d)*v<kIL<Lv5P|A&=hWKjQ1T`5U2s-*uv@)<E!<osMcRTmq_wLNHO#^S<Zw~jI^FQaFdq;Z=|L;?x%Ywa{BshPBzZC%8eT8!_fIoDSGkU4-j&Vk>N?!>>9obXp=8TW~y^`TavS3B#Y~T~hmr|0$Pj%whdo;7#S#S9hHJlUu;qp`&XXRI!mlUu-!SL_y7|CNC4px6P2=j&Q-srGS2+by?dM3+(utic;aI6@aI!hWD1-XRKpt4GZ5~jgLMR-UJFCD{Ga#rAT9;lq%P+n?E7F%Bl7k%L3Yy!Cq7?akelLLaknFjD~q#<ZCE{3<H-)3|oc2}^`9ZU{>j$rX=UL)Kiq#=HSvq8v|#cRY2#Q1ndu>M-u4<xc=b9_%qHQBr=L8>i_*X>;o%V4!TBOn85WZ=QQHRi7~uJoeLwVxfiHs9Rc3DF{B$al`g`{+oRX<46GYEvkO%e>m{)~3_6=>*J%#^(>QQ2<>4H=Yfxu?^@@-+XD`E@tr))ya+eS<WOpKUe=fhjBH$91K`Fw&sbg)%*6WnmYrvUAE$xxq(`?EgLet7z{)z=vuD=<E<lmG?5<^V{4?2h4B}5Xw#lr!a_=V)o38Hz=9NnCR-v&u0Zd7HCkseHl<kGz*XYnD*Mj1N9<;Tu`-$ze68Kew|T5N+U*=DZFouW)ZP6Gr^k!a$pVL`)|~p#&PRtQ`_nCs<r8NtXv;~)?n!6t=BF;fV+(QGd3^{6%ikQOG5s1n)2nfoSEWbwL6pvHwMvEWw_U(*pGxce5RIeTB|ja?nLrv}K{lUS6FM6*cxl0%$1!t)t6dq-sF<9!#Lbe}{UPketd%E}#y7<pPh`H-VfW0Q=!$z|y~akpuOxn6u)Is0H7&3#*azl{-8%ggo&cL;ML16^nJyc+p<R^qas^OviVE_VxOGgLpmx>cF^-}SwW~$3TX+Ud+wQ`_H(3FP+_Xo`4z4`GINXOFHuym|GgmB3Wv*CQ%;M#&JNa7{cV@Ab%~`%yR{TtJai5fb{1f;Kxnn}l'
if __name__ == '__main__': main()
