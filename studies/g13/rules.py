"""Rule texts with a known exact meaning, for study G13.

    python studies/g13/rules.py OUT    make the texts. Z3 checks that almost each condition of a text can change the result of some case

A text has numbered sections like a real price list: categories, amounts, reductions, extra charges, limits, rules that come before all others, and amendments.
The same step makes the text and its meaning, a Python function. The level says how many of these parts a text has.
"""
import ast
import importlib
import json
import random
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
box = importlib.import_module('box')

EACH, SEED, DEAD = 46, 1312, 0.1  # The texts of each level, and the largest share of the conditions of a text that cannot change a result. A longer text always has some.
LEVELS = {1: (2, 2, 1, 1, 0), 2: (3, 3, 2, 1, 1), 3: (4, 4, 3, 1, 2), 4: (5, 5, 4, 2, 4), 5: (6, 6, 5, 2, 4), 6: (7, 7, 6, 3, 4)}  # The categories, reductions, extra charges, first rules and amendments.
# Each setting: the amount that the text decides, the numbers {name: (lowest, highest, a sentence, the limits of a rule, the unit, what it is)}, and the facts {name: (true, false)}.
SETTINGS = {
    'museum': ('entry fee', {
        'age': (0, 110, 'the visitor is {}', (12, 18, 26, 65), 'age', 'the age of the visitor in years'),
        'visits': (0, 60, 'the visitor came {} in the last 12 months', (3, 5, 10), ('time', 'times'), 'how many times the visitor came in the last 12 months'),
        'group_size': (1, 80, 'the group has {}', (6, 10, 20), ('person', 'people'), 'how many people the group has')}, {
        'member': ('the visitor is a member', 'the visitor is not a member'), 'student': ('the visitor is a student', 'the visitor is not a student'),
        'resident': ('the visitor lives in the city', 'the visitor does not live in the city'), 'weekend': ('the visit is on a weekend', 'the visit is not on a weekend'),
        'online': ('the ticket was bought online', 'the ticket was not bought online'), 'tour': ('the visitor takes the guided tour', 'the visitor does not take the guided tour')}),
    'library': ('late fee', {
        'age': (0, 110, 'the reader is {}', (12, 18, 26, 65), 'age', 'the age of the reader in years'),
        'days_late': (1, 200, 'the return is {} late', (3, 7, 14, 30), ('day', 'days'), 'how many days the return is late'),
        'items': (1, 40, 'the reader returns {} late', (2, 5, 10), ('item', 'items'), 'how many items the reader returns late')}, {
        'staff': ('the reader works at the library', 'the reader does not work at the library'), 'student': ('the reader is a student', 'the reader is not a student'),
        'damaged': ('an item is damaged', 'no item is damaged'), 'reminder': ('the library sent a reminder', 'the library did not send a reminder'),
        'request': ('another reader waits for an item', 'no other reader waits for an item'), 'closed': ('the library was closed on the due date', 'the library was open on the due date')}),
    'parking': ('parking charge', {
        'hours': (1, 72, 'the car stays for {}', (2, 4, 12, 24), ('hour', 'hours'), 'how many hours the car stays'),
        'cars': (0, 6, 'the household has {}', (2, 3), ('car', 'cars'), 'how many cars the household has'),
        'warnings': (0, 20, 'the driver got {} this year', (1, 3, 5), ('warning', 'warnings'), 'how many warnings the driver got this year')}, {
        'resident': ('the driver lives in the zone', 'the driver does not live in the zone'), 'electric': ('the car is electric', 'the car is not electric'),
        'disabled': ('the driver has a disabled badge', 'the driver has no disabled badge'), 'event': ('it is an event day', 'it is not an event day'),
        'app': ('the driver pays with the app', 'the driver does not pay with the app'), 'night': ('the car stays over night', 'the car does not stay over night')}),
    'delivery': ('delivery charge', {
        'weight': (1, 90, 'the parcel weighs {}', (5, 10, 20, 30), ('kilogram', 'kilograms'), 'the weight of the parcel in kilograms'),
        'distance': (1, 900, 'the address is {} away', (10, 50, 100, 300), ('kilometer', 'kilometers'), 'how many kilometers away the address is'),
        'orders': (0, 200, 'the customer placed {} this year', (5, 12, 50), ('other order', 'other orders'), 'how many other orders the customer placed this year')}, {
        'fragile': ('the parcel is marked fragile', 'the parcel is not marked fragile'), 'express': ('the customer wants express delivery', 'the customer does not want express delivery'),
        'business': ('the customer is a business', 'the customer is not a business'), 'island': ('the address is on an island', 'the address is not on an island'),
        'pickup': ('the customer collects the parcel at a shop', 'the customer does not collect the parcel at a shop'), 'returned': ('the parcel was returned before', 'the parcel was not returned before')}),
}
MARKS = 'abcdefgh'


class Maker:
    """Makes one text and its meaning at the same time. `parts` has the sections, `code` the lines of the function, and `items` the rules that an amendment can change."""

    def __init__(self, rng, setting, level):
        self.rng, self.level, self.setting = rng, level, setting
        self.price, self.numbers, self.facts = SETTINGS[setting]
        self.free, self.log, self.parts, self.code, self.items = [], [], [], [], {}

    def say(self, name, kind, limit, high):
        """The words and the meaning of a condition on a number."""
        _, most, words, _, unit, _ = self.numbers[name]
        high = min(high, most)
        if unit == 'age':
            text = {'<': f'under {limit}', '<=': f'{limit} or younger', '>': f'older than {limit}', '>=': f'{limit} or older', 'in': f'{limit} to {high} years old'}[kind]
        else:
            many = unit[limit > 1]
            text = {'<': f'fewer than {limit} {many}' if limit > 1 else f'no {unit[1]}', '<=': f'at most {limit} {many}', '>': f'more than {limit} {many}', '>=': f'at least {limit} {many}',
                    'in': f'{limit} to {high} {unit[1]}'}[kind]
        if name in ('weight', 'distance'):
            text = text.replace('fewer', 'less')
        if kind == 'in':
            return f'{words.format(text)} ({limit} and {high} included)', f'{limit} <= {name} <= {high}'
        return words.format(text), f'{name} {kind} {limit}'

    def fill(self, least=3):
        """New facts to choose from, if fewer than `least` are left. A category or an item starts with this, so it never has the same fact two times."""
        if len(self.free) < least:
            self.free = self.rng.sample([*self.numbers, *self.facts], len(self.numbers) + len(self.facts))

    def atom(self):
        """One simple condition: its words and its meaning."""
        rng = self.rng
        self.fill(1)
        name = self.free.pop()
        if name in self.facts:
            right = rng.random() < 0.7
            return self.facts[name][not right], name if right else f'not {name}'
        limit = rng.choice(self.numbers[name][3])
        one = name, rng.choice(['<', '<=', '>', '>=', 'in']), limit, limit + rng.choice((2, 4, 8))
        self.log.append(one)
        return self.say(*one)

    def terms(self, count):
        """Section 1. A category can need all of its conditions, one of them, or two of three. A later category can use an earlier one."""
        rng, lines = self.rng, []
        for place, mark in enumerate(MARKS[:count]):
            self.fill()
            name, kind = f'category {mark.upper()}', rng.choice(['all', 'one', 'two', 'but'])
            atoms = [self.atom() for _ in range(3 if kind == 'two' else 2)]
            if place:
                old = MARKS[rng.randrange(place)]
                atoms[0] = (f'the case is in category {old.upper()}', f'cat_{old}') if rng.random() < 0.5 else (f'the case is not in category {old.upper()}', f'not cat_{old}')
            words, means = '; '.join(f'({letter}) {text}' for letter, (text, _) in zip(MARKS, atoms, strict=False)), [f'({code})' for _, code in atoms]
            if kind == 'all':
                lines.append(f'A case is in {name} if both of these are true: {words}.')
                code = ' and '.join(means)
            elif kind == 'one':
                lines.append(f'A case is in {name} if at least one of these is true: {words}.')
                code = ' or '.join(means)
            elif kind == 'two':
                lines.append(f'A case is in {name} if at least two of these three are true: {words}.')
                code = f"({' and '.join(means[:2])}) or ({means[0]} and {means[2]}) or ({means[1]} and {means[2]})"
            else:
                more = self.atom()
                lines.append(f'A case is in {name} if {atoms[0][0]}. But if {atoms[1][0]}, it also needs this: {more[0]}.')
                code = f'{means[0]} and (not {means[1]} or ({more[1]}))'
            self.code.append(f'cat_{mark} = {code}')
        self.known = MARKS[:count]
        self.parts.append(lines)

    def when(self, what, chance=0.6):
        """A condition for a reduction, an extra charge or a first rule: a category or a simple condition, sometimes with an exception. `what` names the rule."""
        rng = self.rng
        self.fill()
        mark = rng.choice(self.known)
        text, code = (f'the case is in category {mark.upper()}', f'cat_{mark}') if rng.random() < 0.4 else self.atom()
        if rng.random() < chance:
            less, no = self.atom()
            if rng.random() < 0.5:
                again, yes = self.atom()
                return f'{text}. {what} does not apply if {less}, unless {again}', f'({code}) and (not ({no}) or ({yes}))'
            return f'{text}. {what} does not apply if {less}', f'({code}) and not ({no})'
        return text, code

    def amounts(self):
        """Section 2: the amount of each category, and the order for a case in more than one."""
        rng, base = self.rng, self.rng.randint(45, 60)
        lower = dict(zip(self.known, (base - less for less in rng.sample(range(2, 16), len(self.known))), strict=True))
        order = rng.sample(self.known, len(self.known))
        lines = [f'The {self.price} is {base} euros.'] + [f'For a case in category {mark.upper()} it is {lower[mark]} euros instead.' for mark in self.known]
        lines.append(f"If a case is in more than one category, only the first one in this order counts: {', '.join(order).upper()}.")
        self.code += [f'price = {base}'] + [f'if cat_{mark}: price = {lower[mark]}' for mark in reversed(order)]
        self.parts.append(lines)

    def changes(self, count, sign):
        """Reductions (sign -1) or extra charges (sign 1). Sometimes only the first reduction that fits counts."""
        rng, down, section = self.rng, sign < 0, len(self.parts) + 1
        lines, seen, single = [], set(), down and rng.random() < 0.6
        if single:
            lines.append('At most one reduction is used: the first one in this list that applies.')
            self.code.append('open = True')
        elif count > 1:
            lines.append(f"All {'reductions' if down else 'extra charges'} that apply are used, one after the other, in the order of this list.")
        for place in range(count):
            what, code = f'Item ({MARKS[place]})' if count > 1 else 'This', None
            while code is None or code in seen:
                start = len(self.log)
                text, code = self.when(what)
            seen.add(code)
            half = down and place == count - 1 and rng.random() < 0.6
            size = rng.randint(1, 4) if down else rng.randint(2, 6)
            words = f'The {self.price} is halved and rounded down to whole euros' if half else f"The {self.price} goes {'down' if down else 'up'} by {size} euro{'s' if size > 1 else ''}"
            lines.append((f'({MARKS[place]}) ' if count > 1 else '') + f'{words} if {text}.')
            new = 'price // 2' if half else f"price {'-' if down else '+'} {size}"
            if count > 1:
                self.items[f'item ({MARKS[place]}) of section {section}'] = (len(self.code), self.log[start:], lines[-1])
            self.code.append(f"if {'open and ' if single else ''}({code}): price = {new}" + ('; open = False' if single else ''))
        self.parts.append(lines)

    def limits(self):
        low, high = self.rng.randint(12, 20), self.rng.randint(42, 55)
        self.parts.append([f'After sections 2 to {len(self.parts)}: if the {self.price} is below {low} euros, it becomes {low} euros. If it is above {high} euros, it becomes {high} euros.'])
        self.code += [f'if price < {low}: price = {low}', f'if price > {high}: price = {high}']

    def first(self):
        text, code = self.when('This section', chance=0.8)
        amount = self.rng.choice((0, 5, 70))
        self.parts.append([f'Whatever sections 2 to {len(self.parts)} say: the {self.price} is {amount} euros if {text}.'])
        self.code.append(f'if {code}: price = {amount}')

    def base(self):
        """An amendment of the first amount of section 2, not for all cases."""
        line = next(place for place, text in enumerate(self.code) if text.startswith('price = '))
        old = int(self.code[line].split(' = ')[1])
        new, (less, no) = old + self.rng.randint(2, 6), self.atom()
        self.code[line] = f'price = {old} if {no} else {new}'
        return f'In the first sentence of section 2, read "{new} euros" and not "{old} euros". That sentence keeps "{old} euros" if {less}.'

    def limit(self):
        """An amendment of one number in an item of the lists. If no item has a number, it deletes one."""
        rng = self.rng
        names = [name for name, (_, log, words) in self.items.items() if any(words.count(self.say(*one)[0]) == 1 for one in log)]
        if not names:
            return self.delete()
        name = rng.choice(names)
        line, log, words = self.items.pop(name)
        field, kind, old, high = rng.choice([one for one in log if words.count(self.say(*one)[0]) == 1])
        new = rng.choice([limit for limit in self.numbers[field][3] if limit != old])
        (text, code), (more, better) = self.say(field, kind, old, high), self.say(field, kind, new, new + high - old)
        before, self.code[line] = self.code[line], self.code[line].replace(f'({code})', f'({better})', 1)
        assert before != self.code[line], before
        return f'In {name}, read "{more}" and not "{text}".'

    def delete(self):
        name = self.rng.choice(list(self.items))
        self.code[self.items.pop(name)[0]] = 'pass'
        return f'{name[0].upper()}{name[1:]} is deleted.'

    def narrow(self):
        mark, (text, code) = self.rng.choice(self.known), self.atom()
        line = next(place for place, words in enumerate(self.code) if words.startswith(f'cat_{mark} = '))
        self.code[line] = f"cat_{mark} = ({self.code[line].split(' = ', 1)[1]}) and ({code})"
        return f'A case is in category {mark.upper()} only if this is also true: {text}.'

    def amend(self, count):
        """The last section changes parts of the sections before it."""
        lines = [change() for change in self.rng.sample([self.base, self.limit, self.delete, self.narrow], count)]
        self.parts.append(['Amendment: ' + lines[0]] if count == 1 else ['Amendments:'] + [f'({mark}) {line}' for mark, line in zip(MARKS, lines, strict=False)])

    def text(self):
        terms, down, up, first, amend = LEVELS[self.level]
        self.terms(terms)
        self.amounts()
        self.changes(down, -1)
        self.changes(up, 1)
        self.limits()
        for _ in range(first):
            self.first()
        before = self.code.copy()
        if amend:
            self.amend(amend)
        body = '\n'.join(f'    {line}' for line in self.code)
        used = {node.id for line in before + self.code for node in ast.walk(ast.parse(line)) if isinstance(node, ast.Name)}  # Also the facts of a deleted item.
        fields = {name: list(self.numbers[name][:2]) if name in self.numbers else 'yes or no' for name in [*self.numbers, *self.facts] if name in used}
        about = {name: self.numbers[name][5] if name in self.numbers else self.facts[name] for name in fields}
        return {'setting': self.setting, 'level': self.level, 'result': self.price, 'fields': fields, 'about': about,
                'text': '\n'.join(f'{place}. ' + ' '.join(lines) for place, lines in enumerate(self.parts, 1)),
                'meaning': ast.unparse(ast.parse(f"def decide({', '.join(fields)}):\n{body}\n    return price"))}


class Without(ast.NodeTransformer):
    """The same function without its condition number `at`: a simple condition becomes always true or always false."""

    def __init__(self, at, value):
        self.at, self.value, self.count = at, value, -1

    def change(self, node):
        self.count += 1
        return ast.Constant(self.value) if self.count == self.at else node

    def visit_Compare(self, node):
        inner = [part.id for part in ast.walk(node) if isinstance(part, ast.Name)]
        return node if inner == ['price'] else self.change(node)

    def visit_Name(self, node):
        return self.change(node) if isinstance(node.ctx, ast.Load) and node.id not in ('price', 'open') else node


def mutants(meaning):
    """The function without each one of its conditions, two times: the condition is always true, and always false."""
    count = Without(-9, None)
    count.visit(ast.parse(meaning))
    return [ast.unparse(Without(at, value).visit(ast.parse(meaning))) for at in range(count.count + 1) for value in (True, False)]


def alike(one, count=2000):
    """The mutants of a text that give the right result for many random cases, for each condition where both mutants do. Z3 then checks only these."""
    def function(code):
        space = {}
        exec(code, space)  # noqa: S102 - this is our own code, from Maker.
        return space['decide']
    rng, right, found = random.Random(SEED), function(one['meaning']), mutants(one['meaning'])
    cases = [{name: rng.random() < 0.5 if isinstance(kind, str) else rng.randint(*kind) for name, kind in one['fields'].items()} for _ in range(count)]
    results = [right(**case) for case in cases]
    pairs = [pair for pair in zip(found[::2], found[1::2], strict=True) if all(run(**case) == result for run in map(function, pair) for case, result in zip(cases, results, strict=True))]
    return [code for pair in pairs for code in pair], len(found) // 2


def main():
    rng, kept, tried = random.Random(SEED), [], Counter()
    for level in LEVELS:
        found = []
        while len(found) < EACH:
            made = [Maker(rng, setting, level).text() for _ in range(3) for setting in SETTINGS]
            tried[level] += len(made)
            left = [alike(one) for one in made]
            jobs = [{'fields': one['fields'], 'codes': [one['meaning'], *codes], 'first': True} for one, (codes, _) in zip(made, left, strict=True)]
            for one, (_, count), row in zip(made, left, box.run(jobs, part=2), strict=True):
                if row['why']:
                    raise RuntimeError(f"{row['why']} in {one['meaning']}")
                same = [number == 0 for number in row['class'][1:]]
                if sum(a and b for a, b in zip(same[::2], same[1::2], strict=True)) <= DEAD * count:
                    found.append(one)
        kept += [{'id': f'rule{level}x{place:02}', **one} for place, one in enumerate(found[:EACH])]
        print(f'level {level}: {EACH} of {tried[level]} texts kept', flush=True)
    Path(sys.argv[1]).write_text(''.join(json.dumps(one) + '\n' for one in kept))


if __name__ == '__main__':
    main()
