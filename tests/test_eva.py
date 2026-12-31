import datetime as dt, importlib.util, os, pathlib, tempfile, unittest
os.environ['HOME'] = tempfile.mkdtemp()
for k in ('XDG_DATA_HOME', 'XDG_CONFIG_HOME'): os.environ.pop(k, None)
spec = importlib.util.spec_from_file_location('eva', pathlib.Path(__file__).parents[1] / 'eva.py')
e = importlib.util.module_from_spec(spec); spec.loader.exec_module(e)
NOW = dt.datetime(2027, 3, 3, 12, 0)  # среда
e.now, e.today = lambda: NOW, lambda: NOW.date()

class Dates(unittest.TestCase):
    def check(self, text, title, date, time='', rep=()): self.assertEqual(e.parse(text), (title, date, time, list(rep)))
    def test_words(self):
        self.check('сдать отчёт завтра в 10', 'сдать отчёт', '2027-03-04', '10:00')
        self.check('лаба в пятницу в 18:00', 'лаба', '2027-03-05', '18:00')
        self.check('встреча в 7 вечера', 'встреча', '2027-03-03', '19:00')
        self.check('позвонить через 2 часа', 'позвонить', '2027-03-03', '14:00')
        self.check('купить хлеб', 'купить хлеб', '')
    def test_past_moves_forward(self):
        self.check('экзамен 5 января в 9', 'экзамен', '2028-01-05', '09:00')
        self.check('встать в 7', 'встать', '2027-03-04', '07:00')
        self.check('сдать в среду', 'сдать', '2027-03-10')
    def test_repeat(self):
        self.check('пара каждый вторник в 9', 'пара', '2027-03-09', '09:00', [1])
        self.check('зарядка каждый день в 22:30', 'зарядка', '2027-03-03', '22:30', range(7))
    def test_address_is_not_date(self): self.check('повторить 192.168.1.0/24', 'повторить 192.168.1.0/24', '')
    def test_bad_date(self):
        with self.assertRaises(e.Oops): e.parse('праздник 31 февраля')

class Rest(unittest.TestCase):
    def setUp(self): e.write(e.FILE, e.fresh()); e.load()
    def out(self, line): return e.capture(e.run, line)
    def test_money(self): self.assertEqual([e.cash(x) for x in ('1,5 млн', '50к', '500 000')], [1500000, 50000, 500000])
    def test_escape_codes_removed(self): self.assertEqual(e.clean('a\x1b[31mb\x07'), 'ab')
    def test_flow(self):
        self.out('добавь отчёт завтра в 10'); self.out('готово 1'); self.assertEqual(e.opened(), []); self.out('отмена'); self.assertEqual(e.opened()[0]['t'], 'отчёт')
    def test_repeat_rolls(self):
        self.out('добавь пара каждый вторник в 9'); self.out('готово 1'); self.assertEqual(e.opened()[0]['date'], '2027-03-16')
    def test_goal(self):
        self.assertIn('Пока нет', self.out('цель')); self.out('цель новая Ноутбук'); self.out('цель цена 400к'); self.assertIn('25,0%', self.out('цель +100к'))
    def test_subnet(self): self.assertIn('192.168.1.64/26', self.out('сеть 192.168.1.0/24 4'))
    def test_crisis_never_reaches_model(self):
        def boom(*a, **k): raise AssertionError('модель вызвана')
        old, e.ai = e.ai, boom
        try: self.assertIn(e.C['help_lines'], self.out('я не хочу жить').replace('\n', ' '))
        finally: e.ai = old; e.CARE[0] = False
    def test_phrases_are_not_commands(self):
        for p in ('план б', 'сеть не работает', 'как настроить vlan'): self.assertFalse(e.bare(*p.split(' ', 1)))

if __name__ == '__main__': unittest.main()
