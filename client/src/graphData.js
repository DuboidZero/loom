/** Pure helpers over the graph's node and link lists. */
import { extensionOf } from './nodeTypes';

/**
 * Drops nodes that repeat an ID. The graph uses IDs as React keys, and React
 * leaves copies on screen when two siblings share one, even after a clear.
 */
export function uniqueNodes(nodes) {
  const seen = new Set();
  const repeated = [];
  const unique = nodes.filter(n => {
    if (seen.has(n.id)) {
      repeated.push(n.id);
      return false;
    }
    seen.add(n.id);
    return true;
  });
  if (repeated.length > 0) console.warn('Loom: dropped nodes with repeated IDs', repeated);
  return unique;
}

/** Map of parent ID -> child nodes, in source order. */
export function groupByParent(nodes) {
  const children = new Map();
  nodes.forEach(n => {
    if (!n.parent) return;
    if (!children.has(n.parent)) children.set(n.parent, []);
    children.get(n.parent).push(n);
  });
  return children;
}

/** Children of a node. A hidden child is replaced by its own children. */
export function visibleChildren(id, childrenOf, hiddenTypes) {
  return (childrenOf.get(id) || []).flatMap(n =>
    hiddenTypes.has(n.type) ? visibleChildren(n.id, childrenOf, hiddenTypes) : [n]
  );
}

// Distances in the 3D scene. A node is about 1 wide and its label about 7.
const FIRST_RING = 10;  // from a node to the ring around it
const RING_GAP = 8;    // between rings
const SINGLE_RING = 14; // up to this many nodes share one ring
const SPACING = 8;      // between neighbours on a ring

/** Types whose members are drawn along with them, not only once selected. */
const CONTAINERS = new Set(['class', 'interface', 'struct', 'enum', 'extension', 'module']);
/** Above this many nodes, members stay folded until their parent is selected. */
const MAX_UNFOLDED = 400;

/** Puts `items` on a ring, giving each a share that matches its own width. */
function placeOnRing(items, radius, turn, place) {
  const widths = items.map(item => 2 * item.reach + SPACING);
  const total = widths.reduce((a, b) => a + b, 0);
  // Two nodes face each other at a slight angle. Directly opposite, a line
  // between them would run through the middle and hide the lines to it.
  const span = Math.PI * (items.length === 2 ? 1.6 : 2);
  let angle = turn + (2 * Math.PI - span) / 2;
  items.forEach((item, i) => {
    const share = (widths[i] / total) * span;
    place(item, Math.cos(angle + share / 2) * radius, Math.sin(angle + share / 2) * radius);
    angle += share;
  });
}

/**
 * Arranges items on as few rings as they need, so spacing stays even for 3 or
 * 300 of them. `reach` is how far an item's own members extend around it.
 * Returns offsets by node ID, and how far the whole arrangement extends.
 */
export function arrange(items) {
  const offsets = new Map();
  const place = (item, x, z) => offsets.set(item.node.id, [x, z]);
  let edge = 0;
  let ring = 0;

  // Single nodes: every ring gets a number of nodes that matches its length
  const single = items.filter(item => item.reach === 0);
  if (single.length > 0) {
    const radii = [];
    let room = 0;
    if (single.length <= SINGLE_RING) {
      radii.push(Math.max(FIRST_RING, (single.length * SPACING) / (2 * Math.PI)));
      room = single.length;
    }
    while (room < single.length) {
      const radius = FIRST_RING + radii.length * RING_GAP;
      radii.push(radius);
      room += Math.floor((2 * Math.PI * radius) / SPACING);
    }
    const length = radii.reduce((a, b) => a + b, 0);
    let covered = 0;
    let start = 0;
    radii.forEach(radius => {
      covered += radius;
      const end = Math.round((single.length * covered) / length);
      placeOnRing(single.slice(start, end), radius, ring++, place);
      start = end;
    });
    edge = radii[radii.length - 1];
  }

  // Nodes with members around them go outside, smallest first
  const groups = items.filter(item => item.reach > 0).sort((a, b) => a.reach - b.reach);
  while (groups.length > 0) {
    const inner = edge > 0 ? edge + SPACING : FIRST_RING;
    const onRing = [];
    let width = 0;
    let radius = 0;
    while (groups.length > 0) {
      const nextWidth = width + 2 * groups[0].reach + SPACING;
      const nextRadius = inner + groups[0].reach;
      if (onRing.length > 0 && nextWidth > 2 * Math.PI * nextRadius) break;
      width = nextWidth;
      radius = nextRadius;
      onRing.push(groups.shift());
    }
    placeOnRing(onRing, radius, ring++, place);
    edge = radius + onRing[onRing.length - 1].reach;
  }
  return { offsets, reach: edge };
}

/** Spreads files evenly over a sphere around the root. */
function placeFiles(files) {
  const radius = 90 * Math.max(1, Math.sqrt(files.length / 50));
  const goldenAngle = Math.PI * (3 - Math.sqrt(5));
  const positions = new Map();
  files.forEach((file, i) => {
    const y = 1 - (i / (files.length - 1 || 1)) * 2;
    const ringRadius = Math.sqrt(1 - y * y);
    positions.set(file.id, [
      Math.cos(goldenAngle * i) * ringRadius * radius, y * radius, Math.sin(goldenAngle * i) * ringRadius * radius,
    ]);
  });
  return { positions, radius };
}

/**
 * Works out what the graph shows and where. Only visible nodes take up space,
 * so hiding a type or language leaves no gaps. Everything is computed when
 * first needed and kept until the nodes or filters change.
 */
export function createLayout(nodes, hiddenTypes, hiddenLangs) {
  const byId = new Map(nodes.map(n => [n.id, n]));
  const childrenOf = groupByParent(nodes);
  const root = nodes.find(n => n.type === 'root');
  const files = nodes.filter(n => n.type === 'file' && !hiddenLangs.has(extensionOf(n.label)));
  const { positions: filePositions, radius: sphereRadius } = placeFiles(files);

  const arranged = new Map();
  const arrangementOf = (id) => {
    if (!arranged.has(id)) {
      const children = visibleChildren(id, childrenOf, hiddenTypes);
      const inner = children.map(c => (CONTAINERS.has(c.type) ? arrangementOf(c.id) : null));
      const size = children.length + inner.reduce((sum, a) => sum + (a ? a.size : 0), 0);
      const unfolded = size <= MAX_UNFOLDED;
      const reaches = inner.map(a => (a && unfolded ? a.reach : 0));
      arranged.set(id, {
        ...arrange(children.map((node, i) => ({ node, reach: reaches[i] }))),
        children,
        unfolded,
        size: unfolded ? size : children.length,
      });
    }
    return arranged.get(id);
  };

  /** What a node is drawn around: its parent, skipping hidden ones. */
  const parentOf = (node) => {
    if (node.type === 'file') return root;
    let parent = byId.get(node.parent);
    while (parent && hiddenTypes.has(parent.type)) parent = byId.get(parent.parent);
    return parent;
  };

  // Rings are turned so that the line back to the parent meets a gap
  const turns = new Map();
  const turnOf = (id) => turns.get(id) ?? Math.PI / 2;

  const placed = new Map(filePositions);
  if (root) placed.set(root.id, [0, 0, 0]);
  const positionOf = (node) => {
    if (!placed.has(node.id)) {
      const parent = parentOf(node);
      const [x, y, z] = parent ? positionOf(parent) : [0, 0, 0];
      const [ox, oz] = (parent && arrangementOf(parent.id).offsets.get(node.id)) || [0, 0];
      const turn = parent ? turnOf(parent.id) : 0;
      const dx = ox * Math.cos(turn) - oz * Math.sin(turn);
      const dz = ox * Math.sin(turn) + oz * Math.cos(turn);
      placed.set(node.id, [x + dx, y, z + dz]);
      turns.set(node.id, Math.atan2(-dz, -dx));
    }
    return placed.get(node.id);
  };

  const isVisible = (node) => {
    if (hiddenTypes.has(node.type)) return false;
    if (node.type === 'root') return true;
    const file = node.type === 'file' ? node.label : node.id.split(':')[1] || '';
    return !hiddenLangs.has(extensionOf(file));
  };

  const addMembers = (node, shown) => {
    const { children, unfolded } = arrangementOf(node.id);
    children.forEach(child => {
      shown.set(child.id, child);
      if (unfolded && CONTAINERS.has(child.type)) addMembers(child, shown);
    });
  };

  return {
    sphereRadius,
    /**
     * The files, or the selected node with its members and whatever it calls.
     * `reach` is how far the members extend, for framing them.
     */
    view(selected, links) {
      const shown = new Map();
      let reach = 0;
      if (selected && selected.type !== 'root') {
        shown.set(selected.id, selected);
        links.forEach(l => {
          const target = l.source === selected.id && l.type === 'call' && byId.get(l.target);
          if (target && isVisible(target)) shown.set(target.id, target);
        });
        addMembers(selected, shown);
        reach = arrangementOf(selected.id).reach;
      } else {
        if (root) shown.set(root.id, root);
        files.forEach(f => shown.set(f.id, f));
      }
      const visible = [...shown.values()];
      const structure = visible
        .map(n => ({ source: parentOf(n)?.id, target: n.id }))
        .filter(l => shown.has(l.source));
      const calls = links.filter(l => l.type === 'call' && shown.has(l.source) && shown.has(l.target));
      return {
        nodes: visible,
        links: [...structure, ...calls],
        positions: Object.fromEntries(visible.map(n => [n.id, positionOf(n)])),
        reach,
      };
    },
  };
}

const CALL_COLUMN = 16;  // between nodes in a row
const CALL_ROW = 16;     // between rows
const CALLS_PER_ROW = 9;

/**
 * Positions a call graph in rows: the chosen function first, then one or more
 * rows for each step away from it. Also returns the size, for framing it.
 */
export function layoutCallGraph(nodes) {
  const steps = new Map();
  nodes.forEach(n => steps.set(n.depth, [...(steps.get(n.depth) || []), n]));
  const rows = [...steps.keys()].sort((a, b) => a - b).flatMap(depth => {
    const step = steps.get(depth);
    const count = Math.ceil(step.length / CALLS_PER_ROW);
    const size = Math.ceil(step.length / count);
    return Array.from({ length: count }, (_, i) => step.slice(i * size, (i + 1) * size));
  });
  const positions = {};
  rows.forEach((row, r) => row.forEach((n, i) => {
    positions[n.id] = [(i - (row.length - 1) / 2) * CALL_COLUMN, 0, r * CALL_ROW];
  }));
  return {
    positions,
    width: (Math.max(1, ...rows.map(row => row.length)) - 1) * CALL_COLUMN,
    depth: Math.max(0, rows.length - 1) * CALL_ROW,
  };
}
