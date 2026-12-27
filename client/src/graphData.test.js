import { render } from '@testing-library/react';
import { arrange, createLayout, groupByParent, layoutCallGraph, uniqueNodes, visibleChildren } from './graphData';

const node = (id, type, parent) => ({ id, type, parent, label: id });
const nodes = [
  node('root', 'root'),
  node('file:a.py', 'file'),
  node('class:a.py:A', 'class', 'file:a.py'),
  node('method:a.py:A.save', 'method', 'class:a.py:A'),
  node('constant:a.py:api', 'constant', 'file:a.py'),
  node('method:a.py:api.load', 'method', 'constant:a.py:api'),
];
const links = [
  { source: 'root', target: 'file:a.py' },
  ...nodes.filter(n => n.parent).map(n => ({ source: n.parent, target: n.id })),
  { source: 'method:a.py:A.save', target: 'method:a.py:api.load', type: 'call' },
];

test('uniqueNodes drops repeats and warns', () => {
  const warn = jest.spyOn(console, 'warn').mockImplementation(() => {});
  expect(uniqueNodes([...nodes, nodes[2]])).toEqual(nodes);
  expect(warn).toHaveBeenCalledTimes(1);
  uniqueNodes(nodes);
  expect(warn).toHaveBeenCalledTimes(1);
  warn.mockRestore();
});

test('issue 1: reopening a file and clearing leaves nothing behind', () => {
  jest.spyOn(console, 'warn').mockImplementation(() => {});
  const save = node('function:a.py:save', 'function', 'file:a.py');
  const load = node('function:a.py:load', 'function', 'file:a.py');
  const drawn = uniqueNodes([save, load, save]);
  const Graph = ({ shown }) => shown.map(n => <i key={n.id}>{n.id}</i>);
  const { container, rerender } = render(<Graph shown={[]} />);
  for (let visit = 0; visit < 5; visit++) {
    rerender(<Graph shown={drawn} />);
    expect(container.querySelectorAll('i')).toHaveLength(2);
    rerender(<Graph shown={[]} />);
    expect(container.querySelectorAll('i')).toHaveLength(0);
  }
  console.warn.mockRestore();
});

test('hidden nodes are replaced by their children', () => {
  const ids = hidden => visibleChildren('file:a.py', groupByParent(nodes), new Set(hidden)).map(n => n.id);
  expect(ids([])).toEqual(['class:a.py:A', 'constant:a.py:api']);
  expect(ids(['constant'])).toEqual(['class:a.py:A', 'method:a.py:api.load']);
});

const NONE = new Set();
const distance = (a, b) => Math.hypot(...a.map((v, i) => v - b[i]));
/** Shortest distance between any two positions. */
const closest = (points) => Math.min(...points.flatMap((a, i) => points.slice(i + 1).map(b => distance(a, b))));

test('a file shows its classes with their methods around them', () => {
  const { nodes: shown, links: lines, positions } = createLayout(nodes, NONE, NONE).view(nodes[1], links);
  expect(shown.map(n => n.id)).toEqual(
    ['file:a.py', 'class:a.py:A', 'method:a.py:A.save', 'constant:a.py:api']
  );
  expect(lines).toContainEqual({ source: 'class:a.py:A', target: 'method:a.py:A.save' });
  expect(distance(positions['method:a.py:A.save'], positions['class:a.py:A'])).toBeCloseTo(10);
});

test('nodes stay where they were when their class is opened', () => {
  const layout = createLayout(nodes, NONE, NONE);
  const fromFile = layout.view(nodes[1], links).positions;
  const fromClass = layout.view(nodes[2], links).positions;
  expect(fromClass['class:a.py:A']).toEqual(fromFile['class:a.py:A']);
  expect(fromClass['method:a.py:A.save']).toEqual(fromFile['method:a.py:A.save']);
});

test('no member sits on the line between its class and the file', () => {
  for (let count = 1; count <= 9; count++) {
    const members = Array.from({ length: count }, (_, i) => node(`method:a.py:A.m${i}`, 'method', 'class:a.py:A'));
    const { positions } = createLayout([...nodes.slice(0, 3), ...members], NONE, NONE).view(nodes[1], []);
    const [file, cls] = [positions['file:a.py'], positions['class:a.py:A']];
    members.forEach(m => {
      const detour = distance(file, positions[m.id]) + distance(positions[m.id], cls) - distance(file, cls);
      expect(detour).toBeGreaterThan(1);
    });
  }
});

test('a call between two classes does not cross their file', () => {
  const two = [nodes[1], nodes[2], node('class:a.py:B', 'class', 'file:a.py')];
  const { positions } = createLayout(two, NONE, NONE).view(two[0], []);
  const [file, a, b] = two.map(n => positions[n.id]);
  expect(distance(a, file) + distance(file, b) - distance(a, b)).toBeGreaterThan(0.5);
});

test('a selected method also shows what it calls', () => {
  const { nodes: shown, links: lines } = createLayout(nodes, NONE, NONE).view(nodes[3], links);
  expect(shown.map(n => n.id)).toEqual(['method:a.py:A.save', 'method:a.py:api.load']);
  expect(lines).toEqual([links[links.length - 1]]);
});

test.each([1, 3, 8, 9, 40, 48, 300])('%i nodes are evenly spaced, without gaps or overlaps', (count) => {
  const items = Array.from({ length: count }, (_, i) => ({ node: { id: `n${i}` }, reach: 0 }));
  const { offsets, reach } = arrange(items);
  const rings = new Map();
  offsets.forEach(([x, z]) => {
    const radius = Math.round(Math.hypot(x, z));
    rings.set(radius, [...(rings.get(radius) || []), Math.atan2(z, x)]);
  });
  expect(offsets.size).toBe(count);
  expect(reach).toBeLessThan(10 + Math.sqrt(count) * 5);
  rings.forEach(angles => {
    const sorted = angles.sort((a, b) => a - b);
    const gaps = sorted.map((a, i) => (i ? a - sorted[i - 1] : a + 2 * Math.PI - sorted[sorted.length - 1]));
    expect(Math.max(...gaps) - Math.min(...gaps)).toBeLessThan(0.001);
  });
  if (count > 1) expect(closest([...offsets.values()])).toBeGreaterThan(6);
});

test('members of neighbouring classes never overlap', () => {
  const sizes = [0, 2, 30, 5, 0, 12, 1, 8, 8, 20];
  const many = [node('file:b.py', 'file')];
  sizes.forEach((size, c) => {
    many.push(node(`class:b.py:C${c}`, 'class', 'file:b.py'));
    for (let m = 0; m < size; m++) many.push(node(`method:b.py:C${c}.m${m}`, 'method', `class:b.py:C${c}`));
  });
  const { positions } = createLayout(many, NONE, NONE).view(many[0], []);
  expect(closest(Object.values(positions))).toBeGreaterThan(6);
});

test('hiding a type closes the gaps it would leave', () => {
  const many = [node('file:b.py', 'file')];
  for (let i = 0; i < 40; i++) many.push(node(`f${i}`, i % 10 ? 'function' : 'class', 'file:b.py'));
  const all = createLayout(many, NONE, NONE).view(many[0], []);
  const few = createLayout(many, new Set(['function']), NONE).view(many[0], []);
  expect(few.nodes).toHaveLength(5);
  expect(few.reach).toBeLessThan(all.reach);
});

test('hiding a language closes the gaps between files', () => {
  const files = [node('root', 'root'), node('file:a.py', 'file'), node('file:b.js', 'file'), node('file:c.py', 'file')];
  files.forEach(f => { f.label = f.id.replace('file:', ''); });
  const hidden = createLayout(files, NONE, new Set(['js'])).view(null, []);
  const without = createLayout(files.filter(f => f.label !== 'b.js'), NONE, NONE).view(null, []);
  expect(hidden).toEqual(without);
});

test('layout is fast at 2,000 files, 18,000 nodes and 68,000 links', () => {
  const many = [node('root', 'root')];
  const calls = [];
  for (let f = 0; f < 2000; f++) {
    many.push(node(`file:d/f${f}.js`, 'file'));
    for (let i = 0; i < 8; i++) many.push(node(`function:d/f${f}.js:fn${i}`, 'function', `file:d/f${f}.js`));
  }
  for (let i = 0; i < 68000; i++) calls.push({ source: many[1 + (i % 18000)].id, target: many[1 + ((i * 7) % 18000)].id, type: 'call' });
  const start = performance.now();
  const layout = createLayout(many, NONE, NONE);
  layout.view(null, calls);
  layout.view(many[1], calls);
  expect(performance.now() - start).toBeLessThan(process.env.CI ? 1000 : 200);
});

test('a call graph has centred, evenly spaced rows of limited width', () => {
  const calls = [{ id: 'me', depth: 0 }, ...Array.from({ length: 20 }, (_, i) => ({ id: `c${i}`, depth: 1 })), { id: 'far', depth: 2 }];
  const { positions, width, depth } = layoutCallGraph(calls);
  expect(positions.me).toEqual([0, 0, 0]);
  expect(positions.far[0]).toBe(0);
  expect(positions.far[2]).toBe(depth);
  const xs = Object.values(positions).map(p => p[0]);
  expect(Math.max(...xs) - Math.min(...xs)).toBe(width);
  expect(Math.max(...xs)).toBe(-Math.min(...xs));
  expect(closest(Object.values(positions))).toBe(16);
});
