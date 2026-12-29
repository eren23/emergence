// The pictures of the lab pages. Each <div class="viz" data-viz="NAME"> gets its picture here. Without this script the page shows the text
// in the div. The numbers are in data.js, from the published records. Nothing moves before the reader asks for it.
'use strict';
(() => {
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const add = (parent, name, attributes = {}, text) => {
    const svg = parent.closest('svg') || name === 'svg';
    const node = svg ? document.createElementNS('http://www.w3.org/2000/svg', name) : document.createElement(name);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
    if (text !== undefined) node.textContent = text;
    return parent.appendChild(node);
  };
  const buttons = (parent, label, names, choose) => {
    const bar = add(parent, 'div', { class: 'bar', role: 'group', 'aria-label': label });
    add(bar, 'span', {}, label);
    const all = names.map((name, index) => add(bar, 'button', { type: 'button' }, name));
    const mark = (index) => all.forEach((one, at) => one.setAttribute('aria-pressed', at === index));
    all.forEach((one, index) => one.addEventListener('click', () => { mark(index); choose(index); }));
    return mark;
  };
  const key = (parent, items, thin) => {
    const line = add(parent, 'div', { class: 'key' });
    for (const [color, text] of items) add(add(line, 'span'), 'i', { class: thin ? 'thin' : color, style: `background:var(--${color})` }).after(text);
  };
  const tips = (root) => {
    const tip = add(root, 'div', { class: 'tip', hidden: '' });
    return (node, text, stop = '0') => {
      node.setAttribute('tabindex', stop); node.setAttribute('role', 'img'); node.setAttribute('aria-label', text);
      const show = () => {
        const box = node.getBoundingClientRect(), frame = root.getBoundingClientRect();
        tip.textContent = text; tip.hidden = false;
        const half = tip.offsetWidth / 2, x = box.x + box.width / 2 - frame.x;
        tip.style.left = `${Math.max(half, Math.min(frame.width - half, x))}px`; tip.style.top = `${box.y - frame.y}px`;
      };
      const hide = () => { tip.hidden = true; };
      for (const [name, act] of [['pointerenter', show], ['focus', show], ['pointerleave', hide], ['blur', hide]]) node.addEventListener(name, act);
    };
  };

  // A game, round by round: the players with their partners, and all rounds up to now as a strip below. In the data, B is "kib" and A is "rop".
  function replay(root, { games, label, names, places, titles, rows, say, verdict }) {
    let game, last, at = 0, timer = 0;
    const mark = buttons(root, label, names, (index) => { load(index); if (!calm) play(); });
    const svg = add(root, 'svg', { viewBox: '0 0 640 372', role: 'img', 'aria-label': 'The players and their words, round by round' });
    for (const [x, text] of titles) add(svg, 'text', { x, y: 14, 'text-anchor': 'middle', class: 'strong' }, text);
    const ties = places.map(() => add(svg, 'path', { class: 'tie' }));
    const dots = places.map(([cx, cy]) => add(svg, 'circle', { cx, cy, r: 14 }));
    const words = places.map(([x, y]) => add(svg, 'text', { x, y: y + 4, 'text-anchor': 'middle', class: 'inside word' }));
    add(svg, 'text', { x: LEFT, y: 250 }, 'Each row is one player, each column is one round');
    for (const [y, text] of rows) add(svg, 'text', { x: LEFT - 8, y, 'text-anchor': 'end' }, text);
    const strip = add(svg, 'g'), cursor = add(svg, 'rect', { y: 257, height: 112, fill: 'none', stroke: 'var(--ink)', 'stroke-width': 1.5, rx: 2 });
    const slide = add(root, 'input', { type: 'range', min: 1, value: 1, 'aria-label': 'Round' });
    const bar = add(root, 'div', { class: 'bar' }), go = add(bar, 'button', { type: 'button', class: 'go' }, 'Play'), now = add(root, 'p', { class: 'now' });
    const stop = () => { clearInterval(timer); timer = 0; go.textContent = at >= last ? 'Play again' : 'Play'; };
    const draw = (round) => {
      at = round;
      const plays = game.rounds[at], partners = game.partners[at], step = (640 - LEFT) / game.rounds.length;
      dots.forEach((dot, i) => { dot.setAttribute('class', `dot ${plays[i]}${i < game.c ? ' firm' : ''}`); words[i].textContent = WORDS[plays[i]]; });
      ties.forEach((tie, i) => {
        const other = partners.charCodeAt(i) - 97;
        tie.style.display = other > i ? '' : 'none';
        if (other <= i) return;
        const [[x1, y1, middle1], [x2, y2, middle2]] = [places[i], places[other]];
        tie.setAttribute('d', `M${x1} ${y1}Q${(middle1 + middle2) / 2} ${MIDDLE} ${x2} ${y2}`);  // Bent to the middle, so that a line to a neighbor shows.
        tie.setAttribute('class', `tie${plays[i] === plays[other] ? ' same' : ''}`);
      });
      [...strip.children].forEach((column, x) => { column.style.opacity = x > at ? 0.12 : 1; });
      cursor.setAttribute('x', LEFT + at * step - 0.5); cursor.setAttribute('width', step);
      slide.value = at + 1; slide.setAttribute('aria-valuetext', `Round ${at + 1}`);
      now.textContent = `Round ${at + 1} of ${game.rounds.length}. ${say(plays, game)}`;
      if (at >= last) add(now, 'b', {}, ` ${verdict(game)}`);
    };
    const play = () => {
      if (at >= last) draw(0);
      clearInterval(timer); go.textContent = 'Pause';
      timer = setInterval(() => { draw(at + 1); if (at >= last) stop(); }, 350);
    };
    const load = (index) => {
      game = games[index]; mark(index); slide.max = game.rounds.length;
      last = game.rounds.findIndex((_, from) => game.rounds.slice(from).every((plays) => plays === game.rounds[from]));  // Then nothing changes.
      const step = (640 - LEFT) / game.rounds.length, gap = game.c || 10;
      strip.replaceChildren();
      for (const [x, plays] of game.rounds.entries()) {
        const column = add(strip, 'g');
        [...plays].forEach((play, y) => add(column, 'rect', { x: LEFT + x * step, y: 259 + y * 5 + (y < gap ? 0 : 7), width: step - 1, height: 4, class: play }));
      }
      stop(); draw(0); stop();
    };
    go.addEventListener('click', () => (timer ? stop() : play()));
    // The book uses the arrow keys and the swipe to turn the page. On the slider they must move the slider.
    for (const name of ['keydown', 'touchstart']) slide.addEventListener(name, (event) => event.stopPropagation());
    slide.addEventListener('input', () => { stop(); draw(slide.value - 1); stop(); });
    load(0);
  }
  const WORDS = { A: 'rop', B: 'kib' }, LEFT = 74, MIDDLE = 122;
  const ring = (count, middle, radius) => Array.from({ length: count }, (_, i) => {
    const angle = 2 * Math.PI * i / count - Math.PI / 2;
    return [Math.round(middle + radius * Math.cos(angle)), Math.round(MIDDLE + radius * Math.sin(angle)), middle];
  });
  const kib = (plays) => plays.split('B').length - 1;
  const legend = (root, extra = []) => {
    key(root, [['b', 'says “kib”'], ['a', 'says “rop”'], ...extra]);
    key(root, [['ink', 'thick line: same word, both score'], ['line', 'thin line: different words, no score']], true);
  };

  const pictures = {
    tribes(root) {
      const show = (side) => {
        mark(side); box.replaceChildren();
        replay(box, {
          games: LAB.tribes[side], label: 'Meetings between the two groups', names: LAB.tribes[side].map(({ contact }) => `1 in ${contact}`),
          places: [...ring(10, 180, 88), ...ring(10, 460, 88)], titles: [[180, '10 gemma players'], [460, '10 qwen players']],
          rows: [[288, 'gemma'], [345, 'qwen']],
          say: (plays) => (kib(plays) === 20 ? 'All 20 players say “kib”.' : `${kib(plays.slice(0, 10))} of 10 gemma players and ${kib(plays.slice(10))} of 10 qwen players say “kib”.`),
          verdict: ({ both }) => (both ? 'Both words stay alive.' : `The word that ${['gemma', 'qwen'][side]} started with took over.`),
        });
        legend(box);
      };
      const mark = buttons(root, 'Who starts with “kib”?', ['gemma', 'qwen'], show), box = add(root, 'div');
      show(0);
    },
    stubborn(root) {
      replay(root, {
        games: LAB.stubborn, label: 'Stubborn players', names: LAB.stubborn.map(({ c }) => `${c} of 20`),
        places: ring(20, 320, 98), titles: [], rows: [[268, 'stubborn'], [325, 'others']],
        say: (plays, { c }) => `${kib(plays.slice(c))} of the ${20 - c} other players say “kib”.`,
        verdict: ({ changed }) => (changed ? 'The group changed its word.' : 'The group kept its word.'),
      });
      legend(root, [['ring', 'with a ring: a stubborn player, always “kib”']]);
    },
    likes(root) {
      const kinds = ['an ordinary word (“apple”)', 'a rare word (“fjord”)', 'a digit (“7”)'], names = Object.keys(LAB.likes), X = 176, W = 420;
      const mark = buttons(root, 'Against a made-up word such as “dax”:', kinds, (index) => show(index));
      const svg = add(root, 'svg', { viewBox: `0 0 640 ${34 + names.length * 23}`, role: 'img', 'aria-label': 'How often each model picks this kind of word and not a made-up word' });
      add(svg, 'text', { x: X + W / 2, y: 14, 'text-anchor': 'middle' }, 'no preference: 50%');
      const rows = names.map((name, line) => {
        const y = 24 + line * 23;
        add(svg, 'text', { x: X - 8, y: y + 13, 'text-anchor': 'end' }, name);
        return [add(svg, 'rect', { x: X, y, height: 17, rx: 4, class: 'one grow' }), add(svg, 'text', { y: y + 13, class: 'strong' })];
      });
      add(svg, 'line', { x1: X + W / 2, x2: X + W / 2, y1: 20, y2: 24 + names.length * 23, class: 'half' });
      const show = (index) => {
        mark(index);
        rows.forEach(([bar, text], line) => {
          const share = LAB.likes[names[line]][index];
          bar.setAttribute('width', W * share / 100); text.setAttribute('x', X + W * share / 100 + 6); text.textContent = `${share}%`;
        });
      };
      show(0);
    },
    pull(root) {
      const X = 176, W = 420, mark = buttons(root, 'Words', LAB.pull.map(({ words }) => words.join(' and ')), (index) => show(index));
      const svg = add(root, 'svg', { viewBox: '0 0 640 172', role: 'img', 'aria-label': 'How often a player changes its word after two partners in a row say the other word' });
      const rows = ['gemma', 'qwen'].flatMap((name, group) => {
        add(svg, 'text', { x: 0, y: 14 + group * 88, class: 'strong' }, name);
        return [1, 0].map((to, line) => {
          const y = 22 + group * 88 + line * 27;
          return { group, to, name: add(svg, 'text', { x: X - 8, y: y + 15, 'text-anchor': 'end' }), bar: add(svg, 'rect', { x: X, y, height: 20, rx: 4, class: `${to ? 'B' : 'A'} grow` }), text: add(svg, 'text', { y: y + 15, class: 'strong' }) };
        });
      });
      const show = (index) => {
        const { words, chance } = LAB.pull[index];
        mark(index);
        for (const { group, to, name, bar, text } of rows) {
          const share = chance[group][to];
          name.textContent = `from “${words[1 - to]}” to “${words[to]}”`;
          bar.setAttribute('width', W * share / 100); text.setAttribute('x', X + W * share / 100 + 6); text.textContent = `${share}%`;
        }
      };
      show(0);
    },
    predictions(root) {
      const parts = [
        ['Is it the word or the model?', { 'A-lean': 'Shared words, one with a strong pull: that word wins', 'A-fair': 'Shared words, none with a strong pull: gemma’s word wins', 'A-own': 'Private words: gemma’s side wins' }],
        ['Which model wins? (private words)', { B1: 'deepseek wins against qwen', B2: 'minimax wins against deepseek', B3: 'gpt-4o-mini wins against minimax', B4: 'gpt-4o-mini and granite agree on one word' }],
        ['One model, two providers (private words)', { D1: 'qwen from Inferact wins against qwen from Parasail', D2: 'gemma from Inworld wins against gemma from CoreWeave' }],
        ['Four groups (private words)', { 'C-mixed-open': 'Four models that mix freely: granite’s word wins', 'C-mixed-home': 'Four models that mostly stay at home: all agree', 'C-same-home': 'Four groups of qwen that mostly stay at home: all agree' }]];
      const found = Object.fromEntries(LAB.games.map(([name, ...rest]) => [name, rest])), X = 8, W = 624, tip = tips(root);
      const svg = add(root, 'svg', { viewBox: '0 0 640 640', role: 'group', 'aria-label': 'What we predicted and what happened, for each test' });
      let y = 14;
      for (const [title, tests] of parts) {
        add(svg, 'text', { x: 0, y, class: 'strong' }, title);
        y += 22;
        for (const [name, label] of Object.entries(tests)) {
          const [games, mean, low, high, real] = found[name], at = (count) => X + W * count / games;
          add(svg, 'text', { x: 0, y }, label);
          add(svg, 'text', { x: 640, y, 'text-anchor': 'end', class: real === null ? '' : 'strong' }, real === null ? 'not played yet' : `${real} of ${games}`);
          add(svg, 'line', { x1: X, x2: X + W, y1: y + 14, y2: y + 14, class: 'axis' });
          const band = add(svg, 'rect', { x: at(low) - 5, y: y + 9, width: at(high) - at(low) + 10, height: 10, rx: 5, class: 'band' });
          add(svg, 'line', { x1: at(mean), x2: at(mean), y1: y + 7, y2: y + 21, class: 'mean' });
          if (real !== null) add(svg, 'circle', { cx: at(real), cy: y + 14, r: 6, class: 'one real' });
          tip(add(svg, 'rect', { x: 0, y: y - 12, width: 640, height: 36, class: 'hit' }), `Predicted ${mean} of ${games}, expected range ${low} to ${high}${real === null ? '' : `, real ${real}`}`, '-1');
          y += 42;
        }
        y += 8;
      }
      svg.setAttribute('viewBox', `0 0 640 ${y - 22}`);
      key(root, [['one', 'what happened'], ['band', 'the range that we expected'], ['ink', 'our best guess']]);
      add(root, 'div', { class: 'key' }, 'Left end of a line: this happens in no game. Right end: in all games.');
    },
    groups(root) {
      const models = ['qwen', 'gemma', 'deepseek', 'granite'], same = ['group 1', 'group 2', 'group 3', 'group 4'], colors = ['none', 'b', 'both', 'one'];
      const views = [['Four models, free mixing', models, 'Granite’s word takes over in about 25 rounds.'],
        ['Four models, mostly at home', models, 'Two words stay alive: gemma’s and granite’s. The words of qwen and deepseek almost disappear.'],
        ['Four groups of qwen, mostly at home', same, 'It takes about 100 rounds, but then all four groups say the same word.']];
      const mark = buttons(root, 'Setup', views.map(([name]) => name), (index) => show(index)), box = add(root, 'div');
      const show = (index) => {
        const [, names, verdict] = views[index], step = (640 - LEFT) / 150;
        mark(index); box.replaceChildren();
        const svg = add(box, 'svg', { viewBox: '0 0 640 258', role: 'img', 'aria-label': `The words of 40 players in 150 rounds. ${verdict}` });
        add(svg, 'text', { x: LEFT, y: 12 }, 'Each row is one player. Left is round 1, right is round 150.');
        const clip = add(add(svg, 'clipPath', { id: 'sweep' }), 'rect', { x: LEFT, y: 0, height: 258, width: calm ? 566 : 0, class: 'sweep' }), all = add(svg, 'g', { 'clip-path': 'url(#sweep)' });
        names.forEach((name, group) => add(svg, 'text', { x: LEFT - 8, y: 48 + group * 60, 'text-anchor': 'end', class: 'strong' }, name));
        LAB.groups[index].forEach((plays, player) => {
          const y = 20 + player * 5 + Math.floor(player / 10) * 10;
          for (const { 0: run, index: from } of plays.matchAll(/(\d)\1*/g)) {
            add(all, 'rect', { x: LEFT + from * step, y, width: run.length * step, height: 4, style: `fill:var(--${colors[run[0]]})` });
          }
        });
        requestAnimationFrame(() => requestAnimationFrame(() => clip.setAttribute('width', 566)));
        key(box, names.map((name, group) => [colors[group], `the word of ${name}`]));
        add(box, 'p', { class: 'now' }, verdict);
      };
      show(0);
    },
    results(root) {
      const parts = { one: ['one', 'One word took over'], two: ['both', 'Both words stayed'], open: ['none', 'Not decided'] };
      const tip = tips(root), svg = add(root, 'svg', { viewBox: '0 0 640 232', role: 'group', 'aria-label': 'The result of 20 games for each amount of contact' });
      add(svg, 'text', { x: 0, y: 14 }, 'Meetings between the two groups, and how 20 games ended');
      LAB.results.forEach((row, line) => {
        let x = 62;
        const y = 26 + line * 41;
        add(svg, 'text', { x: 50, y: y + 19, 'text-anchor': 'end', class: 'strong' }, `1 in ${row.contact}`);
        for (const [name, [, text]] of Object.entries(parts)) {
          const games = name === 'one' ? row.A + row.B : row[name], width = games * 576 / 20;
          if (!width) continue;
          tip(add(svg, 'rect', { x, y, width: width - 2, height: 28, rx: 4, class: `part ${name}` }), `${text} in ${games} of 20 games`, '-1');
          add(svg, 'text', { x: x + 9, y: y + 19, class: `inside ${name}` }, games);
          x += width;
        }
      });
      key(root, Object.values(parts));
    },
    agree(root) {
      const parts = { right: ['two', 'the same, and right'], wrong: ['B', 'the same, and wrong. Nobody sees it'], differ: ['open', 'different. Somebody must look'] };
      const tip = tips(root), svg = add(root, 'svg', { viewBox: '0 0 640 150', role: 'group', 'aria-label': 'Pairs of functions for the same rule text, for 100 pairs' });
      add(svg, 'text', { x: 0, y: 14 }, 'Two functions for the same rule text. Of 100 pairs:');
      LAB.agree.forEach(({ who, ...row }, line) => {
        let x = 172;
        const y = 26 + line * 41;
        add(svg, 'text', { x: 162, y: y + 19, 'text-anchor': 'end', class: 'strong' }, who);
        for (const [name, [color, text]] of Object.entries(parts)) {
          const width = row[name] * 466 / 100, count = Math.round(row[name]);
          tip(add(svg, 'rect', { x, y, width: width - 2, height: 28, rx: Math.min(4, width / 3), class: `part ${color}` }), `${who}: ${count} of 100 are ${text}`, '-1');
          if (width > 15) add(svg, 'text', { x: x + (width > 40 ? 9 : 7), y: y + 19, class: 'inside' }, count);
          x += width;
        }
      });
      key(root, [['both', parts.right[1]], ['b', parts.wrong[1]], ['none', parts.differ[1]]]);
    },
    curve(root) {
      const X = 48, Y = 16, W = 575, H = 210, tip = tips(root), colors = ['s1', 's2', 's3', 's4'];
      let share = 0, running = 0;
      const views = [['Count them', 70, 10, ''], ['As a share of the group', 50, 10, '%']];
      const mark = buttons(root, 'Stubborn players', views.map(([name]) => name), (index) => move(index));
      const svg = add(root, 'svg', { viewBox: '0 0 640 272', role: 'group', 'aria-label': 'How many groups change their word, by the stubborn players' });
      const up = (part) => Y + H * (1 - part);
      for (const part of [0, 0.5, 1]) {
        add(svg, 'line', { x1: X, x2: X + W, y1: up(part), y2: up(part), class: part === 0.5 ? 'half' : part ? 'grid' : 'axis' });
        add(svg, 'text', { x: X - 8, y: up(part) + 4, 'text-anchor': 'end' }, `${100 * part}%`);
      }
      const ticks = add(svg, 'g'), title = add(svg, 'text', { x: X + W / 2, y: Y + H + 42, 'text-anchor': 'middle' });
      add(svg, 'text', { x: X + W, y: up(0.5) - 6, 'text-anchor': 'end' }, 'half of the groups change: 50%');
      const lines = LAB.curve.map(({ n, points }, index) => ({
        n, points, path: add(svg, 'path', { class: 'curve', style: `stroke:var(--${colors[index]})` }),
        dots: points.map(() => add(svg, 'circle', { r: 4, style: `fill:var(--${colors[index]});stroke:var(--bg);stroke-width:2` })),
        hits: points.map(([c, changed, total]) => {
          const hit = add(svg, 'circle', { r: 12, class: 'hit' });
          tip(hit, `${changed} of ${total} groups changed: ${c} stubborn of ${n} (${Math.round(100 * c / n)}%)`);
          return hit;
        }),
      }));
      const draw = () => lines.forEach(({ n, points, path, dots, hits }) => {
        const spots = points.map(([c, changed, total]) => [X + W * ((1 - share) * c / views[0][1] + share * 100 * c / n / views[1][1]), up(changed / total)]);
        path.setAttribute('d', `M${spots.map((spot) => spot.map((value) => value.toFixed(1)).join(' ')).join('L')}`);
        spots.forEach(([x, y], index) => [dots, hits].forEach((set) => { set[index].setAttribute('cx', x); set[index].setAttribute('cy', y); }));
      });
      const move = (index) => {
        const [, end, step, unit] = views[index], from = share, start = performance.now();
        mark(index); ticks.replaceChildren();
        for (let value = 0; value <= end; value += step) add(ticks, 'text', { x: X + W * value / end, y: Y + H + 20, 'text-anchor': 'middle' }, value + unit);
        title.textContent = index ? 'stubborn players, as a share of the group' : 'number of stubborn players';
        const frame = (time) => {
          const part = calm ? 1 : Math.min(1, Math.max(0, (time - start) / 700));
          share = from + (index - from) * part * part * (3 - 2 * part); draw();
          if (part < 1) running = requestAnimationFrame(frame);
        };
        cancelAnimationFrame(running); running = requestAnimationFrame(frame);
      };
      key(root, lines.map(({ n }, index) => [colors[index], `groups of ${n}`]), true);
      move(0);
    },
  };
  for (const root of document.querySelectorAll('.viz[data-viz]')) {
    root.replaceChildren();
    pictures[root.dataset.viz](root);
  }
})();
