"""The words of study G10 (README.md). Two words of one list never have the same first letter, so the first token of a reply names its word."""
import json
import random

# The made-up words come from a fixed seed. They are not in the word list of macOS, except vog, yot, nef and wob of study G7.
WORDS = {
    'short': 'dax wug fep zav kib mep ruv gex lom vog tuz yot nef hux jas qor sul rop vap wob kel dov zik fup bix cuv daf gek hib jor kuz mav pof '
             'rif vek yuz zot tiv sef lup hel bir bek lep jid mun viv mol jol jop dav vir rin gev jak bik foz nal jes dul rur jaf poz tep wib tak '
             'kus luf gir pev huz hok mak vin der lun hur kug lus dok',
    'middle': 'dekaf padeg nenut zamom dokit mureg sitok fojun pifen sufir makek zilap puzeb wakem dibon lojit pogud hasok rozug bubum miyol mofev '
              'yurug bupif telup girab wojav laduf jozul bahuk kabem donef tefop domed boyil pevip fasud wibad linud borat',
    'long': 'fiflav mezsuf mafhag sefles feplop moskam selrak zeswam deknip mitdas fipkas punnub bobpas mehhef fedsir fitnid zuttap selnuv nasjed kadyas',
    'common': 'apple bread chair dog egg fire green house ice jump key light moon night orange paper queen river sun tree up voice water yes zero '
              'music table hand stone blue',
    'rare': 'adze brume cairn dirk ennui fjord gambol haft ibex jib kelp loam mire newt ochre plinth quoin rune sloe tarn umber vole wisp yawl '
            'zephyr burr crag knoll skein thrum',
    'letter': 'A B D F H K M Q T X',
    'digit': '0 1 2 3 4 5 6 7 8 9',
}
KIND = {word: kind for kind, text in WORDS.items() for word in text.split()}
ALL, SHORT = list(KIND), WORDS['short'].split()


def draw(rng, pool, size, first=()):
    """A random list of size words of the pool with different first letters. It starts with the words of first."""
    found = list(first)
    for word in rng.sample(pool, len(pool)):
        if len(found) == size:
            break
        if word[0].lower() not in {other[0].lower() for other in found}:
            found.append(word)
    if len(found) < size:
        raise ValueError(f'the pool has under {size} different first letters')
    return found


def partners(rng, pool, times):
    """Random pairs of the pool: each word is in times pairs, no pair comes twice, and the first letters of a pair differ."""
    while True:
        found = set()
        for _ in range(times):
            left = rng.sample(pool, len(pool))
            while left:
                one = left.pop()
                other = next((word for word in left if word[0].lower() != one[0].lower() and frozenset((one, word)) not in found), None)
                if other is None:
                    break
                left.remove(other)
                found.add(frozenset((one, other)))
        if len(found) == times * len(pool) // 2:
            return [tuple(sorted(pair)) for pair in sorted(found, key=sorted)]


def rng(name):
    return random.Random(f'g10:{name}')


class Tokenizer:
    """The pieces of a word in the tokenizer of a model (byte pair encoding), from the public tokenizer.json of the model."""

    def __init__(self, path):
        model = json.loads(path.read_text())['model']
        merges = [tuple(merge.split(' ')) if isinstance(merge, str) else tuple(merge) for merge in model['merges']]
        self.vocabulary, self.rank = model['vocab'], {merge: number for number, merge in enumerate(merges)}
        self.space = next(mark for mark in ('\u0120', '\u2581') if mark + 'the' in self.vocabulary)  # The sign for a space before a word.

    def pieces(self, word):
        """The pieces of an ASCII word. The word is one unit for each tokenizer of this study, also with a space before it."""
        found = list(word.replace(' ', self.space))
        while len(found) > 1:
            rank, at = min((self.rank.get(pair, len(self.rank)), at) for at, pair in enumerate(zip(found, found[1:], strict=False)))
            if rank == len(self.rank):
                break
            found[at:at + 2] = [found[at] + found[at + 1]]
        return found
